import math
from pathlib import Path
import tempfile
import unittest
import zlib

import numpy as np

from bigbench.sdk3_v3_b6 import EgoPose, Recorder, T_GRID, X_GRID, decode_outputs, termination, truth_lanes


class V3B6Test(unittest.TestCase):
    def test_combined_and_split_pinned_values(self):
        vector=np.zeros(1782,dtype='float32')
        table={'lane_lines':(0,528),'road_edges':(528,792),'plan':(792,1782)}
        lane=vector[:264].reshape(4,33,2)
        for index in range(4):
            lane[index,:,0]=np.asarray(X_GRID)*.5+index
            lane[index,:,1]=99
        vector[528:660].reshape(2,33,2)[:,:,0]=[[ -5], [5]]
        mean=vector[792:1287].reshape(33,15)
        mean[:,0]=np.asarray(T_GRID)*8
        mean[:,1]=np.asarray(T_GRID)*.3
        actual=decode_outputs(vector,table)
        np.testing.assert_allclose(actual['pred_lane_lines'],[[6,11,16],[7,12,17]])
        self.assertEqual(actual['pred_road_edges'],[[-5]*3,[5]*3])
        np.testing.assert_allclose(actual['pred_plan_y'],[.3,.6,.9])
        self.assertEqual(actual,decode_outputs(vector[:792],table,plan=vector[792:],plan_slices={'plan':(0,990)}))

    def test_unrecognized_layout_seals_unmodified_values(self):
        raw=np.array([1.,2.,3.],dtype='<f2')
        with tempfile.TemporaryDirectory() as tmp:
            recorder=Recorder(Path(tmp))
            row=recorder.capture(1,raw=raw,curvature=.01,accel=-2.,truth=[[None]*3,[None]*3])
            self.assertEqual(row['b6_status'],'RAW_UNDECODED')
            receipt=row['raw_outputs']['vision_or_combined']
            self.assertEqual(zlib.decompress((Path(tmp)/receipt['file']).read_bytes()),raw.tobytes())
            with self.assertRaises(ValueError):
                recorder.capture(1,raw=raw,curvature=0.,accel=0.,truth=[[None]*3,[None]*3])

    def test_forward_lane_samples_and_censoring(self):
        class Lane:
            length=25
            def position(self,s,r):
                return r,s
            def width_at(self,s):
                return 3.5
        points=truth_lanes([Lane()],0,0,EgoPose(0.,0.,math.pi/2))
        np.testing.assert_allclose(points[0][:2],[-1.75,-1.75])
        np.testing.assert_allclose(points[1][:2],[1.75,1.75])
        self.assertIsNone(points[0][2])

    def test_stop_occurs_at_full_departure_not_footprint_intrusion(self):
        self.assertIsNone(termination(50,route_end=False,lane_width_m=3.5,signed_center_offset_m=.86))
        self.assertEqual(termination(50,route_end=True,lane_width_m=3.5,signed_center_offset_m=0.),'ROUTE_END')
        self.assertEqual(termination(50,route_end=False,lane_width_m=3.5,signed_center_offset_m=-2.25),'FULL_DEPARTURE')
        self.assertEqual(termination(1200,route_end=False,lane_width_m=3.5,signed_center_offset_m=0.),'TIME_LIMIT')
