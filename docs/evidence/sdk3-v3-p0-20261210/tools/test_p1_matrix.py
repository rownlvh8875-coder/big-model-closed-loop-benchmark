import copy
import json
from pathlib import Path
import unittest

from p1_matrix import SHARED_RENDERER_ERROR, build, p0_cases


class IndependentT4ResultsTests(unittest.TestCase):
    def setUp(self):
        evidence = Path(__file__).resolve().parents[1]
        self.t4 = json.loads((evidence / 't4-model-free.json').read_bytes())
        self.t6 = json.loads((evidence / 't6-model-free.json').read_bytes())
        self.isolated = {
            'prior_shared_worker_manifest_sha256': self.t4['source_manifest_sha256'],
            'manager_exit': 0,
            'model_processes': 0,
            'graph_calls': 0,
            'cases': [],
        }
        for original in self.t4['cases']:
            if original.get('error') != SHARED_RENDERER_ERROR:
                continue
            passed = original['speed_mps'] != 22
            receipt = {key: original[key] for key in ('id', 'track', 'radius_m', 'speed_mps')}
            receipt['passed'] = passed
            self.isolated['cases'].append({
                'case': original['id'],
                'receipt': receipt,
                'qualified': passed,
                'status': 'VERIFIED',
                'launcher_exit': 0,
                'docker_exit': 0,
                'owner_finalized_before_display_stop': True,
                'model_processes': 0,
                'graph_calls': 0,
            })

    def test_reconciles_only_affected_camera_cases_and_preserves_matrix_size(self):
        before = copy.deepcopy(self.t4)
        camera_results = p0_cases(self.t4, self.t6, self.isolated)
        self.assertEqual(self.t4, before)
        v2 = {'common_ranking': [{'id': 'c5a2b4de', 'points': 59.56,
                                  'verified_conditions': 19, 'processes': 35}]}
        catalog = {'candidates': [{'path': 'c5a2b4de/big_driving_supercombo.onnx'}]}
        plan = build(v2, catalog, camera_results)
        self.assertEqual(len(plan['planned']), 132)
        model = {row['id']: row['status'] for row in plan['planned'] if row['model'] == 'c5a2b4de'}
        self.assertEqual(model['t4-r55-v15'], 'PENDING_RUNTIME_ADMISSION')
        self.assertEqual(model['t4-r100-v15'], 'PENDING_RUNTIME_ADMISSION')
        self.assertEqual(model['t4-r100-v22'], 'P0_CAMERA_BLOCKED')
        self.assertEqual(model['t4-r250-v15'], 'P0_CAMERA_BLOCKED')

    def test_requires_independent_results_for_shared_process_failure(self):
        with self.assertRaisesRegex(ValueError, 'require independent results'):
            p0_cases(self.t4, self.t6)

    def test_rejects_unverified_or_mismatched_independent_results(self):
        for field, value in (
            ('status', 'NOT_STARTED'),
            ('graph_calls', 1),
            ('qualified', True),
        ):
            with self.subTest(field=field):
                results = copy.deepcopy(self.isolated)
                results['cases'][0][field] = value
                with self.assertRaises(ValueError):
                    p0_cases(self.t4, self.t6, results)


if __name__ == '__main__':
    unittest.main()
