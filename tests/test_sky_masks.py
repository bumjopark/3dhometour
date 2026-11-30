import unittest,sys
from pathlib import Path
import json,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from sky_masks import refine_sky
class SkyMasks(unittest.TestCase):
 def setUp(self):self.cfg=json.loads(Path('configs/visual/clear-sky-settings.json').read_text());self.labels=np.ones((64,96),np.uint8);self.labels[:32]=0;self.alpha=np.full((64,96),255,np.uint8)
 def test_preserve_observed_blue_and_distant_mountains(self):
  rgb=np.full((64,96,3),[130,200,240],np.uint8);mask,r=refine_sky(rgb,self.alpha,self.labels,{0:'sky',1:'mountain'},self.cfg)
  self.assertEqual(r['classification'],'observed-blue');self.assertFalse(mask.any())
 def test_overcast_does_not_replace_non_sky_core(self):
  rgb=np.full((64,96,3),210,np.uint8);rgb[32:]=[40,60,50];mask,r=refine_sky(rgb,self.alpha,self.labels,{0:'sky',1:'tree'},self.cfg)
  self.assertEqual(r['classification'],'observed-overcast');self.assertTrue(mask[:25].all());self.assertFalse(mask[32:].any())
 def test_cropped_sky_has_no_photo_replacement(self):
  rgb=np.full((64,96,3),200,np.uint8);self.alpha[:32]=0
  mask,r=refine_sky(rgb,self.alpha,self.labels,{0:'sky',1:'building'},self.cfg)
  self.assertEqual(r['classification'],'cropped-or-illustrative');self.assertFalse(mask.any())
