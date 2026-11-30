import copy
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from plan_region import select_region


class HeadingClassificationTests(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads((ROOT / 'configs/automation/default-rules.json').read_text())['plan']['region_selection']
        page = Image.new('RGB', (1000, 1500), 'white')
        draw = ImageDraw.Draw(page)
        for y in (100, 800):
            draw.rectangle((200, y, 800, y + 450), fill='#ddddca', outline='black', width=12)
            draw.line((500, y, 500, y + 450), fill='black', width=10)
            draw.line((200, y + 225, 800, y + 225), fill='black', width=10)
        self.rgb = np.asarray(page)
        boxes = sorted((c['box'] for c in select_region(self.rgb, self.settings)['candidates'] if c['eligible']), key=lambda b: b[1])
        self.assertEqual(len(boxes), 2)
        self.top, self.bottom = boxes
        self.settings['source_printed_headings'] = {
            'headings': [{'variant': 'expanded', 'confidence': .99,
                          'center': [500, (self.top[3] + self.bottom[1]) / 2]}],
            'settings': {'left_margin_fraction': .4, 'right_margin_fraction': .05,
                         'outside_vertical_fraction': .35, 'inside_vertical_fraction': .12,
                         'minimum_unique_margin': .08}}
        self.settings['source_variant_observations'] = {
            'minimum_confidence': .85, 'minimum_expanded_long_side_pixels': 512,
            'observations': [{'box': self.top, 'variant': 'basic', 'confidence': .99},
                             {'box': self.bottom, 'variant': 'expanded', 'confidence': .99}]}

    def assert_held(self, settings):
        with self.assertRaisesRegex(ValueError, '^Expanded printed title cannot be uniquely associated with a figure$'):
            select_region(self.rgb, settings)

    def test_classified_expanded_neighbor_resolves_vertical_ambiguity(self):
        result = select_region(self.rgb, self.settings)
        self.assertEqual(result['selected']['box'], self.bottom)
        match = result['printed_heading_associations'][0]['association']
        self.assertEqual(match['reason'], 'Ambiguous neighbors resolved by figure classification')
        self.assertTrue(match['accepted'])
        self.assertEqual(len(match['matches']), 2)

    def test_two_expanded_neighbors_still_hold(self):
        self.settings['source_variant_observations']['observations'][0]['variant'] = 'expanded'
        self.assert_held(self.settings)

    def test_unknown_or_low_confidence_neighbor_still_holds(self):
        for change in ({'variant': 'unknown'}, {'confidence': .84}):
            with self.subTest(change=change):
                settings = copy.deepcopy(self.settings)
                settings['source_variant_observations']['observations'][0].update(change)
                self.assert_held(settings)

    def test_missing_classification_still_holds(self):
        for missing_all in (True, False):
            with self.subTest(missing_all=missing_all):
                settings = copy.deepcopy(self.settings)
                if missing_all:
                    del settings['source_variant_observations']
                else:
                    settings['source_variant_observations']['observations'].pop(0)
                self.assert_held(settings)

    def test_heading_outside_bands_still_holds(self):
        self.settings['source_printed_headings']['headings'][0]['center'] = [950, 1450]
        self.assert_held(self.settings)

    def test_basic_heading_ambiguity_is_not_resolved(self):
        self.settings['source_printed_headings']['headings'][0]['variant'] = 'basic'
        result = select_region(self.rgb, self.settings)
        match = result['printed_heading_associations'][0]['association']
        self.assertFalse(match['accepted'])
        self.assertEqual(match['reason'], 'Ambiguous neighboring figures')
