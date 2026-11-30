import json
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from plan_region import enclosed_footprint, footprint_completeness
from area_scale import evaluate, calibrate, evaluate_row

RULES=json.loads((Path(__file__).resolve().parents[1]/'configs/automation/area-scale-rules.json').read_text())

class AreaScaleSafetyTests(unittest.TestCase):
    def test_room_width_is_not_reported_as_whole_house_or_missing_axis_as_zero(self):
        p={'id':'room','axes':{'x':.01,'z':.01},'completeness':{'accepted':True}}
        t={'whole_axis_chains':{'x':{'points':[[0,0],[450,0]],'printed_parts_m':[4.5],
            'whole_house':False,'reference_scope':'room_width','reference_label':'거실 방 폭'}}}
        r=evaluate_row(p,t)
        self.assertFalse(r['axes']['x']['whole_house'])
        self.assertEqual(r['axes']['x']['reference_label'],'거실 방 폭')
        self.assertEqual(r['axes']['x']['printed_total_m'],4.5)
        self.assertEqual(r['unmeasured_axes'],['z'])
        self.assertNotIn('z',r['axes'])

    def plan(self):
        rgb=np.full((400,500,3),255,np.uint8)
        rgb[100:350,40:460]=30;rgb[110:340,50:450]=200
        # Broad upper kitchen band with several short steps, not a rectangle.
        rgb[45:130,150:380]=30;rgb[55:130,160:370]=200
        rgb[35:65,220:270]=30;rgb[45:65,230:260]=200
        return rgb

    def test_protrusion_and_service_space_retained(self):
        rgb=self.plan();mask,_=enclosed_footprint(rgb,RULES['footprint'])
        self.assertTrue(mask[70,200]);self.assertTrue(mask[45,245])
        self.assertFalse(mask[55,70]);self.assertTrue(footprint_completeness(rgb,mask,RULES['completeness'])['accepted'])

    def test_missing_top_wall_rejected_even_when_main_blob_is_complete(self):
        rgb=self.plan();mask,_=enclosed_footprint(rgb,RULES['footprint']);mask[:130]=False
        audit=footprint_completeness(rgb,mask,RULES['completeness'])
        self.assertFalse(audit['accepted']);self.assertGreater(audit['missing_fraction'],.1)

    def test_silent_failure_cannot_be_averaged_away(self):
        predictions=[];truth=[]
        for i in range(5):
            predictions.append({'id':str(i),'plan_sha256':'source','axes':{'x':1.11 if i==0 else 1.,'z':1.},'completeness':{'accepted':True}})
            truth.append({'id':str(i),'plan_sha256':'source','whole_axis_chains':{a:{'points':[[0,0],[10,10]],'printed_parts_m':[4,6]} for a in ['x','z']}})
        result=evaluate({'rows':predictions},{'homes':truth});self.assertEqual(result['status'],'rejected');self.assertEqual(result['silent_failures'],1)
        predictions[0]['completeness']['accepted']=False
        result=evaluate({'rows':predictions},{'homes':truth});self.assertEqual(result['status'],'accepted');self.assertEqual(result['safe_rejections'],1)
        for p in predictions[1:3]:p['completeness']['accepted']=False
        self.assertEqual(evaluate({'rows':predictions},{'homes':truth})['status'],'rejected')

    def test_mismatched_or_partial_fresh_truth_cannot_pass(self):
        p={'id':'a','plan_sha256':'source','axes':{'x':1,'z':1},'completeness':{'accepted':True}}
        t={'id':'a','plan_sha256':'other','whole_axis_chains':{}}
        with self.assertRaises(ValueError):evaluate({'rows':[p]},{'homes':[t]})
        t['plan_sha256']='source'
        with self.assertRaises(ValueError):evaluate({'rows':[p]},{'homes':[t]})

if __name__=='__main__':unittest.main()
