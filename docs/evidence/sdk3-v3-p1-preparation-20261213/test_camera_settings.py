from copy import deepcopy
import unittest

from camera_settings import bind
from prepare import P0, read
from p1_matrix import matrix


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.cases = [case for track in ("t4","t6") for case in read(P0/f"{track}-model-free.json")["cases"]]
        good = {case["id"] for case in self.cases if case["passed"]}
        rows = [dict(r, max_steps=1200, repeat_of=None, status=(
            "P0_CAMERA_BLOCKED" if r["track"] in ("T4","T6") and r["id"] not in good
            else "PENDING_RUNTIME_ADMISSION")) for r in matrix()]
        repeated = next(r for r in rows if r["id"] == "t6-cut-in-8")
        rows.append(dict(repeated, id="t6-cut-in-8-repeat", repeat_of=repeated["id"]))
        self.plan = dict(planned=rows)

    def test_preserves_unadmitted_rows_and_binds_primary_and_repeat(self):
        before = deepcopy(self.plan)
        result = bind(self.plan, self.cases, 20261109, 20261109)
        self.assertEqual(self.plan, before)
        self.assertTrue(all(p["seed"] == 20261109 for p in result["planned"]))
        self.assertEqual(sum(p["status"] == "P0_CAMERA_BLOCKED" for p in result["planned"]), 7)

    def test_bind_to_actual_t4_start_function(self):
        from bigbench.full_s_receipts import recorded_route
        from bigbench.sdk3_v3_trial import start
        result = bind(self.plan, self.cases, 20261109, 20261109)
        row = next(p for p in result["planned"] if p["id"] == "t4-r55-v15")
        lanes = recorded_route(next(c["geometry"] for c in self.cases if c["id"] == row["id"]))
        self.assertEqual(start(row, lanes)[-1], 15.)

    def test_bad_camera_seed_settings_and_admission_are_rejected(self):
        with self.assertRaises(ValueError):
            bind(self.plan, self.cases, 20261109, 20261110)
        for key, field, value in (("t4-r55-v15","seed",20261110), ("t4-r100-v8","status","PENDING_RUNTIME_ADMISSION"),
                                  ("t4-r55-v15","radius_m",100), ("t6-brake-8","brake_mps2",6),
                                  ("t6-cut-in-8-repeat","gap_at_merge_m",11), ("t6-stopped-v22","speed_mps",15)):
            with self.subTest(key=key, field=field):
                plan = deepcopy(self.plan)
                next(r for r in plan["planned"] if r["id"] == key)[field] = value
                with self.assertRaises(ValueError):
                    bind(plan, self.cases, 20261109, 20261109)
