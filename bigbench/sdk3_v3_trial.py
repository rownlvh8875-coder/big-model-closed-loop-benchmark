"""Offline simulator components for the exploratory T1–T4 plan. No launcher or model loader."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict
import math

from .full_s_validation import route_state, validate_route
from .kinematics import AgentState, ModelAction, step_ideal
from .sdk3_v3_b6 import EgoPose, MAX_STEPS, record_plan_center, termination, truth_lanes

DT = .05
SHIFTS = {0: 0, 100: 2, 200: 4}


class CurvatureDelay:
    """Delay the simulator-frame curvature only, after the existing frame adapter."""
    def __init__(self, milliseconds):
        if type(milliseconds) is not int or milliseconds not in SHIFTS:
            raise ValueError("Only the registered T3 delays are supported")
        self.ticks = SHIFTS[milliseconds]
        self.pending = deque([0.] * self.ticks)

    def advance(self, action):
        if not isinstance(action, ModelAction) or not all(map(math.isfinite, (
                action.curvature_1pm, action.acceleration_mps2))):
            raise ValueError("Invalid simulated action")
        self.pending.append(action.curvature_1pm)
        return ModelAction(self.pending.popleft(), action.acceleration_mps2)


def upstream_straight(first, incoming):
    """Require a single real, continuous 30 m approach from the native road network."""
    matches = []
    for lane in incoming:
        length = float(lane.length)
        if length < 30. or lane.index[1] != first.index[0] or lane.index[2] != first.index[2]:
            continue
        heading = first.heading_theta_at(0.)
        for distance in (0., 7.5, 15., 22.5, 30.):
            station = length - distance
            x, y = first.position(0., 0.)
            target = x - distance*math.cos(heading), y - distance*math.sin(heading)
            if (math.dist(lane.position(station, 0.), target) > 1e-5 or
                    abs(math.remainder(lane.heading_theta_at(station) - heading, math.tau)) > 1e-6 or
                    abs(lane.width_at(station) - first.width_at(0.)) > 1e-6):
                break
        else:
            matches.append(lane)
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous native T2 upstream lane")
    return matches[0]


def start(plan, lanes, incoming=()):
    """Place the initial pose exactly once. No pose or steering corrections during a run."""
    if (plan["status"] != "PENDING_RUNTIME_ADMISSION" or plan["max_steps"] != MAX_STEPS
            or plan["seed"] != 20261109 or plan["track"] not in ("T1", "T2", "T3", "T4")):
        raise ValueError("Not an eligible S-curve plan row")
    geometry = validate_route(lanes)
    track = plan["track"]
    r = plan["radius_m"] if track == "T4" else 45 if plan.get("group") == "integrated45" else 55
    velocity = plan["speed_mps"] if track == "T4" else 8.
    if (track == "T4" and (velocity not in (8, 15, 22) or r not in (55, 100, 250)
                           or (r, velocity) == (55, 8))):
        raise ValueError("Unregistered T4 point")
    if track == "T1" and plan["group"] not in ("fixed55", "integrated55", "integrated45"):
        raise ValueError("Unregistered T1 mode")
    direction = plan["direction"] if track in ("T1", "T3") else "left_right"
    if (direction not in ("left_right", "right_left")
            or (geometry[0]["curvature_1pm"] > 0) != (direction == "left_right")
            or any(abs(g["shape"]["radius"] - r) > 3.500001
                   for g in geometry if g["shape"]["kind"] == "circular")):
        raise ValueError("Route curvature or direction mismatch")
    route = list(lanes)
    station = float(lanes[0].length) * .12
    offset = heading = 0.
    if track == "T2":
        delta = plan["perturbation"]
        offset, heading = delta["initial_offset_m"], delta["initial_heading_deg"]
        if not ((offset in (-.6,-.3,.3,.6) and heading == 0.) or (offset == 0. and heading in (-2.,2.))):
            raise ValueError("Unregistered T2 disturbance")
        if plan["pose"] == "upstream_straight_30m":
            route.insert(0, upstream_straight(lanes[0], incoming))
            station = float(route[0].length) - 30.
        elif plan["pose"] == "first_curve_entry":
            station = 0.
        else:
            raise ValueError("Unknown T2 start")
    first = route[0]
    x, y = first.position(station, offset)
    state = AgentState(0., float(x), float(y), float(first.heading_theta_at(station)) + math.radians(heading),
                       float(velocity))
    override = None if track == "T1" and plan["group"].startswith("integrated") else float(velocity)
    return route, station, state, override


class Trial:
    """One-way observer for a newly admitted simulator process. Caller owns the SDK and camera."""
    def __init__(self, plan, lanes, recorder, *, incoming=()):
        self.lanes, self.station, self.state, self.override = start(plan, lanes, incoming)
        self.delay_ms = plan["injected_delay_ms"] if plan["track"] == "T3" else 0
        if plan["track"] == "T3" and self.delay_ms not in (100, 200):
            raise ValueError("The zero-delay control comes from T1")
        self.delay = CurvatureDelay(self.delay_ms)
        self.perturbation = plan.get("perturbation")
        self.recorder = recorder
        if recorder.rows:
            raise ValueError("Fresh recorder required")
        self.index, self.step, self.outcome = 0, 0, None

    def observe(self, parent, world, *, raw, vision_slices=None, plan=None, plan_slices=None):
        """Bind graph outputs to the capture pose and propagate the existing FLU action once."""
        if self.outcome is not None or self.step >= MAX_STEPS:
            raise ValueError("Trial already ended")
        self.outcome = "INCOMPLETE_STEP"
        if (not isinstance(parent, ModelAction) or not isinstance(world, ModelAction)
                or parent.curvature_1pm != -world.curvature_1pm
                or parent.acceleration_mps2 != world.acceleration_mps2):
            raise ValueError("Expected the exact model and single FRD-to-FLU bridge outputs")
        self.step += 1
        applied = self.delay.advance(world)
        before = self.state
        pose = EgoPose(before.x, before.y, before.heading)
        truth = truth_lanes(self.lanes, self.index, self.station, pose)
        b6 = self.recorder.capture(self.step, raw=raw, vision_slices=vision_slices, plan=plan,
                                   plan_slices=plan_slices, curvature=parent.curvature_1pm,
                                   accel=parent.acceleration_mps2, truth=truth,
                                   injected_delay_ms=self.delay_ms, perturbation=self.perturbation)
        record_plan_center(b6, self.lanes, self.index, self.station, pose)
        after = step_ideal(before, applied, DT, speed_override=self.override)
        route = route_state(self.lanes, self.index, after)
        self.index, self.station = route["lane_index"], route["longitudinal_m"]
        self.state = after
        self.outcome = termination(self.step, route_end=route["terminal_crossed"],
                                   lane_width_m=route["lane_width_m"],
                                   signed_center_offset_m=route["lateral_right_m"])
        return dict(step=self.step, time_s=after.t, world_x_m=after.x, world_y_m=after.y,
                    heading_rad=after.heading, speed_mps=after.speed, route=route,
                    parent_model_action=asdict(parent), undelayed_world_action=asdict(world),
                    applied_world_action=asdict(applied))
