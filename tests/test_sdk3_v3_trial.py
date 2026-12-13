"""Synthetic actions on recorded SDK3 geometry. No ONNX or native renderer."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from bigbench.full_s_receipts import recorded_route
from bigbench.kinematics import ModelAction
from bigbench.sdk3_v3_b6 import Recorder
from bigbench.sdk3_v3_trial import CurvatureDelay, Trial, start

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT/"docs/evidence/sdk3-v3-p0-20261210/t4-model-free.json"
BASE = dict(status="PENDING_RUNTIME_ADMISSION", max_steps=1200, seed=20261109)
SLICES = {"lane_lines": [0, 528], "road_edges": [536, 800], "plan": [917, 1907]}


class Straight:
    length = 60.
    index = ("start", ">>>", 1)

    def position(self, s, r):
        return s, -r

    def heading_theta_at(self, _):
        return 0.

    def width_at(self, _):
        return 3.5


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.lanes = recorded_route(json.loads(FIXTURE.read_bytes())["cases"][0]["geometry"])
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.recorder = Recorder(Path(folder.name))
        self.raw = np.zeros(18452, dtype=np.float32)

    def test_t1_modes(self):
        for group, speed in (("fixed55", 8.), ("integrated55", None)):
            p = dict(BASE, track="T1", group=group, direction="left_right")
            _, station, state, override = start(p, self.lanes)
            self.assertAlmostEqual(station, .12 * self.lanes[0].length)
            self.assertEqual(state.speed, 8.)
            self.assertEqual(override, speed)
        with self.assertRaises(ValueError):
            start(dict(p, group="integrated45"), self.lanes)
        with self.assertRaises(ValueError):
            start(dict(p, direction="right_left"), self.lanes)

    def test_t2_real_straight_required_and_signed_offset(self):
        self.lanes[0].index = (">>>", "curve", 1)
        p = dict(BASE, track="T2", pose="upstream_straight_30m",
                 perturbation=dict(initial_offset_m=.6, initial_heading_deg=0.))
        for upstream in ([], [Straight(), Straight()]):
            with self.assertRaises(ValueError):
                start(p, self.lanes, upstream)
        route, s, state, override = start(p, self.lanes, [Straight()])
        self.assertEqual(len(route), 4)
        self.assertEqual((s, state.x, state.y, state.heading, override), (30., 30., -.6, 0., 8.))

    def test_t2_heading_is_only_initial(self):
        p = dict(BASE, track="T2", pose="first_curve_entry",
                 perturbation=dict(initial_offset_m=0., initial_heading_deg=-2.))
        run = Trial(p, self.lanes, self.recorder)
        self.assertEqual(run.station, 0.)
        self.assertAlmostEqual(run.state.heading, -math.radians(2))
        for _ in range(2):
            run.observe(ModelAction(-.01, 1.), ModelAction(.01, 1.), raw=self.raw, vision_slices=SLICES)
        self.assertAlmostEqual(run.state.heading, -math.radians(2)+.008)
        self.assertEqual(run.state.speed, 8.)
        self.assertEqual(self.recorder.rows[-1]["perturbation"], p["perturbation"])

    def test_t3_only_delays_world_curvature(self):
        for delay in (0, 100, 200):
            queue = CurvatureDelay(delay)
            actions = [ModelAction(i*.001, i/10) for i in range(1, 8)]
            out = [queue.advance(a) for a in actions]
            self.assertEqual([a.acceleration_mps2 for a in out], [a.acceleration_mps2 for a in actions])
            self.assertEqual([a.curvature_1pm for a in out],
                             ([0.]*(delay//50) + [a.curvature_1pm for a in actions])[:len(out)])
        with self.assertRaises(ValueError):
            CurvatureDelay(150)

    def test_b6_lagged_and_original_actions_stay_distinct(self):
        p = dict(BASE, track="T3", direction="left_right", injected_delay_ms=100)
        run = Trial(p, self.lanes, self.recorder)
        self.raw[917:917+495].reshape(33, 15)[:,0] = 12.
        before = self.raw.copy()
        frames = [run.observe(ModelAction(-k, 2.), ModelAction(k, 2.), raw=self.raw, vision_slices=SLICES)
                  for k in (.01, .02, .03)]
        self.assertEqual([f["applied_world_action"]["curvature_1pm"] for f in frames], [0., 0., .01])
        self.assertEqual([t["model_curvature_1pm"] for t in self.recorder.rows], [-.01, -.02, -.03])
        self.assertEqual(frames[-1]["undelayed_world_action"]["curvature_1pm"], .03)
        self.assertIsNotNone(self.recorder.rows[0]["truth_center_at_plan_2s_m"])
        self.assertTrue(all(t["injected_delay_ms"] == 100 for t in self.recorder.rows))
        np.testing.assert_array_equal(self.raw, before)

    def test_t4_block_and_termination(self):
        p = dict(BASE, track="T4", radius_m=55, speed_mps=15)
        with self.assertRaises(ValueError):
            start(dict(p, status="P0_CAMERA_BLOCKED"), self.lanes)
        run = Trial(p, self.lanes, self.recorder)
        observed = []
        for _ in range(40):
            row = run.observe(ModelAction(0., 0.), ModelAction(0., 0.), raw=self.raw, vision_slices=SLICES)
            observed.append(row["route"]["intrusion_m"])
            if run.outcome:
                break
        self.assertEqual(run.outcome, "FULL_DEPARTURE")
        self.assertGreater(sum(d > 0 for d in observed), 1)
        self.assertGreaterEqual(observed[-1], 1.4)
        self.assertEqual(run.state.speed, 15.)
        with self.assertRaises(ValueError):
            run.observe(ModelAction(0., 0.), ModelAction(0., 0.), raw=self.raw, vision_slices=SLICES)

    def test_bad_bridge_closes_trial_without_retry(self):
        run = Trial(dict(BASE, track="T1", group="fixed55", direction="left_right"), self.lanes, self.recorder)
        with self.assertRaisesRegex(ValueError, "bridge"):
            run.observe(ModelAction(.01, 0.), ModelAction(.01, 0.), raw=self.raw)
        self.assertEqual(run.outcome, "INCOMPLETE_STEP")
        with self.assertRaisesRegex(ValueError, "ended"):
            run.observe(ModelAction(.01, 0.), ModelAction(-.01, 0.), raw=self.raw)
        self.assertFalse(self.recorder.rows)


if __name__ == "__main__":
    unittest.main()
