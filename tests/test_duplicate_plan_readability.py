import unittest,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import numpy as np
from PIL import Image,ImageDraw
from plan_region import select_region
ROOT=Path(__file__).resolve().parents[1]
class DuplicatePlanReadabilityTests(unittest.TestCase):
 def source(self):
  im=Image.new('RGB',(1250,1000),'white');d=ImageDraw.Draw(im)
  for b,thick in [((60,60,260,210),8),((500,400,1100,850),24)]:d.rectangle(b,fill=(235,235,235),outline='black',width=thick)
  words=[{'text':text,'confidence':1,'polygon':[[x,y],[x+16,y],[x+16,y+10],[x,y+10]]}for text,x,y in [('거실',90,100),('침실1',150,150),('욕실1',210,180)]]
  settings=json.loads((ROOT/'configs/automation/default-rules.json').read_text())['plan']['region_selection'];return np.asarray(im),words,settings
 def test_unlabeled_duplicate_does_not_discard_the_readable_room_source(self):
  rgb,words,s=self.source();result=select_region(rgb,s,words)
  self.assertLess(result['selected']['box'][0],300)
  self.assertTrue(any(c.get('duplicate_readability_hold')for c in result['candidates']))
 def test_normal_same_variant_classification_preserves_the_readable_copy(self):
  rgb,words,s=self.source();base=select_region(rgb,s,words)
  evidence={'observations':[{'box':c['box'],'variant':'expanded','confidence':1}for c in base['candidates']if c['eligible']],'minimum_confidence':.85,'minimum_expanded_long_side_pixels':512}
  result=select_region(rgb,{**s,'source_variant_observations':evidence},words)
  self.assertLess(result['selected']['box'][0],300)
