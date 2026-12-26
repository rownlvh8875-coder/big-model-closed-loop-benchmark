from copy import deepcopy
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from bigbench import sdk3_v3_metrics as m
from bigbench import sdk3_v3_score as score
from bigbench.sdk3_v3_b6 import EgoPose, record_plan_center

RUBRIC = (Path(__file__).resolve().parents[1] /
          "docs/evidence/sdk3-evaluation-roadmap-20261210/rubric-v3-draft.json")


def frame(i, y, k=0.):
    return dict(step=i, time_s=.05*i, world_x_m=.4*i, world_y_m=-y, heading_rad=0.,
                speed_mps=8., applied_world_action={"curvature_1pm": k},
                parent_model_action={"curvature_1pm": -k}, route=dict(
                    lane_width_m=3.5, half_width_m=.9, lateral_right_m=y,
                    intrusion_m=max(0., abs(y)+.9-1.75), lane_index=0, lane_id="a", longitudinal_m=.4*i),
                road_frame_sha256="a"*64, wide_frame_sha256="b"*64,
                source_road_rgb_sha256="c"*64, source_wide_rgb_sha256="d"*64)


def series(ys):
    return [frame(i, y) for i, y in enumerate(ys, 1)]


class MeasurementTests(unittest.TestCase):
    def test_direction_and_last_window(self):
        for sign in (-1, 1):
            measured = m.safety(series([sign*.9, sign*.95, sign*.8] + [sign*.75]*20))
            self.assertAlmostEqual(measured["S1"], .1)
            self.assertEqual(measured["S2"], .10)
            self.assertAlmostEqual(measured["S3"], .15)
            self.assertEqual(measured["first_intrusion_step"], 1)
            self.assertFalse(measured["S5"])
        self.assertTrue(m.safety(series([2.25]))["S5"])
        self.assertIsNone(m.safety(series([.86] + [.7]*19))["S3"])
        self.assertEqual(m.safety(series([.85]))["S3"], 0.)
        self.assertAlmostEqual(m.safety(series([.7, .6]))["S4"], 1.45/2.)

    def test_integrity(self):
        for field, value in [("step", 3), ("time_s", .2)]:
            with self.assertRaises(ValueError):
                m.safety([dict(frame(1, .1), **{field: value})])
        row = frame(1, .9)
        row["route"]["intrusion_m"] = 0.
        with self.assertRaises(ValueError):
            m.safety([row])
        with self.assertRaises(ValueError):
            m.precision([math.nan])

    def test_equal_curve_weight_and_right_positive(self):
        geom = [dict(lane_id="a", length_m=60, curvature_1pm=-.02),
                dict(lane_id="b", length_m=60, curvature_1pm=.02)]
        frames = series([.4, .2, -.1, 5.])
        for f, i, s in zip(frames, (0,0,1,1), (21., 30., 36., 45.)):
            f["route"].update(lane_index=i, lane_id=geom[i]["lane_id"], longitudinal_m=s)
        self.assertAlmostEqual(m.bends(frames, geom)["P3"], .2)

    def test_spatial_shift_and_gain(self):
        geom = [dict(length_m=40., curvature_1pm=x) for x in (-.02, 0., .01)]
        stations = np.arange(0, 120, .25)
        model = np.where(stations <= 42, .04, np.where(stations <= 82, 0., -.02))
        values = m.tracking(stations, model, geom)
        self.assertEqual(values["P4"], 2.)
        self.assertAlmostEqual(values["P5"], 2.)
        self.assertIsNone(m.tracking([1., 2.], [.01, .01], geom)["P5"])

    def test_recovery_bias_and_zero_offset(self):
        row = m.recovery([.3, -.2] + [.12]*60, .6)
        self.assertAlmostEqual(row["R1"], .15)
        self.assertAlmostEqual(row["R2"], 100/3)
        self.assertAlmostEqual(row["R3"], .12)
        censored = m.recovery([.1]*19, 0.)
        self.assertEqual(censored, {"R1": None, "R2": None, "R3": None})

    def test_delay_spectrum_requires_observation(self):
        stable = [0.]*200
        wave = .4*np.cos(2*np.pi*np.arange(200)/20)
        signals = {0: stable, 100: wave, 200: stable}
        self.assertEqual(m.delay_sweep(signals)["R5"], 100)
        signals[100] = stable
        self.assertEqual(m.delay_sweep(signals)["R5"], ">200")
        signals[0] = stable[:80]
        self.assertIsNone(m.delay_sweep(signals)["R5"])
        with self.assertRaises(ValueError):
            m.delay_sweep({0: stable})

    def test_comfort_uses_applied_action(self):
        frames = [frame(i, 0., k) for i, k in enumerate([0., .001, .001, 0.], 1)]
        actual = m.comfort(frames)
        self.assertAlmostEqual(actual["C1"], 64 * .02 * math.sqrt(2/3))
        self.assertEqual(actual["C2"], 50.)

    def test_longitudinal_in_lane_only(self):
        trace = [dict(step=i, time_s=.05*i, gap_m=gap, lead_in_target_lane=i>=2,
                      ego_speed_mps=10, lead_speed_mps=v, raw_model_accel_mps2=a)
                 for i, (gap, v, a) in enumerate([(-2, 0, 0.), (12, 4, -.05), (10, 12, -.15)], 1)]
        row = m.longitudinal(trace)
        self.assertEqual(row["G1"], 2.)
        self.assertEqual(row["G2"], 2.)
        self.assertEqual(row["G3"], 10.)
        self.assertAlmostEqual(row["G4"], math.sqrt(2.5))
        self.assertFalse(row["G5"])
        trace[-1]["gap_m"] = 0
        self.assertTrue(m.longitudinal(trace)["G5"])

    def test_native_plan_target_is_not_a_fixed_20m_sample(self):
        class Lane:
            length = 22.
            def position(self, s, lateral):
                return (s, -s/20)
        row = dict(b6_status="DECODED_PINNED_LAYOUT", pred_plan_x=[4., 12., 24.])
        record_plan_center(row, [Lane()], 0, 0., EgoPose(0., 0., 0.))
        self.assertAlmostEqual(row["truth_center_at_plan_2s_m"], .6)
        row["pred_plan_x"][1] = 25.
        record_plan_center(row, [Lane()], 0, 0., EgoPose(0., 0., 0.))
        self.assertIsNone(row["truth_center_at_plan_2s_m"])

    def test_attribution_priority_and_censoring(self):
        frames = series([0.]*20 + [.9]*40)
        initial = dict(x=0, y=0, heading=0)
        b6 = [dict(step=i, b6_status="DECODED_PINNED_LAYOUT", pred_lane_lines=[[0., .4, 0.]]*2,
                   truth_lane_lines=[[0.]*3]*2, pred_plan_y=[0., .5, 0.], truth_center_at_plan_2s_m=0.)
              for i in range(1,61)]
        self.assertEqual(m.attribution(frames, b6, initial)["cause"], "perception")
        for t in b6:
            t["pred_lane_lines"] = [[0.]*3]*2
        self.assertEqual(m.attribution(frames, b6, initial)["cause"], "planning")
        for t in b6:
            t["pred_plan_y"][1] = 0.
        self.assertEqual(m.attribution(frames, b6, initial)["cause"], "tracking")
        self.assertEqual(m.attribution(frames[:21], b6[:21], initial)["missing"], "subsequent_2s_trajectory")
        b6[0]["b6_status"] = "RAW_UNDECODED"
        self.assertEqual(m.attribution(frames, b6, initial)["cause"], "unclassified")


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.rubric = score.load_rubric(RUBRIC)
        self.specs = {m["id"].split("_")[0]: m for s in self.rubric["sections"] for m in s["metrics"]}
        self.planned = [dict(track=t, id=f"{t}-{n}", model="example", repeat_of=None,
                             status="PENDING_RUNTIME_ADMISSION")
                        for t, number in score.FAMILIES.items() for n in range(number)]
        self.planned += [dict(p, id=p["id"]+"-repeat", repeat_of=p["id"]) for p in self.planned[:4]]
        self.runs = {p["id"]: dict(id=p["id"], track="T1", model="example", model_sha256="f"*64,
                                   process_uuid=f"owner-{i}", status="VERIFIED", outcome="ROUTE_END",
                                   frames=series([.1, .2]), steps=2)
                     for i, p in enumerate(self.planned) if p["track"] == "T1"}

    def test_only_pinned_rubric(self):
        with TemporaryDirectory() as folder:
            other = Path(folder) / "changed.json"
            other.write_bytes(RUBRIC.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                score.load_rubric(other)

    def test_anchor_directions_and_exceptions(self):
        def value(key, x, **other):
            return score.normalized(self.specs[key], {key: x, **other})
        self.assertEqual(value("S1", .01), 1.)
        self.assertEqual(value("S1", .9), 0.)
        self.assertAlmostEqual(value("S4", 1.75), .5)
        self.assertEqual(value("P3", -.25), .5)
        self.assertEqual(value("P5", .75), .5)
        self.assertEqual(value("S3", None, recovery="no_recovery_observed"), 0.)
        self.assertIsNone(value("S3", None))
        self.assertEqual(value("S5", True), 0.)
        self.assertEqual(value("G1", 5., G5=True), 0.)
        self.assertEqual(value("R5", ">200"), 1.)
        self.assertIsNone(value("R5", 100))
        with self.assertRaises(ValueError):
            value("P1", float("nan"))

    def test_coverage_excludes_repeats_and_reports_missing_metric(self):
        good = dict(P1=.1, P2=.25, P3=0., P5=1., S1=.01, S3=0., S4=3., S5=False, R1=1.,
                    R2=0., R3=0., R5=">200", C1=.3, C2=0., G1=3., G3=5., G4=1., G5=False)
        rows = [dict(good, track=p["track"]) for p in self.planned if p["repeat_of"] is None]
        result = score.section_scores(self.rubric, rows)
        self.assertEqual(result["total"], 100.)
        self.assertFalse(result["partial"])
        rows = [r for i, r in enumerate(rows) if i not in (22, 23, 24)]
        result = score.section_scores(self.rubric, rows)
        self.assertTrue(result["partial"])
        self.assertEqual(result["sections"][0]["coverage"], 11/14)
        self.assertEqual(result["sections"][1]["coverage"], 23/26)
        self.assertEqual(result["total"], 100.)
        for row in rows:
            row["G4"] = None
        self.assertIsNone(score.section_scores(self.rubric, rows)["total"])

    def test_repeat_mismatch_or_missing_holds_whole_model(self):
        self.assertEqual([v["status"] for v in score.check_repeats(self.planned, self.runs)], ["MATCH"]*4)
        self.runs["T1-0-repeat"]["frames"][-1]["source_wide_rgb_sha256"] = "0"*64
        held = score.evaluate(self.planned, self.runs, RUBRIC)
        self.assertEqual(held["status"], "HELD_DETERMINISM")
        self.assertIsNone(held["total"])
        self.assertEqual(held["repeat_checks"][0]["first_frame"], 2)
        del self.runs["T1-0-repeat"]
        self.assertEqual(score.evaluate(self.planned, self.runs, RUBRIC)["repeat_checks"][0]["status"], "MISSING")

    def test_pending_is_not_scored_and_camera_blocks_cannot_be_overridden(self):
        self.planned[22]["status"] = "P0_CAMERA_BLOCKED"
        result = score.evaluate(self.planned, self.runs, RUBRIC)
        self.assertEqual(result["status"], "PENDING")
        self.assertEqual(len(result["pending"]), 33)
        self.assertIsNone(result["total"])
        with self.assertRaises(ValueError):
            score.evaluate(self.planned, self.runs, RUBRIC, unrun_reasons={"T4-0": "overridden"})

    def test_three_ineligible_t4_rows_make_complete_adjudication_partial(self):
        import importlib.util
        import sys
        from unittest.mock import patch
        path = RUBRIC.parents[1] / "sdk3-v3-p0-20261210/tools/p1_matrix.py"
        spec = importlib.util.spec_from_file_location("p1_matrix", path)
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", [str(path.parent), *sys.path]):
            spec.loader.exec_module(module)
        v2 = {"common_ranking": [dict(id="newmodel", verified_conditions=19, processes=35, points=1.)]}
        catalog = {"candidates": [{"path": "newmodel/model.onnx"}]}
        receipts = [dict(r, passed=r.get("radius_m") != 250) for r in (*module.T4, *module.T6)]
        plan = module.build(v2, catalog, receipts)["planned"][:44]
        runs = {}
        for p in plan:
            if p["status"] == "P0_CAMERA_BLOCKED":
                continue
            key, track = p["id"], p["track"]
            run = dict(model=p["model"], id=key, track=track, process_uuid=key, status="VERIFIED",
                       model_sha256="e"*64, outcome="ROUTE_END")
            if track == "T6":
                run["trace"] = [dict(step=i, time_s=.05*i, ego_speed_mps=11., lead_speed_mps=10.,
                                     raw_model_accel_mps2=-.2, gap_m=7., lead_in_target_lane=True,
                                     road_camera_sha256="a"*64, wide_camera_sha256="b"*64)
                                for i in range(1, 101)]
                run["steps"] = 100
            else:
                run["geometry"] = [dict(lane_id="a", length_m=40., curvature_1pm=.01),
                                   dict(lane_id="b", length_m=40., curvature_1pm=-.01)]
                run["frames"] = series([.05*math.sin(.1*i) for i in range(200)])
                for i, f in enumerate(run["frames"]):
                    if i >= 100:
                        f["route"].update(lane_id="b", lane_index=1, longitudinal_m=.4*(i-99))
                    f["parent_model_action"]["curvature_1pm"] = -.01 if i <= 100 else .01
                run["steps"] = 200
                run["initial_state"] = dict(x=0., y=0., heading=0.)
                run["telemetry"] = [dict(step=i) for i in range(1, 201)]
            runs[key] = run
        summary = score.evaluate(plan, runs, RUBRIC)
        self.assertEqual(summary["status"], "PARTIAL")
        self.assertEqual(len(summary["conditions"]), 37)
        self.assertEqual(len(summary["unrun"]), 3)
        self.assertTrue(0 < summary["total"] <= 100)
        self.assertEqual(summary["sections"][0]["coverage"], 11/14)

    def test_reject_duplicate_owners_bad_inputs_and_changed_schedules(self):
        for field, value in (("model_sha256", "e"*64), ("steps", 1), ("process_uuid", "owner-0")):
            with self.subTest(field=field):
                runs = deepcopy(self.runs)
                runs["T1-0-repeat"][field] = value
                with self.assertRaises(ValueError):
                    score.check_repeats(self.planned, runs)
        self.planned[-1]["speed_mps"] = 88
        with self.assertRaises(ValueError):
            score.check_repeats(self.planned, self.runs)


if __name__ == "__main__":
    unittest.main()
