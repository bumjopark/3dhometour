import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import unittest
import json
import numpy as np
from source_background import page_background
class SourceBackgroundTests(unittest.TestCase):
 def settings(self):return {'remove_page_background':True,'page_background_tolerance':2,'page_background_minimum':180}
 def test_same_gray_room_stays_inside_a_closed_printed_wall(self):
  im=np.full((160,180,3),235,dtype=np.uint8)
  im[30:130,40:140]=20;im[35:125,45:135]=235
  bg=page_background(im,self.settings())
  self.assertTrue(bg[5,5]);self.assertFalse(bg[80,80]);self.assertFalse(bg[30,40])
  self.assertEqual(int(bg[35:125,45:135].sum()),0)
 def test_multiple_edge_panels_keep_colored_fields_and_white_page(self):
  im=np.full((180,160,3),255,dtype=np.uint8);im[20:75]=232;im[105:160]=239
  im[40:60,50:95]=[210,230,240]
  bg=page_background(im,self.settings())
  self.assertTrue(bg[30,80]);self.assertTrue(bg[130,80]);self.assertFalse(bg[90,80]);self.assertFalse(bg[50,75])
 def test_disabled_or_detached_gray_region_is_not_removed(self):
  im=np.full((160,180,3),255,dtype=np.uint8);im[30:130,40:140]=235
  self.assertFalse(page_background(im,self.settings()).any())
  im[:]=235;cfg=self.settings();cfg['remove_page_background']=False
  self.assertFalse(page_background(im,cfg).any())
class TintedPaperTests(unittest.TestCase):
    def setUp(self):
        rules_path = Path(__file__).resolve().parents[1] / 'configs/automation/default-rules.json'
        plan = json.loads(rules_path.read_text())['plan']
        self.settings = plan['region_selection']
        self.assertEqual(plan['page_background_pale'], self.settings['page_background_pale'])

    def test_large_plan_becomes_a_separate_candidate_on_tinted_paper(self):
        from plan_region import select_region
        image = np.full((410, 510, 3), (229, 239, 244), dtype=np.uint8)
        image[350:] = 255
        image[60:230, 100:390] = 34
        image[70:220, 110:380] = 231
        image[70:220, 230:240] = 34
        image[140:150, 240:380] = 34
        target = [100, 60, 390, 230]
        legacy = {**self.settings, 'page_background_pale': None}
        before = select_region(image, legacy, allow_rejection=True)
        after = select_region(image, self.settings, allow_rejection=True)
        self.assertNotIn(target, [c['box'] for c in before['candidates'] if c['eligible']])
        self.assertEqual(after['selected']['box'], target)
        activation = Path(__file__).resolve().parents[1] / 'configs/automation/area-scale-rules.json'
        area = json.loads(activation.read_text())
        self.assertEqual(select_region(image, area['region_selection'])['selected']['box'], target)
        self.assertTrue(np.array_equal(page_background(image, area['footprint']),
                                       page_background(image, self.settings)))

    def test_edge_connected_tint_tolerates_noise_and_preserves_closed_room(self):
        image = np.full((160, 210, 3), (233, 240, 246), dtype=np.uint8)
        image[:, 60:90] = (235, 241, 247)
        image[30:125, 100:180] = 30
        image[36:119, 106:174] = (233, 240, 246)
        mask = page_background(image, self.settings)
        self.assertTrue(mask[20:130, 60:90].all())
        self.assertFalse(mask[30:125, 100:180].any())


if __name__=='__main__':unittest.main()
