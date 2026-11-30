import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from auto_plan import recover_partition_bands


class NovelPartitionSupportTests(unittest.TestCase):
    def recover(self, start, end, existing=None):
        image = Image.new('RGB', (480, 180), 'white')
        draw = ImageDraw.Draw(image)
        draw.line([(start, 90), (end, 90)], fill=(100, 100, 100), width=5)
        if existing:
            draw.line([tuple(existing['from']), tuple(existing['to'])],
                      fill='black', width=existing['thicknessPixels'])
        rgb = np.array(image)
        gray = np.array(image.convert('L'))
        rooms = [{'id': 'bedroom', 'bounds': [5, 5, 475, 90]},
                 {'id': 'hall', 'bounds': [5, 90, 475, 175]}]
        labels = [{'id': 'bedroom', 'kind': 'bedroom'},
                  {'id': 'hall', 'kind': 'entry'}]
        parameters = {'recover_thin_room_partitions': True,
                      'structural_wall_gray_max': 125,
                      'minimum_wall_length_px': 35,
                      'partition_recovery_minimum_length_m': 1.3,
                      'omit_short_thin_strips': True,
                      'short_strip_max_thickness_px': 5,
                      'short_strip_min_m': .45, 'short_strip_max_m': 1.35}
        return recover_partition_bands(
            rgb, gray, np.ones(gray.shape, bool), rooms, labels,
            [existing] if existing else [], np.array([.01, .01]), parameters)

    def test_black_jamb_cannot_make_a_short_gray_frame_a_long_wall(self):
        existing = {'from': [170, 90], 'to': [290, 90],
                    'axis': 'h', 'thicknessPixels': 9}
        self.assertEqual(self.recover(100, 290, existing), [])

    def test_standalone_long_observed_partition_is_retained(self):
        result = self.recover(100, 290)
        self.assertTrue(result)
        self.assertGreater(result[0]['new_source_length_m'], 1.3)

    def test_long_new_fragment_does_not_duplicate_the_existing_wall(self):
        existing = {'from': [200, 90], 'to': [400, 90],
                    'axis': 'h', 'thicknessPixels': 9}
        result = self.recover(20, 400, existing)
        self.assertTrue(result)
        self.assertGreater(result[0]['new_source_length_m'], 1.3)
        self.assertLessEqual(result[0]['to'][0], 200)
