"""Record two evaluation rules while the frozen controller keeps driving."""

import math

STABLE_STEPS = 20
MARGIN_TOLERANCE = 0.10
EPS = 1e-7


def minimum_gate_length(lane, adjacent):
    """Require one registered, same-direction straight pair with one shared boundary."""
    start, end, index = lane.index
    if tuple(adjacent.index) != (start, end, index - 1) or index != 2:
        raise ValueError('registered adjacent lane 1 required')
    if type(lane).__name__ != 'StraightLane' or type(adjacent).__name__ != 'StraightLane':
        raise ValueError('both final lanes must be native straight lanes')
    if not math.isclose(float(lane.length), float(adjacent.length), rel_tol=0., abs_tol=EPS):
        raise ValueError('aligned ramp/mainline terminal stations required')
    for s in (0., float(lane.length) / 2, float(lane.length)):
        if (math.dist(lane.position(s, -lane.width_at(s)/2), adjacent.position(s, adjacent.width_at(s)/2)) > EPS
                or abs(lane.heading_theta_at(s) - adjacent.heading_theta_at(s)) > EPS):
            raise ValueError('native final-lane shared boundary differs')
    return float(lane.length)


class PilotAudit:
    def __init__(self, lanes, adjacent=None):
        self.lanes = lanes
        self.adjacent = adjacent
        self.final_gate_m = minimum_gate_length(lanes[-1], adjacent) if adjacent is not None else float(lanes[-1].length)
        self.official = None
        self.first_tolerance_step = None
        self.first_shared_crossing = None
        self.first_stable_merge = None
        self.first_stable_recovery = None
        self.merge_streak = self.recovery_streak = 0
        self.max_intrusion = 0.
        self.intrusion_steps = 0
        self.status = None

    def observe(self, truth, state, step, completion):
        lane_index = truth['lane_index']
        station = truth['longitudinal_m']
        offset = truth['lateral_right_m']
        half_width = truth['half_width_m']
        boundary = truth['lane_width_m'] / 2
        margin = boundary - half_width - abs(offset)
        intrusion = truth['intrusion_m']
        self.max_intrusion = max(intrusion, self.max_intrusion)
        self.intrusion_steps += int(intrusion > 0)
        if self.official is None and (intrusion > 0 or truth['terminal_crossed']):
            self.official = dict(step=step, outcome='LANE_INTRUSION' if intrusion > 0 else completion,
                                 route=dict(truth))
        if intrusion > MARGIN_TOLERANCE and self.first_tolerance_step is None:
            self.first_tolerance_step = step

        approaching_gate = lane_index == len(self.lanes) - 1
        adjacent_available = self.adjacent is not None and approaching_gate and station >= 0
        mainline_margin = None
        mainline_s = None
        shared = False
        assigned = self.lanes[lane_index].index
        width = truth['lane_width_m']
        allowed_margin = margin
        if adjacent_available:
            mainline_s, mainline_r = map(float, self.adjacent.local_coordinates((state.x, state.y)))
            if abs(mainline_s - station) > EPS:
                raise ValueError('parallel lane projection longitudinal coordinates differ')
            mainline_width = float(self.adjacent.width_at(min(mainline_s, self.final_gate_m)))
            mainline_margin = mainline_width / 2 - half_width - abs(mainline_r)
            width += mainline_width
            allowed_margin = min(boundary - offset - half_width,
                                 offset + boundary + mainline_width - half_width)
            if abs(mainline_r) < abs(offset):
                assigned = self.adjacent.index
            shared = offset - half_width < -boundary
            if shared and self.first_shared_crossing is None:
                self.first_shared_crossing = step
            self.merge_streak = self.merge_streak + 1 if mainline_margin >= 0 else 0
            if self.merge_streak >= STABLE_STEPS and self.first_stable_merge is None:
                self.first_stable_merge = step
        if self.official and self.official['outcome'] == 'LANE_INTRUSION' and step > self.official['step']:
            self.recovery_streak = self.recovery_streak + 1 if margin >= 0 else 0
            if self.recovery_streak >= STABLE_STEPS and self.first_stable_recovery is None:
                self.first_stable_recovery = step

        if self.adjacent is not None and allowed_margin < 0:
            self.status = 'OUTER_EDGE_INTRUSION' if adjacent_available else 'BEFORE_MERGE_INTRUSION'
        elif self.adjacent is None and abs(offset) > boundary + half_width:
            self.status = 'NO_LANE_OVERLAP'
        elif truth['terminal_crossed']:
            if self.adjacent is None:
                self.status = 'GATE_REACHED'
            elif mainline_margin is not None and mainline_margin >= 0 and self.merge_streak >= STABLE_STEPS:
                self.status = 'STABLE_MERGE'
            elif margin >= 0:
                self.status = 'RAMP_RETURNED_AT_GATE' if self.first_shared_crossing else 'RAMP_COMPLETED_WITHOUT_MERGE'
            else:
                self.status = 'MERGE_STARTED_OBSERVATION_SHORT'
        return dict(assigned_lane_id=str(assigned), mainline_lane_id=str(self.adjacent.index) if adjacent_available else None,
                    mainline_station_m=mainline_s, original_margin_m=margin, mainline_margin_m=mainline_margin,
                    corridor_margin_m=allowed_margin, corridor_width_m=width,
                    margin_capacity_m=width/2 - half_width, shared_boundary_crossed=shared,
                    merge_streak=self.merge_streak, recovery_streak=self.recovery_streak)

    def finish(self, frames, outcome, error, completion):
        if self.official is None:
            self.official = dict(step=len(frames), outcome='RUNTIME_ERROR' if error else 'STEP_LIMIT', route=None)
        if error:
            self.status = 'RUNTIME_ERROR'
        elif self.status is None:
            self.status = 'STEP_LIMIT'
        last = frames[-1]['pilot'] if frames else None
        passed = self.status in ('STABLE_MERGE', 'RAMP_RETURNED_AT_GATE', 'RAMP_COMPLETED_WITHOUT_MERGE')
        if self.adjacent is None and self.status == 'GATE_REACHED':
            passed = self.first_tolerance_step is None and last['original_margin_m'] >= 0
        return dict(protocol='sdk3-post-intrusion-pilot-v1', official_prefix=self.official,
                    exploratory_status=self.status, exploratory_traversal_passed=passed,
                    max_intrusion_m=self.max_intrusion, first_over_10cm_step=self.first_tolerance_step,
                    original_intrusion_steps=self.intrusion_steps, first_shared_crossing_step=self.first_shared_crossing,
                    first_stable_merge_step=self.first_stable_merge, first_stable_recovery_step=self.first_stable_recovery,
                    gate_station_m=self.final_gate_m, limits=dict(stable_steps=STABLE_STEPS, s_curve_tolerance_m=MARGIN_TOLERANCE))


def first_image_gate(camera, pair):
    """Compare the original first RGB and canvas hashes before the first large-model inference."""
    import json
    from pathlib import Path
    gate = Path('/pilot-camera.json')
    if not gate.is_file():  # CD210's two-graph worker matches its history inside the original adapter.
        return
    expected = json.loads(gate.read_text())
    if (camera.variant != expected['input_variant'] or camera.last_source_rgb_sha256 != expected['rows'][0]['source_sha256']
            or [pair.road.sha256, pair.wide.sha256] != expected['rows'][0]['canvas_sha256']):
        raise ValueError('model trial first live images differ from fresh camera probes')
