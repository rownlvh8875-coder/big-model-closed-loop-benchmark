"""Offline checks. No graph calls, camera capture, real vehicle or trial launch."""
import sys
import json
import unittest
from pathlib import Path
from collections import Counter
import numpy as np

import native
import follow
from bigbench.sdk3_v3_b6 import Recorder, decode_outputs
from bigbench.kinematics import ModelAction
from bigbench.full_s_receipts import recorded_route
from bigbench.sdk3_v3_trial import Trial
from cd210_contract import official, stack_vision, new_queues, policy_inputs
from scenarios import T6

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT/'extra/plan.json').read_bytes())['planned']
FIRST = json.loads((ROOT/'logs/s-queue.json').read_bytes())
VISION = {'lane_lines':(117,645),'road_edges':(653,917)}
POLICY = {'plan':(0,990)}


class StraightLane:
    length=390.
    def width_at(self,s):
        return 3.5
    def position(self,s,r):
        return 10.+s,3.5-r
    def heading_theta_at(self,s):
        return 0.


class FollowChecks(unittest.TestCase):
    def test_partition(self):
        rest=follow.partition(PLAN,FIRST)
        self.assertEqual(Counter(r['model'] for r in rest),{'cd210':41,'1365126a':11,'c5a2b4de':12})
        self.assertEqual(len(set(map(follow.slot,FIRST+rest))),123)
        self.assertTrue(all(p['status']=='PENDING_RUNTIME_ADMISSION' for p in FIRST+rest))
        for p in rest:
            self.assertTrue((ROOT/'more-gates'/((p['repeat_of'] or p['id'])+'.json')).exists())

    def test_duplicate_prevention(self):
        for q in (FIRST[:-1],[*FIRST[:-1],FIRST[0]],FIRST+[FIRST[0]]):
            with self.assertRaises(ValueError):
                follow.partition(PLAN,q)

    def test_blocked_prevention(self):
        with self.assertRaises(ValueError):
            follow.partition(PLAN,[*FIRST[:-1],next(r for r in PLAN if r['status']=='P0_CAMERA_BLOCKED')])

    def test_split_contract(self):
        model=official()
        q=new_queues(model)
        inputs=policy_inputs(q,np.zeros((1,1576),dtype=np.float16))
        self.assertEqual(inputs['features_buffer'].shape,(1,25,512))
        self.assertEqual(inputs['desire_pulse'].shape,(1,25,8))
        self.assertEqual(stack_vision([np.zeros((2,6,128,256),dtype=np.uint8)]*5)['img'].shape,(1,12,128,256))
        with self.assertRaises(ValueError):
            stack_vision([np.empty(1)]*4)

    def test_b6_split(self):
        vision=np.zeros(1576,np.float16)
        vision[117:117+264]=2
        vision[653:653+132]=5
        out=decode_outputs(vision,VISION,plan=np.zeros(1000,np.float16),plan_slices=POLICY)
        self.assertEqual(out['pred_lane_lines'],[[2]*3]*2)
        self.assertEqual(out['pred_road_edges'],[[5]*3]*2)

    def test_straight(self):
        for p in T6:
            t=native.Straight(p,[StraightLane(),StraightLane()],Recorder(ROOT))
            zero=ModelAction(0.,0.)
            while t.step<41 and not t.outcome:
                f=t.observe(zero,zero,raw=np.zeros(1576,np.float16),vision_slices=VISION,
                            plan=np.zeros(1000,np.float16),plan_slices=POLICY)
            if 'merge_at_s' in p:
                self.assertTrue(f['lead_in_target_lane'])
                self.assertAlmostEqual(f['gap_m'],p['gap_at_merge_m']-.15)
            elif p['lead_speed_mps']==0:
                self.assertEqual(t.outcome,'LEAD_GAP_NONPOSITIVE')
            else:
                self.assertAlmostEqual(f['lead_speed_mps'],15.-p['brake_mps2']*1.05)
            self.assertEqual(t.recorder.rows[0]['b6_status'],'DECODED_PINNED_LAYOUT')


if __name__=='__main__':
    unittest.main()
