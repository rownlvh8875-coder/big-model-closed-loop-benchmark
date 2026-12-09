import unittest

import numpy as np

from scripts.compare_sdk3_priority_ab import CAMERAS, compare_images


class PriorityImageComparisonTests(unittest.TestCase):
    def setUp(self):
        image = np.zeros((604, 964, 3), dtype=np.uint8)
        self.baseline = {(step, camera): image for step in range(1, 8) for camera in CAMERAS}

    def test_target_is_reported_as_a_difference_and_never_hides_other_pixels(self):
        changed = self.baseline.copy()
        changed[7, 'road'] = changed[7, 'road'].copy()
        changed[7, 'road'][494, 596, 0] = 1
        changed[7, 'road'][494, 597, 0] = 2
        changed[7, 'wide'] = changed[7, 'road']
        result = compare_images(self.baseline, changed)
        self.assertEqual(result['exact_images'], 12)
        self.assertEqual(result['changed_pixels_outside_target'], 3)
        road = result['images'][-2]
        self.assertEqual(road['target_rgb'], [[0, 0, 0], [1, 0, 0]])
        self.assertEqual(road['changed_pixel_count'], 2)

    def test_partial_receipts_cannot_claim_an_exact_match(self):
        missing = self.baseline.copy()
        del missing[7, 'wide']
        with self.assertRaisesRegex(ValueError, 'complete fourteen image comparisons'):
            compare_images(self.baseline, missing)
