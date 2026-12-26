"""Join sealed public P0 and v2 results. This program cannot launch a model."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
from camera_settings import bind
from zipfile import ZipFile

EVIDENCE = Path(__file__).resolve().parents[1]
P0 = EVIDENCE / "sdk3-v3-p0-20261210"
sys.path.insert(0, str(P0 / "tools"))
from p1_matrix import build, p0_cases, select  # noqa: E402

CATALOG = "f87c4840a6c6da49ec2121a98574c30ed20e0d20c663051ca861c16317635099"
RUBRIC = "fc3be6f45eb752b4c3594bf90e6741128b3051754d2e895f371007bf61330b85"
SDK = "27cd80fb1c06feaa7da8b5658cce918d1e3ab71c304a0c0ce42e30688ac008f3"


def check(ok, note):
    if not ok:
        raise ValueError(note)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def sealed(root):
    signed = set()
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        path = (root / rel).resolve()
        check(path.is_relative_to(root.resolve()) and path not in signed and sha(path) == digest,
              "Evidence integrity check failed")
        signed.add(path)
    check(signed == {p.resolve() for p in root.rglob("*") if p.is_file() and p != root/"SHA256SUMS"},
          "Evidence tree has uncovered files")


def case_key(row):
    return (row["group"], row["seed"], row["scenario"], row["repeats"])


def eligible(ranking, rows, campaign, inventory):
    cases = {case_key(row) for row in campaign["cases"]}
    check(len(cases) == 19 and sum(k[-1] for k in cases) == 35, "Wrong v2 schedule")
    pins = {r["path"][:8]: r["sha256"] for r in inventory["candidates"]}
    good = {}
    for model in campaign["models"]:
        results = [r for r in rows if r["model"] == model and r["status"] == "VERIFIED"]
        keys = {case_key(r) for r in results}
        check(len(keys) == len(results) and keys <= cases, "Duplicated or unregistered v2 case")
        scores = [r for r in ranking if r["id"] == model]
        if keys != cases:
            check(not scores, "Incomplete candidate was ranked")
            continue
        check(len(scores) == 1, "Complete candidate is missing its unique rank")
        score, = scores
        check(score["checkpoint_sha256"] == pins[model] and score["verified_conditions"] == 19 and
              sum(r["processes"] for r in results) == score["processes"] == 35 and
              sum(r["graph_calls"] for r in results) == score["graph_calls"] <= 19880 and
              sum(r["passed"] for r in results) == score["passed"] and
              sum(r["repeated"] is True for r in results) == score["strict_repeat_passed"] and
              all(r["processes"] == r["repeats"] and 0 < r["graph_calls"] <= 600*r["processes"]
                  and (r["repeated"] is None if r["repeats"] == 1 else type(r["repeated"]) is bool)
                  for r in results) and
              math.isclose(math.fsum(r["points"] for r in results), score["points"], abs_tol=1e-9, rel_tol=0),
              "Score and verified v2 conditions disagree")
        good[model] = results
    check(bool(good), "No fully verified new model")
    return good


def receipt_proofs(root, model, rows, pin, terminal):
    proofs = [p for p in terminal["verified_condition_proofs"] if p["model"] == model]
    index = {(r["group"], f"{r['seed']}-{r['scenario']}"): r for r in rows}
    check(len(proofs) == len(index) == 19, "Expected 19 case manifests")
    expected = set()
    with ZipFile(root / f"{model}-simulator-receipts.zip") as z:
        for proof in proofs:
            track, condition = proof["track"], proof["condition"]
            row = index.pop((track, condition))
            paths = {f"{track}/{condition}/run.json"} if track == "longitudinal" else {
                f"{track}/{condition}/run-{i}/run.json" for i in range(2)}
            check({f["entry"] for f in proof["run_files"]} == paths and
                  len(proof["run_files"]) == row["processes"], "Unexpected run layout")
            calls = 0
            for f in proof["run_files"]:
                raw = z.read(f["entry"])
                run = json.loads(raw)
                n = len(run["trace" if track == "longitudinal" else "frames"])
                check(sha256(raw).hexdigest() == f["sha256"] and run["model_sha256"] == pin and
                      run["model_test_double"] is False and run["error"] is None and
                      run["actual_inference_bounds"] == [n,n] and run["seed"] == row["seed"]
                      and run["scenario"] == row["scenario"], "Unverified official input")
                calls += n
            check(calls == row["graph_calls"], "Inconsistent call totals")
            expected.update(paths)
        check(len(z.namelist()) == len(expected) == 35 and set(z.namelist()) == expected, "Unexpected ZIP")


def prepare(v2, catalog):
    sealed(v2)
    sealed(P0)
    check(sha(catalog) == CATALOG, "Inventory mismatch")
    inventory = read(catalog)
    scores = read(v2 / "v2-results.json")
    terminal = read(v2 / "terminal-evidence.json")
    selected = read(v2 / "p1-candidate-selection.json")
    campaign = read(v2 / "campaign-plan.json")
    check(terminal["supervisor_exit"] == 0 and scores["rubric_sha256"] == RUBRIC and
          selected["candidate_ready"] is True and len(scores["cases"]) == 57, "No verified closeout")
    required = {(model, case_key(r)) for model in campaign["models"] for r in campaign["cases"]}
    check(sha(v2/"campaign-plan.json") == "527bc0b2c6b61e838e19cfbce0fd93ed68004b23b6aa7dcaa1c3603284789a80"
          and {(r["model"], case_key(r)) for r in scores["cases"]} == required
          and all(r["status"] in ("VERIFIED", "UNVERIFIED") for r in scores["cases"])
          and sum(r["status"] == "VERIFIED" for r in scores["cases"]) == terminal["raw_case_count"],
          "Missing or duplicated case in final ledger")
    good = eligible(scores["common_ranking"], scores["cases"], campaign, inventory)
    check(len(good) == scores["verified_candidates"] == terminal["qualified_ranked_candidates"],
          "Candidate count mismatch")
    model = select(scores, set(good))
    check(model == selected["highest_fully_verified_new_model"], "Selection mismatch")
    pin, = [r["sha256"] for r in inventory["candidates"] if r["path"][:8] == model]
    receipt_proofs(v2, model, good[model], pin, terminal)
    t4, t6 = (read(P0 / f"{t}-model-free.json") for t in ("t4", "t6"))
    check(t4["exit_code"] == t6["camera_process_returncode"] == 0 and
          all(r["model_processes"] == r["graph_calls"] == r["server_returncode"] == 0
              and r["onnxruntime_imported"] is False and r["sdk_sha256"] == SDK
              and r["child_finalized_before_server_stop"] is True for r in (t4, t6)), "P0 owner or SDK differs")
    isolated = read(P0 / "t4-isolated-20261211/isolated-camera-results.json")
    cases = p0_cases(t4, t6, isolated)
    check(all(type(r["passed"]) is bool for r in cases), "Missing explicit P0 decisions")
    plan = bind(build(scores, inventory, cases), cases, t4["seed"], t6["seed"])
    check(plan["selected_new_model"] == model, "Planner selection mismatch")
    reasons = {r["id"]: r.get("error", "camera_alignment_or_geometry") for r in cases if not r["passed"]}
    counts = Counter(r["status"] for r in plan["planned"])
    return dict(plan, status_counts=dict(counts), unrun_camera_reasons=reasons,
                selected_sha256=pin, model_processes=0, graph_calls=0,
                p0_manifest_sha256=sha(P0/"SHA256SUMS"), v2_manifest_sha256=sha(v2/"SHA256SUMS"),
                official_inventory_sha256=CATALOG)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("v2", type=Path)
    p.add_argument("inventory", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    result = prepare(args.v2, args.inventory)
    with args.out.open("x") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
