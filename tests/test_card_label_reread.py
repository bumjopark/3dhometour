import copy,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import card_label_reread as stage
from vlm_review import Configuration

class CardLabelRereadTest(unittest.TestCase):
 def setUp(self):
  self.home={'rooms':[{'id':'bath1','name':'부부욕실1','autoKind':'bath','bounds':[0,0,2,2],'spawn':[1,1]}, {'id':'bath2','name':'부부욕실2','autoKind':'bath','bounds':[3,0,5,2],'spawn':[4,1]}], 'walls':[{'from':[0,0],'to':[5,0]}],'openings':[]}
  self.card={'room_names':['부부욕실','공용욕실']}
 def test_exact_first_matching_and_numbered_sibling_expansion(self):
  missing,rooms=stage.candidates(self.card['room_names'],self.home)
  self.assertEqual(missing,['공용욕실']);self.assertEqual([r['id'] for r in rooms],['bath1','bath2'])
  h={'rooms':[{'name':'침실2'},{'name':'침실1'}]}
  self.assertEqual(stage.candidates(['침실1','침실2'],h),([],[]))
 def test_absent_card_and_matched_card_never_load_config(self):
  with patch.object(stage.qr,'load_config') as load:
   for card,config in [(None,'unused'),(self.card,None),({'room_names':['부부욕실','부부욕실']},'unused')]:
    h,a,r=stage.reconcile('unused',self.home,{},card,config,'unused')
    self.assertIs(h,self.home);self.assertFalse(r['model_called'])
   load.assert_not_called()
 def test_crop_union_includes_all_fragments_then_padding(self):
  label={'sourceLabelBoxes':[[10,20,30,30],[12,31,29,43]]}
  self.assertEqual(stage.crop_box(label,(100,100),12),[0,8,42,55])
  self.assertIsNone(stage.crop_box({},(100,100),12))
 def test_unique_choice_changes_only_that_label_and_geometry_stays_exact(self):
  with tempfile.TemporaryDirectory(dir=stage.ROOT/'data') as tmp:
   tmp=Path(tmp);plan=tmp/'plan.png';Image.new('RGB',(150,120),'white').save(plan)
   audit={'source_plan_sha256':stage.sha(plan),'labels':[{'id':'bath1','name':'부부욕실1','kind':'bath','sourceLabelBoxes':[[20,20,40,30]]},{'id':'bath2','name':'부부욕실2','kind':'bath','sourceLabelBoxes':[[80,20,100,30],[80,32,100,44]]}], 'rooms':copy.deepcopy(self.home['rooms']), 'wall_proposals':[[1,2,3,4]]}
   def review(config,prompt,evidence,images,*args,**kwargs):
    self.assertEqual(config.model,'gpt-6.1-terra');self.assertEqual(config.reasoning_effort,'none')
    self.assertIn('후보: ["부부욕실", "공용욕실"]',prompt)
    answer='공용욕실' if 'bath2' in evidence[0]['path'] else '부부욕실'
    return {'status':'complete','response':json.dumps({'name':answer})}
   with patch.object(stage.qr,'load_config',return_value=Configuration('openai','unmodified-config-model','unused',{},())),patch.object(stage.qr,'review',side_effect=review):
    home,revised,report=stage.reconcile(plan,self.home,audit,self.card,'unused',tmp/'run')
   expected=copy.deepcopy(self.home);expected['rooms'][1]['name']='공용욕실'
   self.assertEqual(home,expected);self.assertEqual(self.home['rooms'][1]['name'],'부부욕실2')
   self.assertEqual(revised['labels'][1]['name'],'공용욕실');self.assertEqual(revised['wall_proposals'],audit['wall_proposals'])
   self.assertEqual([r['room'] for r in report['changed']],['bath2'])
   self.assertEqual(Image.open(tmp/'run/bath2.png').size,(132,144))
 def test_duplicate_answers_and_missing_boxes_hold(self):
  with tempfile.TemporaryDirectory(dir=stage.ROOT/'data') as tmp:
   tmp=Path(tmp);plan=tmp/'plan.png';Image.new('RGB',(100,100)).save(plan)
   audit={'source_plan_sha256':stage.sha(plan),'labels':[{'id':r['id'],'name':r['name'],'kind':'bath','sourceLabelBoxes':[[10,10,20,20]]} for r in self.home['rooms']]}
   with patch.object(stage.qr,'load_config',return_value=Configuration('openai','test','unused',{},())),patch.object(stage.qr,'review',return_value={'status':'complete','response':'{"name":"공용욕실"}'}) as call:
    h,a,r=stage.reconcile(plan,self.home,audit,self.card,'unused',tmp/'duplicates')
   self.assertEqual(h,self.home);self.assertEqual(r['changed'],[]);self.assertEqual(call.call_count,2)
   for label in audit['labels']:label.pop('sourceLabelBoxes')
   with patch.object(stage.qr,'load_config') as load:
    h,a,r=stage.reconcile(plan,self.home,audit,self.card,'unused',tmp/'no-boxes')
   load.assert_not_called();self.assertEqual(len(r['skipped']),2)
 def test_invalid_none_and_unlisted_answers_are_not_corrections(self):
  for response in ['{"name":"none"}','{"name":"침실1"}','{"name":"공용욕실","x":3}','[]','not-json']:
   self.assertIsNone(stage.parse({'status':'complete','response':response},['공용욕실']))
