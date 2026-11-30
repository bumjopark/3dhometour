import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import unittest
from plan_captions import associate_heading, heading_bands, valid_heading_read, merge_heading_reads

S = {'left_margin_fraction': .4, 'right_margin_fraction': .05,
     'outside_vertical_fraction': .35, 'inside_vertical_fraction': .12,
     'minimum_unique_margin': .08}


class CaptionTests(unittest.TestCase):
    def test_title_above_left_is_associated_without_clipping_the_native_band(self):
        candidates = [{'box': [70, 120, 370, 620]}, {'box': [500, 100, 900, 700]}]
        result = associate_heading([450, 70], candidates, S)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['box'], candidates[1]['box'])
        self.assertLess(heading_bands(candidates[1]['box'], [1000, 900], S)[0][0], 450)

    def test_ambiguous_two_figure_heading_is_held(self):
        result = associate_heading([350, 90], [{'box': [100, 100, 350, 600]},
                                               {'box': [350, 100, 600, 600]}], S)
        self.assertFalse(result['accepted'])

    def test_interior_label_is_not_reinterpreted_as_a_title(self):
        result = associate_heading([220, 350], [{'box': [100, 100, 400, 600]}], S)
        self.assertFalse(result['accepted'])

    def test_below_title_and_untrusted_numeric_values(self):
        self.assertTrue(associate_heading([200, 620], [{'box': [100, 100, 400, 600]}], S)['accepted'])
        self.assertTrue(valid_heading_read({'text': '확장형', 'confidence': .97, 'center': [.2, .4]}, .9))
        for confidence in [True, 'high', float('nan'), 1.1]:
            self.assertFalse(valid_heading_read({'text': '확장형', 'confidence': confidence, 'center': [.2, .4]}, .9))

    def test_overlapping_source_reads_merge_but_disagreement_is_held(self):
        a={'text':'확장형','variant':'expanded','confidence':.98,'center':[200,100]}
        b={**a,'confidence':.95,'center':[203,101]}
        headings,conflicts=merge_heading_reads([a,b],8)
        self.assertEqual(len(headings),1)
        self.assertEqual(len(headings[0]['source_reads']),2)
        self.assertFalse(conflicts)
        headings,conflicts=merge_heading_reads([a,{**b,'text':'기본형','variant':'basic'}],8)
        self.assertFalse(headings)
        self.assertEqual(len(conflicts),1)


if __name__ == '__main__':
    unittest.main()
