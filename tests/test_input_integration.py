"""Input integration regressions: source selection and missing area values."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from plan_input import classify
from retry_plan_ocr import ensure_area_text
from area_source_rows import row_crops

def word(text,x,y,w=70,h=20):
 return {'text':text,'confidence':.99,'polygon':[[x,y],[x+w,y],[x+w,y+h],[x,y+h]]}

class SelectedFigureAdmissionTests(unittest.TestCase):
 def setUp(self):self.rules=json.loads((ROOT/'configs/automation/area-scale-rules.json').read_text())['region_selection']
 def page(self,with_plan=True):
  im=Image.new('RGB',(900,1000),'white');d=ImageDraw.Draw(im)
  corners=[(50,260),(450,40),(850,260),(450,520)]
  d.polygon(corners,fill='#ddd8c7');d.line(corners+[corners[0]],fill='black',width=16)
  if with_plan:
   d.rectangle((560,700,850,920),fill='#ddd8c7',outline='black',width=10)
   d.line((700,700,700,920),fill='black',width=8);d.line((560,810,850,810),fill='black',width=8)
  return np.asarray(im)
 def test_large_perspective_does_not_disqualify_selected_small_2d_plan(self):
  v=classify(self.page(),[word('확장형',520,650),word('거실',730,850)],self.rules)
  self.assertTrue(v['accepted']);self.assertGreater(v['region']['selected']['box'][1],600)
  self.assertLess(v['metrics']['largest_illustration_axis_ratio'],self.rules['minimum_orthogonality'])
  self.assertGreaterEqual(v['metrics']['axis_aligned_wall_ratio'],self.rules['minimum_orthogonality'])
 def test_isometric_only_and_multiple_unit_types_remain_rejected(self):
  self.assertFalse(classify(self.page(False),[],self.rules)['accepted'])
  self.assertFalse(classify(self.page(),[word('84A',10,10),word('103B',500,650)],self.rules)['accepted'])
 def test_ineligible_chosen_shape_cannot_borrow_another_shapes_support(self):
  chosen={'box':[0,0,20,20],'eligible':False,'orthogonality':.1}
  other={'box':[50,50,250,250],'eligible':True,'orthogonality':.95}
  with patch('plan_input.select_region',return_value={'selected':chosen,'candidates':[chosen,other]}):
   self.assertFalse(classify(np.zeros((300,300,3),dtype=np.uint8),[],self.rules)['accepted'])

class MissingExclusiveAreaTests(unittest.TestCase):
 def settings(self):
  return {'tolerance_m2':.01,'retry_scale':4,'retry_missing_exclusive_label_value':True,
          'source_row_review':{'enabled':True,'minimum_confidence':.95,'horizontal_padding_heights':.4,'vertical_padding_heights':.25,'interpolation_scale':4}}
 def missing(self):
  return {'words':[word('전용면적',10,20),word('공급면적108.6211㎡',150,20,w=160)]}
 def corrected(self):
  x=self.missing();x['words'][0]=word('전용면적84.9400㎡',10,20,w=130);return x
 def save(self,folder,data):
  folder=Path(folder);folder.mkdir(parents=True,exist_ok=False);p=folder/'ocr.json';p.write_text(json.dumps(data));return p
 def test_present_unreadable_exclusive_label_gets_bounded_retry(self):
  with tempfile.TemporaryDirectory()as d:
   out=Path(d)/'retry'
   with patch('retry_plan_ocr.retry',side_effect=lambda *a,**kw:self.save(a[2],self.corrected()))as retry:
    result,audit=ensure_area_text(Path('unused.png'),self.missing(),out,self.settings())
   retry.assert_called_once();self.assertTrue(audit['retry']);self.assertEqual(audit['final']['values_m2']['exclusive'],84.94)
 def test_valid_exclusive_only_and_absent_exclusive_label_do_not_reread(self):
  for ocr in [self.corrected(),{'words':[word('공급면적108.6211㎡',150,20,w=160)]}]:
   with patch('retry_plan_ocr.retry')as retry:
    _,audit=ensure_area_text(Path('unused.png'),ocr,Path('unused-output'),self.settings())
   retry.assert_not_called();self.assertFalse(audit['retry'])
 def test_missing_after_numeric_retry_uses_original_source_row_reader(self):
  with tempfile.TemporaryDirectory()as d:
   out=Path(d)/'retry'
   with patch('retry_plan_ocr.retry',side_effect=lambda *a,**kw:self.save(a[2],self.missing())),patch('area_source_rows.review',side_effect=lambda *a,**kw:self.save(a[2],self.corrected()))as row:
    _,audit=ensure_area_text(Path('unused.png'),self.missing(),out,self.settings(),model_config='not-read-by-stub')
   row.assert_called_once();self.assertEqual(audit['final']['values_m2']['exclusive'],84.94)
   self.assertEqual(audit['effective_ocr_path'],str(out/'source-rows/ocr.json'))
 def test_contract_column_bounds_supported_area_rows(self):
  words=[word('전용면적',10,20),word('공급면적',160,20),word('계약면적',300,20)]
  rows=row_crops(words,(450,80),self.settings()['source_row_review'])
  self.assertEqual([r['kind']for r in rows],['exclusive','supply'])
  self.assertEqual([r['box'][2]for r in rows],[160,300])

if __name__=='__main__':unittest.main()
