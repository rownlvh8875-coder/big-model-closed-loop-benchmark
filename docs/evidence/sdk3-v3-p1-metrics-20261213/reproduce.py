"""Cross-check only observed prefix measurements against the frozen public v2 ZIPs."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
from zipfile import ZipFile

from bigbench import sdk3_v3_metrics as metrics
from bigbench.full_s_validation import STRICT

ROOT = Path(__file__).resolve().parent


def check(ok, note):
    if not ok:
        raise ValueError(note)


def close(a, b):
    return math.isclose(a, b, rel_tol=0., abs_tol=1e-9)


def calculate(run, track):
    if track == "longitudinal":
        trace = run["trace"]
        result = metrics.longitudinal(trace)
        check(close(result["G3"], run["minimum_synthetic_gap_m"]), "gap differs")
        check(close(result["G1"], run["minimum_ttc_s"]), "ttc differs")
        check(result["G5"] == run["collision_observed"], "collision differs")
        return result
    frames = run["frames"]
    safety = metrics.safety(frames)
    ys = [f["route"]["lateral_right_m"] for f in frames]
    margin = [f["route"]["lane_width_m"]/2 - abs(y) - .9 for f, y in zip(frames, ys)]
    first = next((i for i, m in enumerate(margin, 1) if m < 0), None)
    check(first == safety["first_intrusion_step"], "first intrusion differs")
    check(first in (len(frames), None), "not first-intrusion termination")
    check(close(max(0., -min(margin)), safety["S1"]), "depth differs")
    check((first is not None) == (run["outcome"] == "LANE_INTRUSION"), "outcome differs")
    # Never infer post-intrusion recovery or a full-trajectory score from a v2 prefix.
    out = dict(first_intrusion_step=first, S1=safety["S1"], peak_abs_offset_m=max(map(abs, ys)))
    if track != "ramps":
        lane = metrics.bends(frames, run["geometry"])
        check(close(lane["P1"], math.sqrt(math.fsum(y*y for y in ys)/len(ys))), "RMS differs")
        out.update(lane, **metrics.comfort(frames))
    return out


def rounded(v):
    if isinstance(v, float):
        return round(v, 8)
    if isinstance(v, list):
        return [rounded(x) for x in v]
    if isinstance(v, dict):
        return {k: rounded(x) for k, x in v.items()}
    return v


def audit(evidence):
    inputs = json.loads((ROOT / "inputs.json").read_bytes())
    cases = defaultdict(dict)
    owners = set()
    checkpoints = {}
    for archive, digest in inputs["zip_sha256"].items():
        path = evidence / archive
        check(sha256(path.read_bytes()).hexdigest() == digest, "wrong ZIP: " + archive)
        with ZipFile(path) as z:
            for entry in z.namelist():
                model, track, scenario, *tail = entry.split("/")
                long = track == "longitudinal"
                check(tail in ([["run.json"]] if long else [["run-0","run.json"], ["run-1","run.json"]]),
                      "unexpected receipt path")
                seq = 0 if long else int(tail[0][-1])
                raw = z.read(entry)
                d = json.loads(raw)
                check(scenario == f"{d['seed']}-{d['scenario']}", "case mismatch")
                check(d["model_test_double"] is False and not d["injected_session"]
                      and not d.get("real_vehicle_testing", False) and d["error"] is None, "invalid source")
                check(checkpoints.setdefault(model, d["model_sha256"]) == d["model_sha256"], "checkpoint mismatch")
                n = len(d["trace" if long else "frames"])
                check(d["actual_inference_bounds"] == [n, n], "uncertain or truncated trace")
                if not long:
                    check(d["process_uuid"] not in owners and d["trial_completed"] is True, "unverified repetition")
                    owners.add(d["process_uuid"])
                key = (model, track, scenario)
                check(seq not in cases[key], "duplicate receipt")
                cases[key][seq] = (d, sha256(raw).hexdigest(), n)
    items, held = [], []
    for (model, track, scenario), pair in sorted(cases.items()):
        long = track == "longitudinal"
        record = dict(model=model, group=track, condition=scenario, processes=len(pair),
                      source_sha256=[pair[i][1] for i in sorted(pair)], calls=sum(p[2] for p in pair.values()))
        if not long and set(pair) != {0, 1}:
            held.append(record)
            continue
        first = pair[0][0]
        observed = calculate(first, track)
        if not long:
            other = pair[1][0]
            check(first["outcome"] == other["outcome"] and len(first["frames"]) == len(other["frames"])
                  and all(all(a[k] == b[k] for k in STRICT) for a, b in zip(first["frames"], other["frames"])),
                  "strict pair differs")
            check(observed == calculate(other, track), "independent measurements differ")
        items.append(dict(**record, outcome=first["termination" if long else "outcome"],
                          strict_repeat=None if long else True, observed=observed))
    counts = dict(conditions=len(items), processes=sum(r["processes"] for r in items),
                  calls=sum(r["calls"] for r in items), paired=sum(r["strict_repeat"] is True for r in items),
                  conditions_by_id=dict(Counter(r["model"] for r in items)))
    check((len(items), counts["processes"], counts["calls"], len(held)) == (46, 86, 23588, 1),
          "different public checkpoint")
    return rounded(dict(classification="offline_v2_prefix_crosscheck", new_model_processes=0, new_graph_calls=0,
                        official_score_change=False, v3_scores=None, source_commit=inputs["source_commit"],
                        checkpoint_sha256=checkpoints, verified=counts, excluded_single_runs=held, cases=items))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("v2_evidence", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    report = audit(args.v2_evidence)
    with args.out.open("x") as f:
        json.dump(report, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")
    print(report["verified"])
