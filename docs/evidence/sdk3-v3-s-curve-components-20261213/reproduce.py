"""Check termination on offline geometry using only zeroed arrays and synthetic actions."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from bigbench.full_s_receipts import recorded_route
from bigbench.kinematics import ModelAction
from bigbench.sdk3_v3_b6 import Recorder
from bigbench.sdk3_v3_trial import Trial


def synthetic_test(case, tmp):
    if case["id"] != "t4-r55-v15" or case["passed"] is not True:
        raise ValueError("Expected P0's qualified 55 m geometry")
    config = dict(status="PENDING_RUNTIME_ADMISSION", max_steps=1200, seed=20261109,
                  track="T4", radius_m=55, speed_mps=15)
    trial = Trial(config, recorded_route(case["geometry"]), Recorder(tmp))
    rows = []
    zero = ModelAction(0., 0.)
    slices = {"lane_lines": [0, 528], "road_edges": [536, 800], "plan": [917, 1907]}
    while not trial.outcome:
        f = trial.observe(zero, zero, raw=np.zeros(18452, dtype="float32"), vision_slices=slices)
        rows.append(dict(step=f["step"], time_s=f["time_s"], intrusion_m=f["route"]["intrusion_m"],
                         right_m=f["route"]["lateral_right_m"]))
    first = next(r["step"] for r in rows if r["intrusion_m"] > 0)
    if (first, trial.step, trial.outcome) != (13, 22, "FULL_DEPARTURE"):
        raise ValueError("Synthetic stop boundary changed")
    return dict(kind="synthetic_actions_on_recorded_geometry", source_case=case["id"], model_processes=0,
                graph_calls=0, rendered_frames=0, first_intrusion_step=first, last_step=trial.step,
                termination=trial.outcome, rows=rows)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]/"sdk3-v3-p0-20261210/t4-model-free.json"
    with TemporaryDirectory() as tmp:
        test = synthetic_test(json.loads(source.read_bytes())["cases"][0], Path(tmp))
    with args.out.open("x") as f:
        json.dump(test, f, indent=2)
        f.write("\n")
