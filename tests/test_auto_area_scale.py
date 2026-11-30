import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from auto_area_scale import exclusive_area, reject_paid_option, fit_room_bounds
import numpy as np

def word(text,x=10,y=10,width=120):
    return {'text':text,'confidence':.99,'polygon':[[x,y],[x+width,y],[x+width,y+20],[x,y+20]]}

class AreaInputTests(unittest.TestCase):
    def test_stepped_corner_is_not_filled_by_room_bounding_box(self):
        mask=np.ones((20,20),bool);mask[:8,12:]=False
        room={'id':'r','bounds':[1,1,18,18],'spawn':[6,12],'boundaryEvidence':[]}
        fit_room_bounds([room],mask,[[0,0],[12,0],[12,8],[20,8],[20,20],[0,20]])
        x,y,xx,yy=room['bounds'];self.assertTrue(mask[y:yy,x:xx].all())
        self.assertLessEqual(x,6);self.assertLessEqual(y,12);self.assertGreaterEqual(xx,6);self.assertGreaterEqual(yy,12)

    def test_adjacent_exclusive_area_is_not_supply_area(self):
        words=[word('전 용 면 적'),word('84.9368m²',160),word('공급면적',10,50),word('110.6883m²',160,50)]
        r=exclusive_area(words)
        self.assertEqual(r['area_m2'],84.9368)
        self.assertEqual(r['operator_area_values'],0)

    def test_type_heading_or_supply_only_is_not_an_area_measurement(self):
        for words in [[word('84A')],[word('공급면적 84.9986m²')],[word('전용면적 84.1m²')]]:
            with self.assertRaisesRegex(ValueError,'면적 필요'):exclusive_area(words)

    def test_conflicting_areas_require_review(self):
        with self.assertRaisesRegex(ValueError,'면적 글자 확인 필요'):
            exclusive_area([word('전용면적 84.9368m²'),word('전용면적 84.9986m²',10,50)])

    def test_source_document_matches_type_and_repeated_area(self):
        text='주택형 (전용면적 기준) 주거 전용면적\n06 084.9732 84 84.9732 28.0510\n'
        with patch('auto_area_scale.subprocess.check_output',return_value=text),patch('auto_area_scale.digest',return_value='source-hash'):
            r=exclusive_area([word('84')],[{'path':'data/original.pdf','url':'https://example.com/source'}])
        self.assertEqual(r['area_m2'],84.9732)
        self.assertEqual(r['observations'][0]['page'],1)

    def test_price_under_selected_option_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'기본형 도면 필요'):
            reject_paid_option({'box':[10,10,300,300]},[word('공급가 : # 7,420,000',30,310)])
        reject_paid_option({'box':[10,10,300,300]},[word('공급가 : # 7,420,000',30,700)])
