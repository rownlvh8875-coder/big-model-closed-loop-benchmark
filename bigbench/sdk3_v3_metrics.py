"""Offline SDK3 v3 draft measurements. No model, camera or control entry points."""
from __future__ import annotations

import math
from statistics import fmean

import numpy as np

DT = 0.05
HOLD = 20
MAX_STEPS = 1200


def _series(values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not 1 <= x.size <= MAX_STEPS or not np.isfinite(x).all():
        raise ValueError("Expected a finite 1–1200 step series")
    return x


def _frames(rows):
    if not 1 <= len(rows) <= MAX_STEPS:
        raise ValueError("Missing or over-budget trajectory")
    for step, f in enumerate(rows, 1):
        if f["step"] != step or not math.isclose(f["time_s"], step * DT, rel_tol=0, abs_tol=1e-9):
            raise ValueError("Discontinuous 20 Hz trace")


def _rms(x):
    return float(np.sqrt(np.mean(x * x)))


def _held(mask):
    """First index of a run of 20 qualifying ticks, including the final possible window."""
    if len(mask) < HOLD:
        return None
    counts = np.convolve(mask.astype(int), np.ones(HOLD, dtype=int), mode="valid")
    starts = np.flatnonzero(counts == HOLD)
    return int(starts[0]) if starts.size else None


def precision(offsets):
    y = _series(offsets)
    return {"P1": _rms(y), "P2": float(np.percentile(np.abs(y), 95))}


def tracking(stations, model_frd, geometry):
    """Correlate in distance, comparing FRD output to the right-positive road curvature."""
    s, m = _series(stations), _series(model_frd)
    ends = np.cumsum(_series([g["length_m"] for g in geometry]))
    right = -_series([g["curvature_1pm"] for g in geometry])
    if m.size != s.size or np.any(np.diff(ends) <= 0) or ends[0] <= 0:
        raise ValueError("Invalid model and road samples")
    missing = {"P4": None, "P5": None, "P5_abs_gain_minus_1": None}
    if np.any(np.diff(s) < 0):
        return missing
    # Use the same observed model grid for every shift. No extrapolation past either end.
    first, last = max(s[0], 15.), min(s[-1], ends[-1] - 15.)
    grid = np.arange(math.ceil(first * 4), math.floor(last * 4) + 1) / 4
    if grid.size < 3:
        return missing
    model = np.interp(grid, s, m)
    centered = model - model.mean()
    if np.ptp(model) == 0:
        return missing
    best = None
    for tick in range(-60, 61):
        lag = tick / 4
        k = right[np.searchsorted(ends, grid - lag, side="left")]
        if np.ptp(k) < 1e-9:
            continue
        road = k - k.mean()
        corr = float(road @ centered / (np.linalg.norm(road) * np.linalg.norm(centered)))
        key = (corr, -abs(tick), -tick)
        if best is None or key > best[0]:
            best = (key, lag, float(k @ model / (k @ k)))
    if best is None:
        return missing
    return {"P4": best[1], "P5": best[2], "P5_abs_gain_minus_1": abs(best[2] - 1)}


def bends(frames, geometry):
    """Post-step offsets, plus model curvature aligned to its pre-step observation."""
    _frames(frames)
    route = [f["route"] for f in frames]
    offsets = _series([r["lateral_right_m"] for r in route])
    lengths = _series([g["length_m"] for g in geometry])
    if np.any(lengths <= 0):
        raise ValueError("Empty lane")
    base = np.cumsum(np.r_[0., lengths[:-1]])
    positions = []
    curves = {}
    for r in route:
        i = r["lane_index"]
        if not 0 <= i < len(geometry) or geometry[i]["lane_id"] != r["lane_id"]:
            raise ValueError("Wrong lane geometry")
        k = geometry[i]["curvature_1pm"]
        positions.append(base[i] + r["longitudinal_m"])
        if abs(k) > 1e-6 and 1/3 <= r["longitudinal_m"] / lengths[i] <= 2/3:
            curves.setdefault(i, []).append(-math.copysign(1., k) * r["lateral_right_m"])
    by_curve = {str(i): fmean(curves[i]) if i in curves else None for i, g in enumerate(geometry)
                if abs(g["curvature_1pm"]) > 1e-6}
    known = [v for v in by_curve.values() if v is not None]
    # The first command has no preceding post-step route observation.
    lag = tracking(positions[:-1], [f["parent_model_action"]["curvature_1pm"] for f in frames[1:]],
                   geometry) if len(frames) > 1 else {"P4": None, "P5": None, "P5_abs_gain_minus_1": None}
    return {**precision(offsets), "P3_by_curve": by_curve, "P3": fmean(known) if known else None, **lag}


def safety(frames):
    _frames(frames)
    routes = [f["route"] for f in frames]
    y = _series([r["lateral_right_m"] for r in routes])
    width = _series([r["lane_width_m"] for r in routes])
    depth = _series([r["intrusion_m"] for r in routes])
    margin = width / 2 - 0.9 - np.abs(y)
    if (any(r["half_width_m"] != 0.9 for r in routes) or np.any(width <= 1.8)
            or np.any(depth < 0) or not np.allclose(depth, np.maximum(-margin, 0), rtol=0, atol=1e-9)):
        raise ValueError("Footprint and lane truth disagree")
    hits = np.flatnonzero(depth > 0)
    recovery, state = 0., "no_intrusion"
    if hits.size:
        start = int(hits[0])
        n = _held(margin[start:] >= .10 - 1e-12)
        recovery = n * DT if n is not None else None
        state = "recovered" if n is not None else "no_recovery_observed"
    velocity = np.diff(y) / DT
    valid = np.abs(velocity) > .05
    # Measure clearance to the edge in the direction of motion, also when crossing the center.
    gap = width[1:] / 2 - .9 - np.sign(velocity) * y[1:]
    tlc = np.maximum(0., gap[valid]) / np.abs(velocity[valid])
    return {"S1": float(depth.max()), "S2": hits.size * DT, "S3": recovery, "recovery": state,
            "S4": float(np.percentile(tlc, 5)) if tlc.size else None, "tlc_samples": int(tlc.size),
            "S5": bool(np.any(np.abs(y) - width / 2 >= .5)),
            "first_intrusion_step": int(hits[0]) + 1 if hits.size else None}


def recovery(offsets, initial_offset):
    """T2 measurements use the prescribed initial offset, never the first observed deflection."""
    y = _series(offsets)
    if not math.isfinite(initial_offset):
        raise ValueError("Invalid initial offset")
    i = _held(np.abs(y) <= .15)
    overshoot = None
    if initial_offset:
        opposite = -math.copysign(1., initial_offset) * y
        overshoot = 100 * max(0., float(opposite.max())) / abs(initial_offset)
    return {"R1": (i + 1) * DT if i is not None else None, "R2": overshoot,
            "R3": float(y[i:i+60].mean()) if i is not None and i + 60 <= len(y) else None}


def delay_sweep(offsets_by_ms):
    if set(offsets_by_ms) != {0, 100, 200}:
        raise ValueError("T3 requires its T1 control and both delay conditions")
    rms, amplitudes = [], {}
    for delay in (0, 100, 200):
        y = _series(offsets_by_ms[delay])
        rms.append(_rms(y))
        if y.size < 100:  # less than one 0.2 Hz cycle
            amplitudes[delay] = None
            continue
        a = 2 * np.abs(np.fft.rfft(y - y.mean())) / y.size
        if y.size % 2 == 0:
            a[-1] /= 2
        amplitudes[delay] = float(a[np.fft.rfftfreq(y.size, DT) >= .2].max())
    onset = ">200"
    for delay, amplitude in amplitudes.items():
        if amplitude is None or amplitude > .3:
            onset = None if amplitude is None else delay
            break
    return {"R4": (rms[-1] - rms[0]) / 2, "R5": onset, "amplitudes_m": amplitudes}


def comfort(frames):
    _frames(frames)
    k = _series([f["applied_world_action"]["curvature_1pm"] for f in frames])
    v = _series([f["speed_mps"] for f in frames])
    if len(k) < 2:
        return {"C1": None, "C2": None}
    derivative = np.diff(k) / DT
    signs = np.sign(derivative[np.abs(derivative) >= .001])
    return {"C1": _rms(v[1:] ** 2 * derivative),
            "C2": int(np.count_nonzero(np.diff(signs))) * 10 / (len(k) * DT)}


def longitudinal(trace):
    _frames(trace)
    visible = [f for f in trace if f["lead_in_target_lane"] is True]
    if not visible:
        raise ValueError("No observed in-lane target")
    gap = _series([f["gap_m"] for f in visible])
    closing = _series([f["ego_speed_mps"] - f["lead_speed_mps"] for f in visible])
    ttc = gap[closing > 0] / closing[closing > 0]
    accel = _series([f["raw_model_accel_mps2"] for f in trace])
    braking = (np.diff(accel) / DT)[accel[1:] < 0]
    return {"G1": float(ttc.min()) if ttc.size else None,
            "G2": float(np.percentile(ttc, 5)) if ttc.size else None,
            "G3": float(gap.min()), "G4": _rms(braking) if braking.size else None,
            "G5": bool(np.any(gap <= 0)), "ttc_samples": int(ttc.size)}


def attribution(frames, telemetry, initial_state):
    """Classify the 20 *preceding* observations, censoring unmeasured horizons."""
    from .sdk3_v3_b6 import EgoPose

    _frames(frames)
    if len(telemetry) != len(frames) or any(t["step"] != f["step"] for t, f in zip(telemetry, frames)):
        raise ValueError("B6 alignment differs from the trajectory")
    first = next((i for i, f in enumerate(frames) if f["route"]["intrusion_m"] > 0), None)
    if first is None:
        return {"cause": "no_intrusion"}
    result = {"first_intrusion_step": first + 1, "cause": "unclassified", "observations": min(first, HOLD)}
    if first < HOLD:
        return dict(result, missing="pre_intrusion_window")
    window = telemetry[first-HOLD:first]
    if any(t["b6_status"] != "DECODED_PINNED_LAYOUT" for t in window):
        return dict(result, missing="b6_layout")
    if any(t["truth_lane_lines"][side][1] is None for t in window for side in (0, 1)):
        return dict(result, missing="truth_at_20m")
    errors = _series([abs(t["pred_lane_lines"][side][1] - t["truth_lane_lines"][side][1])
                      for t in window for side in (0, 1)])
    result["lane_mae_m"] = fmean(errors)
    if result["lane_mae_m"] > .30:
        return dict(result, cause="perception")
    # This is a centerline intersection at the *predicted longitudinal distance*.
    # A fixed 20 m lane sample is not generally the correct two-second reference.
    if any(t.get("truth_center_at_plan_2s_m") is None for t in window):
        return dict(result, missing="plan_center_at_2s")
    result["plan_mae_m"] = fmean(_series([abs(t["pred_plan_y"][1] - t["truth_center_at_plan_2s_m"])
                                         for t in window]))
    if result["plan_mae_m"] >= .50:
        return dict(result, cause="planning")
    # Commands for frame i start from the pre-step pose. Post-step i+39 is t+2 s.
    if first + 39 > len(frames):
        return dict(result, missing="subsequent_2s_trajectory")
    differences = []
    for i, t in enumerate(window, first-HOLD):
        if i == 0:
            pose = EgoPose(initial_state["x"], initial_state["y"], initial_state["heading"])
        else:
            before = frames[i-1]
            pose = EgoPose(before["world_x_m"], before["world_y_m"], before["heading_rad"])
        after = frames[i+39]
        _, actual = pose.frd_xy(after["world_x_m"], after["world_y_m"])
        differences.append(abs(actual - t["pred_plan_y"][1]))
    result["tracking_mae_m"] = fmean(_series(differences))
    if result["tracking_mae_m"] >= .30:
        result["cause"] = "tracking"
    return result
