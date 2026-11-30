import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from partition_recovery import shared_boundary_supported_candidates as supported_candidates

SETTINGS={'minimum_shared_length_m':.5,'maximum_boundary_separation_m':.4,'maximum_line_distance_m':.5,'maximum_endpoint_overhang_m':.15}

class SharedSupportTests(unittest.TestCase):
    def supported(self,stroke):
        rooms=[{'id':'service1','bounds':[100,0,200,100]}, {'id':'service2','bounds':[100,100,200,200]}, {'id':'bath','bounds':[0,0,100,200]}]
        labels=[{'id':'service1','kind':'utility'},{'id':'service2','kind':'utility'},{'id':'bath','kind':'bath'}]
        return supported_candidates([stroke],rooms,labels,[.02,.02],SETTINGS)

    def test_short_shared_overlap_cannot_extend_wall_across_neighbor_bathtub(self):
        stroke={'from':[20,100],'to':[170,100],'axis':'h','thicknessPixels':5}
        accepted,audit=self.supported(stroke)
        self.assertEqual(accepted,[])
        self.assertFalse(audit[0]['accepted_for_classification'])

    def test_whole_stroke_on_shared_boundary_is_unchanged(self):
        stroke={'from':[100,100],'to':[190,100],'axis':'h','thicknessPixels':5}
        accepted,audit=self.supported(stroke)
        self.assertEqual(accepted,[stroke])
        self.assertEqual(audit[0]['supporting_boundaries'][0]['rooms'],['service1','service2'])

    def test_interior_fixture_line_is_not_a_shared_boundary(self):
        stroke={'from':[120,50],'to':[180,50],'axis':'h','thicknessPixels':3}
        self.assertFalse(self.supported(stroke)[0])

if __name__=='__main__':unittest.main()
