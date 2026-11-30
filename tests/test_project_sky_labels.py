import tempfile,unittest,sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_sky_labels import projected_labels
class RegisteredSky(unittest.TestCase):
 def test_source_semantics_follow_projection_and_observation_mask(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);Image.fromarray(np.zeros((20,20,3),np.uint8)).save(p/'frame.png');valid=np.full((20,20),255,np.uint8);valid[:,:6]=0;Image.fromarray(valid).save(p/'mask.png')
   lab=np.ones((20,20),np.uint8);lab[:10]=2
   a={'registration':{'phi_bounds':[-.6,.6],'vertical_bounds':[-.5,.5],'focal_pixels_assumed':10},'registered_sources':[{'frame_sha256':'test','frame':'frame.png','mask':'mask.png','rotation':np.eye(3).tolist()}]}
   result=projected_labels(p,a,(11,9),lambda rgb:lab,{}, {1:'building',2:'sky'})
   self.assertTrue((result[:4,3:]==2).all());self.assertTrue((result[5:]==1).all());self.assertTrue((result[:,0]==1).all())
