import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from layered_exterior import shifted_union,ordinal_groups,window_coverage

class LayeredExteriorTests(unittest.TestCase):
    def test_building_stays_in_one_layer_despite_vertical_depth_gradient(self):
        labels=np.zeros((60,100),np.uint8);labels[:,10:35]=1;labels[:,65:95]=1
        depth=np.zeros((60,100),np.float32);depth[:,10:35]=.08;depth[:,65:95]=np.linspace(.08,.8,60)[:,None]
        groups,records=ordinal_groups(depth,labels,np.ones_like(labels,bool),{0:'sky',1:'building'},.18)
        self.assertEqual(set(groups[:,10:35].ravel()),{0});self.assertEqual(set(groups[:,65:95].ravel()),{1})
        self.assertEqual(len(records),2)

    def test_window_metric_same_geometry_and_layers_cannot_lose_observed_area(self):
        near=np.zeros((90,180),np.float32);near[:,70:100]=1;far=1-near
        pose={'id':'centre','cameraPosition':[.8,0,-1],'window':{'position':[0,0,2],'size':[3,2]}}
        spec={'rotationY':np.pi,'anchor3':[0,0,0],'phiBounds':[-1,1],'verticalBounds':[-1,1],'baselineRadius':55}
        result=window_coverage([far,near],[55,55],[pose],spec)
        self.assertEqual(result[0]['newly_revealed_window_plane_fraction'],0)
    def test_same_depth_partition_has_no_internal_disocclusion(self):
        near=np.zeros((80,180),np.float32);near[:,80:100]=1
        far=1-near
        rows=shifted_union([far,near],[70,70],[-1,0,1],[-1,1],[-.5,.5])
        self.assertEqual(max(r['new_hole_pixels'] for r in rows),0)

    def test_different_depth_exposes_missing_background_without_filling_it(self):
        near=np.zeros((80,400),np.float32);near[:,170:230]=1;far=1-near
        rows=shifted_union([far,near],[100,30],[-1,0,1],[-.5,.5],[-.3,.3])
        self.assertEqual(rows[1]['new_hole_pixels'],0)
        self.assertGreater(rows[0]['new_hole_pixels'],0)
        self.assertGreater(rows[2]['new_hole_pixels'],0)
        reduced=shifted_union([far,near],[100,90],[-1,0,1],[-.5,.5],[-.3,.3])
        self.assertLess(max(r['new_hole_pixels'] for r in reduced),max(r['new_hole_pixels'] for r in rows))
