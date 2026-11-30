import importlib.util
from pathlib import Path
import unittest
import numpy as np

path=Path(__file__).resolve().parents[1]/'scripts/exterior_context_fit.py'
spec=importlib.util.spec_from_file_location('context_fit',path)
context=importlib.util.module_from_spec(spec);spec.loader.exec_module(context)


class ContextFitTests(unittest.TestCase):
    def test_hidden_pixels_cannot_supply_buildings_or_ground_height(self):
        rgba=np.full((100,160,4),255,np.uint8);rgba[:,:,3]=0
        mask=np.ones((100,160),bool)
        result=context.profiles_from_maps(rgba,mask,mask,{'phi_bounds':[-.6,.6],'vertical_bounds':[-.6,.6]}, {})
        self.assertEqual(result['buildings'],[])
        self.assertIsNone(result['groundBelowEye'])
        self.assertFalse(result['measuredLayout'])

    def test_visible_silhouette_is_projected_with_explicit_assumed_distance(self):
        rgba=np.full((160,240,4),255,np.uint8);rgba[:,:,:3]=180
        building=np.zeros((160,240),bool);building[20:120,70:170]=True
        ground=np.zeros_like(building);ground[130:155,:]=True
        result=context.profiles_from_maps(rgba,building,ground,{'phi_bounds':[-.6,.6],'vertical_bounds':[-.6,.6]}, {'context_distance_m':65})
        self.assertGreater(len(result['buildings']),0)
        self.assertGreater(result['groundBelowEye'],0)
        self.assertEqual(result['assumedDistance'],65)
        for item in result['buildings']:
            self.assertGreater(item['topAboveEye'],item['bottomAboveEye'])
            self.assertLess(abs(item['angle']),.3)
            self.assertGreater(item['width'],0)
        self.assertFalse(result['measuredLayout'])
