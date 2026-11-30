import importlib.util,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('evaluate_exterior',ROOT/'scripts/evaluate_exterior_panorama.py');ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)

class EvaluationTests(unittest.TestCase):
    def test_illustrative_context_exports_geometry_but_not_private_evidence(self):
        building=dict(angle=0,angularBounds=[-.1,.1],distance=65,width=13,
            topAboveEye=12,bottomAboveEye=-9,depth=6,wallColor='#aaaaaa',
            windowColor='#777777',windowRows=8,windowColumns=5,
            gridEvidence={'path':'private/frame.jpg'},observedBottomAboveEye=-3)
        raw={'home':'example','facades':{'south':{'status':'candidate',
            'buildingColor':'#aaaaaa','illustrativeContext':{'buildings':[building],
            'groundBelowEye':9,'assumedDistance':65,'source':'private/labels.png'}}}}
        public=ev.public_home(raw)['facades']['south']['illustrativeContext']
        self.assertFalse(public['measuredLayout'])
        self.assertEqual(public['buildings'][0]['distance'],65)
        self.assertNotIn('private',json.dumps(public))
        self.assertNotIn('observedBottomAboveEye',public['buildings'][0])

    def test_public_candidate_drops_private_paths_and_prior_manual_inputs(self):
        raw={'home':'example','photos':{},'facades':{'south':{'status':'unobserved','reason':'missing','sourceFrames':['private/path']}},'manual_dependencies':['private config'],'windows':[],'interiorWindowIds':['internal'],'auditSourceFrames':{'window':'private/original.jpg'},'auditSourceSelections':{'window':{'private_note':'private input metadata'}}}
        public=ev.public_home(raw)
        self.assertEqual(public['interiorWindowIds'],['internal'])
        self.assertNotIn('private',json.dumps(public));self.assertNotIn('manual_dependencies',public)

    def test_missing_visual_evidence_or_missing_window_never_promotes(self):
        policy=json.loads((ROOT/'configs/evaluation/wo-36-policy.json').read_text())
        candidate={'windows':[{'id':'window'}],'facades':{'south':{'status':'candidate','supportedAngularSpan':True}},'bytes':12}
        case={'status':'passed','requested_distance_pass':True,'captures':[{'size':s,'seam':{'numeric_pass':True}} for s in policy['sizes']]}
        walk={'status':'passed','cases':[{**case,'window':'window','view':{'name':v}} for v in policy['capture_views']]}
        gate=ev.gates(candidate,{'all_videos_scanned':True},walk,policy)
        self.assertFalse(gate['passed']);self.assertIsNone(gate['criteria']['visual_review'])
        visual={'visible_photo_ends':0,'visible_private_overlays':0,'geometry_acceptable':True}
        self.assertTrue(ev.gates(candidate,{'all_videos_scanned':True},walk,policy,visual)['passed'])
        self.assertFalse(ev.gates(candidate,{'all_videos_scanned':True},{**walk,'cases':[case]},policy,visual)['passed'])
