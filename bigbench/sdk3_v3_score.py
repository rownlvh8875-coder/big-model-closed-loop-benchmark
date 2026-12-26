"""Pinned exploratory P1 scoring on already verified receipts. No v2 result writes."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import fmean

from . import sdk3_v3_metrics as metrics

RUBRIC_SHA256 = "8d77b63599a2fc4cae4b2efdff979713e5dc49e294346eba21de2c8d668545a9"
DIGEST = re.compile(r"[a-f0-9]{64}")
FAMILIES = {"T1": 6, "T2": 12, "T3": 4, "T4": 8, "T5": 2, "T6": 8}


def load_rubric(path):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != RUBRIC_SHA256:
        raise ValueError("v3 draft differs from 5177c568")
    return json.loads(raw)


def normalized(spec, row):
    """Return a fraction or None for undefined data. Keep symbolic anchors explicit."""
    key = spec["id"].split("_", 1)[0]
    x = row.get(key)
    if key == "G1" and row.get("G5") is True:
        return spec["collision_score"] / 100
    if key == "S3" and row.get("recovery") == "no_recovery_observed":
        return spec["no_recovery_score"] / 100
    if x is None:
        return None
    if key == "S5":
        if type(x) is not bool:
            raise ValueError("S5 must be a departure flag")
        return float(not x)
    if key == "R5":
        if x == ">200":
            return 1.
        if type(x) is not int or x not in (0, 100, 200):
            raise ValueError("Unknown T3 delay")
        # The pinned draft has no numeric distance between 200 and '>200'.
        # Avoid silently choosing 200 or 300 ms as a replacement full-score anchor.
        return 0. if x == 0 else None
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("Invalid numerical metric")
    if key in ("P3", "R3"):
        x = abs(x)
    if key == "P5":
        x = abs(x - 1.)
    return min(1., max(0., (x - spec["anchor_0"]) / (spec["anchor_100"] - spec["anchor_0"])))


def section_scores(rubric, rows):
    """Compute coverage over planned originals. Determinism repeats have no weight."""
    sections = []
    for section in rubric["sections"]:
        tests = section["tests"]
        expected = sum(FAMILIES[t] for t in tests)
        used = [row for row in rows if row["track"] in tests]
        if any(Counter(r["track"] for r in used)[t] > FAMILIES[t] for t in tests):
            raise ValueError("Too many primary conditions")
        detail = {}
        for spec in section["metrics"]:
            key = spec["id"].split("_", 1)[0]
            values = [normalized(spec, r) for r in used if key in r]
            eligible = [x for x in values if x is not None]
            incomplete_anchor = key == "R5" and any(r.get("R5") in (100, 200) for r in used)
            points = spec["weight"] * fmean(eligible) if eligible and not incomplete_anchor else None
            detail[key] = dict(samples=len(eligible), observed=len(values), points=points,
                               weight=spec["weight"], ambiguous_anchor=incomplete_anchor)
        parts = [m["points"] for m in detail.values()]
        sections.append(dict(section=section["name"], coverage=len(used)/expected, executed=len(used),
                             planned=expected, metrics=detail, weight=section["weight"],
                             points=math.fsum(parts) if None not in parts else None))
    complete = all(s["points"] is not None for s in sections)
    return dict(sections=sections, partial=any(s["coverage"] < .80 for s in sections),
                total=math.fsum(s["points"] for s in sections) if complete else None)


def _camera_sequence(run):
    fields = (("road_camera_sha256", "wide_camera_sha256") if run["track"] == "T6"
              else ("source_road_rgb_sha256", "source_wide_rgb_sha256",
                    "road_frame_sha256", "wide_frame_sha256"))
    rows = run["trace"] if run["track"] == "T6" else run["frames"]
    metrics._frames(rows)
    if run["steps"] != len(rows):
        raise ValueError("Incomplete trajectory")
    for f in rows:
        if not all(DIGEST.fullmatch(f.get(key, "")) for key in fields):
            raise ValueError("Missing camera hash")
    return [tuple(f[key] for key in fields) for f in rows]


def check_repeats(planned, runs):
    """Accept exactly the four preselected repeats from distinct verified processes."""
    repeats = [p for p in planned if p["repeat_of"] is not None]
    originals = {p["id"]: p for p in planned if p["repeat_of"] is None}
    if (len(planned) != 44 or len({p["id"] for p in planned}) != 44
            or Counter(p["track"] for p in originals.values()) != FAMILIES
            or len({p["model"] for p in planned}) != 1 or len(repeats) != 4
            or len({p["repeat_of"] for p in repeats}) != 4):
        raise ValueError("Expected one model and its 40+4 sealed plan")
    registered = {p["id"]: p for p in planned}
    owners = set()
    hashes = set()
    if any(p["status"] not in ("P0_CAMERA_BLOCKED", "PENDING_RUNTIME_ADMISSION") for p in planned):
        raise ValueError("Unexpected planned condition state")
    for key, run in runs.items():
        if key not in registered or registered[key]["status"] != "PENDING_RUNTIME_ADMISSION":
            raise ValueError("Unregistered or blocked condition")
        p = registered[key]
        if (run["model"] != p["model"] or run["track"] != p["track"] or run["id"] != key
                or run["status"] != "VERIFIED" or not run["process_uuid"] or run["process_uuid"] in owners
                or not DIGEST.fullmatch(run["model_sha256"])):
            raise ValueError("Unexpected model, process or unverified condition")
        owners.add(run["process_uuid"])
        hashes.add(run["model_sha256"])
        _camera_sequence(run)
    if len(hashes) > 1:
        raise ValueError("Mixed checkpoints")
    comparisons = []
    for rep in repeats:
        primary, second = rep["repeat_of"], rep["id"]
        if (primary not in originals or
                rep != dict(originals[primary], id=second, repeat_of=primary)):
            raise ValueError("Repeat configuration differs")
        if primary not in runs or second not in runs:
            comparisons.append(dict(id=primary, status="MISSING"))
            continue
        a, b = (runs[k] for k in (primary, second))
        x, y = _camera_sequence(a), _camera_sequence(b)
        first = next((i for i, (u, v) in enumerate(zip(x, y), 1) if u != v), None)
        if first is None and len(x) != len(y):
            first = min(len(x), len(y)) + 1
        match = first is None and a["outcome"] == b["outcome"]
        comparisons.append(dict(id=primary, status="MATCH" if match else "MISMATCH", first_frame=first))
    return comparisons


def evaluate(planned, runs, rubric_path, *, unrun_reasons=None):
    """Consume one model's complete adjudication. Caller verifies source manifests and owners."""
    rubric = load_rubric(rubric_path)
    checks = check_repeats(planned, runs)
    result = dict(kind="exploratory_v3_draft", model=planned[0]["model"], repeat_checks=checks,
                  rubric_sha256=RUBRIC_SHA256, total=None)
    if any(c["status"] != "MATCH" for c in checks):
        return dict(result, status="HELD_DETERMINISM")
    absent = {p["id"] for p in planned if p["id"] not in runs}
    reasons = {p["id"]: "P0_CAMERA_BLOCKED" for p in planned if p["status"] == "P0_CAMERA_BLOCKED"}
    for key, reason in (unrun_reasons or {}).items():
        if key in reasons or key not in absent or not isinstance(reason, str) or not reason.strip():
            raise ValueError("Unrun reasons must refer to distinct unexecuted conditions")
        reasons[key] = reason
    result["unrun"] = reasons
    if absent - reasons.keys():
        return dict(result, status="PENDING", pending=sorted(absent - reasons.keys()))
    rows = {}
    causes = Counter()
    for p in planned:
        key, track = p["id"], p["track"]
        if p["repeat_of"] is not None or key not in runs:
            continue
        run = runs[key]
        row = dict(track=track, id=key)
        if track in ("T1", "T4"):
            row.update(metrics.bends(run["frames"], run["geometry"]))
        if track in ("T1", "T2", "T4"):
            row.update(metrics.safety(run["frames"]))
        if track == "T1":
            row.update(metrics.comfort(run["frames"]))
        if track == "T2":
            offsets = [f["route"]["lateral_right_m"] for f in run["frames"]]
            row.update(metrics.recovery(offsets, p["perturbation"]["initial_offset_m"]))
        if track == "T6":
            row.update(metrics.longitudinal(run["trace"]))
        else:
            attr = metrics.attribution(run["frames"], run["telemetry"], run["initial_state"])
            row["attribution"] = attr
            if attr["cause"] != "no_intrusion":
                causes[attr["cause"]] += 1
        rows[key] = row
    for direction in ("left_right", "right_left"):
        family = {p["injected_delay_ms"]: p["id"] for p in planned if p["track"] == "T3"
                  and p["direction"] == direction and p["repeat_of"] is None}
        family[0] = f"t1-fixed55-{direction}"
        if set(family) == {0, 100, 200} and all(k in rows for k in family.values()):
            samples = {ms: [f["route"]["lateral_right_m"] for f in runs[k]["frames"]]
                       for ms, k in family.items()}
            rows[family[200]].update(metrics.delay_sweep(samples))
    summary = section_scores(rubric, list(rows.values()))
    status = "HELD_MISSING_METRIC" if summary["total"] is None else "PARTIAL" if summary["partial"] else "READY"
    return {**result, **summary, "status": status, "conditions": list(rows.values()), "causes": dict(causes)}
