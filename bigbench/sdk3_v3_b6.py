"""Read-only v3 telemetry for the pinned 33-sample split vision/plan layout."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import math
from pathlib import Path
import zlib

import numpy as np


N = 33
X_GRID = tuple(192.0 * (i / 32) ** 2 for i in range(N))
T_GRID = tuple(10.0 * (i / 32) ** 2 for i in range(N))
DISTANCES_M = (10.0, 20.0, 30.0)
PLAN_TIMES_S = (1.0, 2.0, 3.0)
MAX_STEPS = 1200
FULL_DEPARTURE_M = 0.5
REGISTERED_WIDTHS = {'lane_lines': 528, 'road_edges': 264, 'plan': 990}


def _vector(raw):
    array = np.asarray(raw)
    if array.ndim == 2 and array.shape[0] == 1:
        array = array[0]
    if array.ndim != 1 or array.size == 0 or array.size > 100_000 or array.dtype.kind != 'f':
        raise ValueError('B6 requires one bounded floating-point output vector')
    if not np.isfinite(array).all():
        raise ValueError('B6 model output is nonfinite')
    return array


def _block(raw, bounds, name):
    lo, hi = bounds[name]
    if type(lo) is not int or type(hi) is not int or lo < 0 or hi > len(raw) or hi - lo != REGISTERED_WIDTHS[name]:
        raise ValueError(f'Unregistered B6 output layout: {name}')
    return raw[lo:hi]


def _resample(mean_rows, grid, targets):
    return [[float(x) for x in np.interp(targets, grid, row)] for row in mean_rows]


def decode_outputs(vision, vision_slices, *, plan=None, plan_slices=None):
    """Apply the pinned upstream means layout (FRD +Y right, no control output)."""
    vision = _vector(vision)
    if plan is None:
        plan, plan_slices = vision, vision_slices
    else:
        if plan_slices is None:
            raise ValueError('Split plan output requires its own pinned slice table')
        plan = _vector(plan)
    lanes = _block(vision, vision_slices, 'lane_lines')[:4*N*2].reshape(4,N,2)
    edges = _block(vision, vision_slices, 'road_edges')[:2*N*2].reshape(2,N,2)
    plan_mean = _block(plan, plan_slices, 'plan')[:N*15].reshape(N,15)
    return dict(pred_lane_lines=_resample(lanes[1:3,:,0], X_GRID, DISTANCES_M),
                pred_road_edges=_resample(edges[:,:,0], X_GRID, DISTANCES_M),
                pred_plan_x=_resample(plan_mean[:,0][None,:], T_GRID, PLAN_TIMES_S)[0],
                pred_plan_y=_resample(plan_mean[:,1][None,:], T_GRID, PLAN_TIMES_S)[0])


@dataclass(frozen=True)
class EgoPose:
    x: float
    y: float
    heading: float

    def frd_xy(self,x,y):
        dx,dy=x-self.x,y-self.y
        c,s=math.cos(self.heading),math.sin(self.heading)
        return c*dx+s*dy, s*dx-c*dy


def _crossings(points, distances):
    values=[]
    for target in distances:
        # Find the first forward crossing along the registered route.
        value=None
        for (x0,y0),(x1,y1) in zip(points,points[1:]):
            if x0 <= target <= x1 and x1 > x0:
                value=y0+(y1-y0)*(target-x0)/(x1-x0)
                break
        values.append(value)
    return values


def truth_lanes(lanes, lane_index, station, ego):
    """Sample the exact native lane boundaries in the same ego-frame as B6."""
    if not 0<=lane_index<len(lanes):
        raise ValueError('B6 needs the active lane in the registered route')
    lane=lanes[lane_index]
    if not math.isfinite(station) or not 0<=station<=lane.length:
        raise ValueError('B6 station is outside the active lane')
    points=[[],[]]
    # A 250 m lookahead covers these forward requests with no extrapolation.
    remaining=250.
    for index in range(lane_index,len(lanes)):
        lane=lanes[index]
        start=station if index==lane_index else 0.
        limit=min(float(lane.length),start+remaining)
        samples=max(1,math.ceil((limit-start)/.25))
        for n in range(samples+1):
            s=start+(limit-start)*n/samples
            half=float(lane.width_at(s))/2
            for side,track in zip((-1,1),points):
                track.append(ego.frd_xy(*lane.position(s,side*half)))
        remaining-=limit-start
        if remaining<=0:
            break
    return [_crossings(track,DISTANCES_M) for track in points]


def termination(step, *, route_end, lane_width_m, signed_center_offset_m):
    """Continue through footprint intrusion and stop at the draft v3 boundaries."""
    if type(step) is not int or not 1<=step<=MAX_STEPS:
        raise ValueError('v3 step outside the 1,200-step cap')
    if (not math.isfinite(lane_width_m) or lane_width_m<=0
            or not math.isfinite(signed_center_offset_m)):
        raise ValueError('v3 needs finite native lane truth')
    if abs(signed_center_offset_m)-lane_width_m/2>=FULL_DEPARTURE_M:
        return 'FULL_DEPARTURE'
    if route_end:
        return 'ROUTE_END'
    if step==MAX_STEPS:
        return 'TIME_LIMIT'
    return None


class Recorder:
    """Record measurements for an explicitly registered family or seal unknown output bytes."""
    def __init__(self, raw_output_directory: Path):
        self.raw_output_directory=raw_output_directory
        self.rows=[]

    def capture(self, step, *, raw, curvature, accel, truth, vision_slices=None,
                plan=None, plan_slices=None, injected_delay_ms=0, perturbation=None):
        if (type(step) is not int or step!=len(self.rows)+1 or step>MAX_STEPS
                or not math.isfinite(curvature) or not math.isfinite(accel)
                or injected_delay_ms not in (0,100,200)):
            raise ValueError('invalid B6 measurement sequence or metadata')
        if (len(truth)!=2 or any(len(r)!=3 for r in truth)
                or any(v is not None and not math.isfinite(v) for r in truth for v in r)):
            raise ValueError('B6 needs paired lane truth or explicit unavailable points')
        row=dict(step=step,model_curvature_1pm=float(curvature),model_accel_mps2=float(accel),
                 truth_lane_lines=truth, inferred_lateral_frame='MODEL_BODY_FRD_Y_RIGHT',
                 injected_delay_ms=injected_delay_ms,perturbation=perturbation)
        parsed=None
        if vision_slices is not None and set(REGISTERED_WIDTHS)-{'plan'}<=set(vision_slices):
            try:
                parsed=decode_outputs(raw,vision_slices,plan=plan,plan_slices=plan_slices)
            except (KeyError,ValueError):
                pass
        if parsed is not None:
            row.update(b6_status='DECODED_PINNED_LAYOUT',**parsed)
        else:
            files={}
            for name, data in (('vision_or_combined',raw),('plan',plan)):
                if data is None:
                    continue
                array=np.ascontiguousarray(_vector(data))
                payload=array.tobytes()
                filename=f'{step:04d}-{name}.bin.zlib'
                with (self.raw_output_directory/filename).open('xb') as f:
                    f.write(zlib.compress(payload))
                files[name]=dict(file=filename,sha256=sha256(payload).hexdigest(),dtype=array.dtype.str,count=array.size)
            row.update(b6_status='RAW_UNDECODED', raw_outputs=files,
                       pred_lane_lines=None,pred_road_edges=None,pred_plan_x=None,pred_plan_y=None)
        self.rows.append(row)
        return row


def record_plan_center(row, lanes, lane_index, station, ego):
    """Attach native centerline truth at the FRD X of the predicted two-second plan."""
    row["truth_center_at_plan_2s_m"] = None
    if row["b6_status"] != "DECODED_PINNED_LAYOUT":
        return
    target = row["pred_plan_x"][1]
    if not math.isfinite(target) or target <= 0:
        return
    if not 0 <= lane_index < len(lanes) or not 0 <= station <= lanes[lane_index].length:
        raise ValueError("Outside recorded lane geometry")
    remaining = 250.
    for index in range(lane_index, len(lanes)):
        lane = lanes[index]
        start = station if index == lane_index else 0.
        length = min(float(lane.length) - start, remaining)
        count = max(1, math.ceil(length / .25))
        points = [ego.frd_xy(*lane.position(start + length * j / count, 0.)) for j in range(count+1)]
        value = _crossings(points, (target,))[0]
        if value is not None:
            row["truth_center_at_plan_2s_m"] = value
            return
        remaining -= length
        if remaining <= 0:
            return
