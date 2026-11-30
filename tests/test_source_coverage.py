import sys,unittest,json,tempfile
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from auto_plan import room_kind
from plan_evidence import missing_inventory,unexpected_labels
from clip_scene_review import decide
from refine_plan_text import exclusive_label_candidate
from orthogonal_footprint import simplify,valid
from plan_region import validate_expanded_resolution

class SourceCoverageTests(unittest.TestCase):
 def test_split_unknown_glyphs_are_joined_before_room_count_filter(self):
  ocr={'words':[{'text':text,'confidence':1,'polygon':[[10,y],[50,y],[50,y+20],[10,y+20]]} for text,y in [('대피',10),('공간',30),('현관',70),('팬트리',90)]]}
  inventory=[{'text':'대피공간'},{'text':'현관'},{'text':'팬트리'}]
  self.assertEqual(missing_inventory(inventory,ocr,[0,0,100,120]),[])
  self.assertEqual(unexpected_labels(inventory,ocr,[0,0,100,120]),[])
  self.assertEqual(missing_inventory(inventory,{'words':[]},[0,0,100,120]),[v['text'] for v in inventory])
 def test_low_confidence_vlm_room_name_cannot_turn_a_symbol_into_a_bathroom(self):
  import auto_evidence as evidence
  from auto_plan import dump,sha
  from PIL import Image
  import numpy as np
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);out=root/'out';out.mkdir();image=np.full((500,500,3),255,np.uint8);image[80:400,80:400]=[215,205,180];Image.fromarray(image).save(root/'plan.png')
   words=[{'text':text,'confidence':.8,'polygon':[[x,150],[x+30,150],[x+30,170],[x,170]]} for x,text in [(150,'9'),(250,'욕실2')]]
   dump(root/'ocr.json',{'plan_sha256':sha(root/'plan.png'),'words':words});dump(root/'evidence.json',{'minimum_bounded_label_confidence':.85});dump(root/'rules.json',{'plan':{},'input_evidence':{'enabled':True,'rules_path':'evidence.json'}})
   rows=[{'id':'0','classification':{'text':'욕실','confidence':.6}},{'id':'1','classification':{'text':'욕실2','confidence':.95}}]
   with patch.object(evidence,'ROOT',root),patch.object(evidence,'review_batches',return_value=rows):evidence.labels(SimpleNamespace(rules=root/'rules.json',ocr=root/'ocr.json',model_config='unused'),{'plan':'plan.png'},out)
   self.assertEqual([w['text'] for w in json.loads((out/'ocr.json').read_text())['words']],['9','욕실2'])
 def test_small_expanded_alternative_never_falls_back_to_basic(self):
  evidence={'minimum_confidence':.85,'minimum_expanded_long_side_pixels':512,'observations':[{'variant':'basic','confidence':.95}]}
  with self.assertRaises(ValueError):validate_expanded_resolution([0,0,400,500],evidence)
  validate_expanded_resolution([0,0,400,519],evidence)
  validate_expanded_resolution([0,0,400,486],{**evidence,'observations':[]})
 def test_missing_second_bathroom_is_not_hidden_by_same_kind(self):
  ocr={'words':[{'text':'욕실2','confidence':1,'polygon':[[2,2],[8,2],[8,8],[2,8]]}]}
  self.assertEqual(missing_inventory([{'text':'욕실1'},{'text':'욕실2'}],ocr,[0,0,100,100]),['욕실1'])
 def test_surplus_unnumbered_bathroom_label_does_not_pass_inventory(self):
  ocr={'words':[{'text':'욕실','confidence':.6,'polygon':[[2,2],[8,2],[8,8],[2,8]]}]}
  self.assertEqual(unexpected_labels([{'text':'욕실1'},{'text':'욕실2'}],ocr,[0,0,100,100]),['욕실'])
 def test_utility_label_keeps_its_room_kind(self):
  self.assertEqual(room_kind('다목적실'),'utility')
 def test_a_bedroom_observation_removes_a_living_clip(self):
  self.assertEqual(decide('living',[{'room_type':'living','confidence':.95},{'room_type':'bedroom','confidence':.96}],.85),(False,'scene-kind-mismatch'))
  self.assertFalse(decide('living',[{'room_type':'unknown','confidence':1}],.85)[0])
 def test_fuzzy_area_label_only_triggers_reread(self):
  self.assertTrue(exclusive_label_candidate('선용연적'));self.assertFalse(exclusive_label_candidate('공급면적'));self.assertFalse(exclusive_label_candidate('8493040'))
 def test_major_l_shape_cannot_be_erased_to_meet_vertex_limit(self):
  with self.assertRaises(ValueError):simplify([[0,0],[10,0],[10,5],[5,5],[5,10],[0,10]],4,.005)
 def test_minor_notch_has_bounded_area_and_axis_errors(self):
  p=[[0,0],[100,0],[100,100],[51,100],[51,99.9],[50,99.9],[50,100],[0,100]]
  q,r=simplify(p,4,.005);self.assertTrue(valid(q));self.assertLessEqual(len(q),4);self.assertLessEqual(r['area_relative_error'],.005);self.assertEqual(r['axis_relative_errors'],[0,0])
 def test_self_crossing_is_rejected(self):
  self.assertFalse(valid([[0,0],[4,0],[4,4],[2,4],[2,-1],[0,-1]]))
 def test_simplification_also_removes_subcentimetre_edges(self):
  p=[[0,0],[100,0],[100,100],[51,100],[51,99.9],[50,99.9],[50,100],[0,100]]
  q,r=simplify(p,6,.005,minimum_edges=[1,1]);self.assertTrue(valid(q))
  self.assertTrue(all(max(abs(a[k]-b[k]) for k in [0,1])>=1 for a,b in zip(q,q[1:]+q[:1])))
  self.assertLessEqual(r['area_relative_error'],.005)
 def test_concurrent_ocr_jobs_do_not_reuse_one_second_inbox(self):
  from generate_home import ocr_job_id
  from unittest.mock import patch
  with patch('generate_home.datetime.datetime') as clock:
   clock.now.return_value.strftime.return_value='20261102-081353'
   jobs=[ocr_job_id() for _ in range(50)]
  self.assertEqual(len(set(jobs)),50)
  self.assertTrue(all(j.startswith('auto-ocr-20261102-081353-') for j in jobs))
