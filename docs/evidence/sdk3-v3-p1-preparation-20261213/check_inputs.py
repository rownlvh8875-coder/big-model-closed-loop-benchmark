"""Pre-closeout regression from a pinned PR #164 checkpoint. Produces no plan or model output."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from prepare import CATALOG, EVIDENCE, P0, check, eligible, p0_cases, read, receipt_proofs, sealed, sha


def rejected(function, *args):
    try:
        function(*args)
    except ValueError:
        return True
    raise AssertionError(f"Negative check did not reject {function.__name__}")


def regression(v2, catalog):
    sealed(v2)
    sealed(P0)
    results = v2/"c5a2b4de-v2-verified-20261212/verified-results.json"
    check(sha(results) == "c05ece082e98431cc94ae51feb64c9925cbd9b645ebb133578f6552078273b98"
          and sha(catalog) == CATALOG, "Different published checkpoint")
    data = read(results)
    inventory = read(catalog)
    campaign = read(v2/"campaign-plan.json")
    rows = data["verified_conditions"]
    rank = data["common_ranking"]
    models = eligible(rank, rows, campaign, inventory)
    check(list(models) == ["c5a2b4de"], "Wrong preliminary eligibility")
    model, = models
    candidate, = [r for r in rank if r["id"] == model]
    changed = deepcopy(rank)
    next(r for r in changed if r["id"] == model)["points"] += .01
    bad = {
        "missing_primary": rejected(eligible, rank, models[model][1:], campaign, inventory),
        "duplicate_primary": rejected(eligible, rank, rows + [models[model][0]], campaign, inventory),
        "incorrect_total": rejected(eligible, changed, rows, campaign, inventory),
        "missing_independent_camera_results": rejected(p0_cases, read(P0/"t4-model-free.json"),
                                                        read(P0/"t6-model-free.json")),
    }
    archive_index = read(EVIDENCE/"sdk3-v3-p1-metrics-20261213/inputs.json")
    source = {}
    for filename, digest in archive_index["zip_sha256"].items():
        archive = v2 / filename
        check(sha(archive) == digest, "Unexpected archive")
        with ZipFile(archive) as z:
            for name in z.namelist():
                if name.startswith(model+"/"):
                    check(name not in source, "Repeated archive entry")
                    source[name] = z.read(name)
    check(len(source) == 35, "Missing public receipts")
    # Repack only for a read-side integration test, never emit a closeout or camera certificate.
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        proofs = {}
        with ZipFile(root/f"{model}-simulator-receipts.zip", "x", ZIP_DEFLATED) as out:
            from hashlib import sha256
            for name, payload in source.items():
                _, track, scene, *_ = name.split("/")
                path = name.split("/", 1)[1]
                out.writestr(path, payload)
                proof = proofs.setdefault((track,scene), dict(model=model,track=track,condition=scene,run_files=[]))
                proof["run_files"].append(dict(entry=path, sha256=sha256(payload).hexdigest()))
        fixture = {"verified_condition_proofs": list(proofs.values())}
        args = root, model, models[model], candidate["checkpoint_sha256"], fixture
        receipt_proofs(*args)
        fixture["verified_condition_proofs"][0]["run_files"][0]["sha256"] = "0"*64
        bad["changed_receipt_hash"] = rejected(receipt_proofs, *args)
    return dict(classification="offline_preparation_test", inputs_commit=archive_index["source_commit"],
                checkpoint_id=model, verified_conditions=len(models[model]), calls_from_existing_runs=candidate["graph_calls"],
                primary_and_repeat_receipts=len(source), rejected_inputs=bad,
                sealed_final_plan=False, model_processes=0, graph_calls=0)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("v2", type=Path)
    p.add_argument("inventory", type=Path)
    args = p.parse_args()
    print(json.dumps(regression(args.v2, args.inventory), indent=2))
