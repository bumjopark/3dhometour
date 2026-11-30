import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from plan_video_state import decide,grounded_classification,SETTINGS
class PlanVideoStateTest(unittest.TestCase):
 def test_confident_conflicting_architecture_is_flagged(self):
  rows=[{'id':key,'classification':{'balcony_state':state,'confidence':.95}} for key,state in [('selected-plan','separated'),('frame1','integrated'),('frame2','integrated')]]
  r=decide(rows,json.loads(SETTINGS.read_text()));self.assertTrue(r['mismatch']);self.assertEqual(r['message'],'영상과 도면의 발코니 상태가 다릅니다');self.assertFalse(r['geometry_changed'])
 def test_single_or_contradictory_frames_are_not_architectural_evidence(self):
  settings=json.loads(SETTINGS.read_text());rows=[{'id':'selected-plan','classification':{'balcony_state':'separated','confidence':.95}},{'id':'frame1','classification':{'balcony_state':'integrated','confidence':.95}}]
  self.assertEqual(decide(rows,settings)['status'],'unresolved')
  rows.append({'id':'frame2','classification':{'balcony_state':'separated','confidence':.95}})
  self.assertEqual(decide(rows,settings)['status'],'unresolved')
 def test_low_confidence_and_failed_reads_stay_unknown(self):
  self.assertFalse(decide([{'id':'selected-plan','classification':{'status':'needs_review'}}],json.loads(SETTINGS.read_text()))['mismatch'])
 def test_outer_glazing_is_not_accepted_as_internal_partition(self):
  a={'balcony_state':'separated','confidence':.95,'separate_balcony_floor_visible_behind_glazing':False,'living_floor_reaches_exterior_glazing':True,'exterior_railing_directly_beyond_glazing':True}
  self.assertEqual(grounded_classification(a,'video')['balcony_state'],'integrated')
  self.assertEqual(grounded_classification({'balcony_state':'separated','confidence':.95},'video')['balcony_state'],'unknown')
