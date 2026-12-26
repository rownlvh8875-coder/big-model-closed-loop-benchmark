"""Resolve the shared P0 seed and validate each executable T4/T6 configuration."""
from copy import deepcopy


def bind(plan, cases, t4_seed, t6_seed):
    if t4_seed != 20261109 or t6_seed != t4_seed:
        raise ValueError("Unexpected or inconsistent P0 seeds")
    table = {r["id"]: r for r in cases}
    if len(table) != len(cases):
        raise ValueError("Ambiguous P0 camera case")
    result = deepcopy(plan)
    for p in result["planned"]:
        if p.get("seed", t4_seed) != t4_seed:
            raise ValueError("P1 seed differs from the P0 observation")
        if p["track"] not in ("T4", "T6"):
            if "seed" not in p:
                raise ValueError("Missing registered route seed")
            continue
        p["seed"] = t4_seed
        case = table[p["repeat_of"] or p["id"]]
        if (case["track"] != p["track"] or case["speed_mps"] != p["speed_mps"]
                or type(case["passed"]) is not bool):
            raise ValueError("Condition or approach speed changed")
        if not case["passed"]:
            if p["status"] != "P0_CAMERA_BLOCKED":
                raise ValueError("Failed camera case must remain blocked")
            continue
        if (p["status"] != "PENDING_RUNTIME_ADMISSION" or case["changed_both_cameras"] is not True
                or not case["alignment"] or not all(r["passed"] is True for r in case["alignment"])):
            raise ValueError("P0 camera alignment was not confirmed")
        if p["track"] == "T4":
            if not (case["radius_m"] == p["radius_m"] and case["radius_ok"] is True
                    and case["ends_by_step_cap"] is True and 0 < case["required_steps"] <= p["max_steps"]):
                raise ValueError("T4 route or step budget differs")
        else:
            events = [{"time_s": 0., "acceleration_mps2": 0.}]
            if "brake_mps2" in p:
                events.append(dict(time_s=p["brake_start_s"], acceleration_mps2=-p["brake_mps2"]))
            expected = dict(name=p["scene"], ego_speed_mps=p["speed_mps"],
                            lead_speed_mps=p["lead_speed_mps"], initial_gap_m=p["gap_m"],
                            lead_events=events, merge_at_s=p.get("merge_at_s"))
            if (case["scene"] != expected or case.get("gap_at_merge_m") != p.get("gap_at_merge_m")
                    or case["event_ok"] is not True or case["road_coverage_ok"] is not True):
                raise ValueError("T6 event, gap or road coverage differs")
    return result
