import sys,unittest
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from photo_adoption import components,projected_alpha,select_eligible_photos

class PhotoAdoptionTests(unittest.TestCase):
    def test_only_eligible_windows_survive_without_public_promotion(self):
        candidate={'photos':{'one':{'url':'a'},'two':{'url':'b'}},'facades':{'a':{'windows':['one']},'b':{'windows':['two']}}}
        selected=select_eligible_photos(candidate,{'rows':[{'face':'a','accepted':True},{'face':'b','accepted':False}]},'hash')
        self.assertEqual(list(selected['photos']),['one'])
        self.assertFalse(selected['automatic_promotion'])
        self.assertEqual(len(candidate['photos']),2)

    def test_detached_mask_pieces_are_not_mistaken_for_a_complete_photo(self):
        mask=np.zeros((100,100),dtype=np.uint8);mask[10:30,10:30]=1;mask[60:80,60:80]=1
        result=components(mask)
        self.assertEqual(result['detached_pieces'],1)
        self.assertEqual(result['largest_fraction'],.5)
        self.assertEqual(result['coverage'],.08)

    def test_fixed_world_projection_loses_coverage_as_camera_approaches_aperture(self):
        image=Image.new('RGBA',(128,128),(255,255,255,255))
        window={'position':[0,1.4,0],'size':[4,2,.1],'rotationY':0}
        spec={'tanHorizontal':.6,'tanVertical':.6,'horizonUV':.5,'feather':.1,'radius':36}
        home={'floor':{'y':0},'eyeHeight':1.6}
        far=projected_alpha(image,window,spec,home,[0,4]);near=projected_alpha(image,window,spec,home,[0,1])
        self.assertGreater((far>.5).mean(),.9)
        self.assertLess((near>.5).mean(),.4)

if __name__=='__main__':unittest.main()
