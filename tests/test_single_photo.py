import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import single_photo as photo
import auto_exterior

class SinglePhotoTests(unittest.TestCase):
    def test_score_uses_only_clean_pixels(self):
        im=np.zeros((50,50,3),np.uint8);im[::2]=255
        mask=np.zeros((50,50),np.uint8);mask[10:40,10:40]=255
        result=photo.score_frame(im,mask)
        self.assertEqual(result['clean_pixels'],900)
        self.assertAlmostEqual(result['score'],900*result['sharpness'])
        self.assertGreater(result['score'],0)
        self.assertEqual(photo.score_frame(im,np.zeros_like(mask))['score'],0)

    def test_diagnosis_distinguishes_scan_pool_and_privacy(self):
        job={'windows':[{'id':'w','facade':'south','room':'living'}],'segments':[{'room':'living','start':0,'end':2}]}
        report={'videos':[{'frames':[{'facade':'south'}]*3,'selected':[{'facade':'south','raw_mask_pixels':2000,'clean_pixels':200}]}]}
        row=photo.diagnostic_table(job,report)[0]
        self.assertEqual((row['scan_frames_with_direction'],row['native_frames_examined'],row['clean_frames_at_least_1000px']),(3,1,0))
        self.assertEqual(row['reason'],'개인정보 제거 뒤 부족')
        self.assertFalse(row['direction_truth_verified'])
        report['videos'][0]['selected'][0]['clean_pixels']=1001
        self.assertIsNone(photo.diagnostic_table(job,report)[0]['reason'])

    def test_optional_prepare_failure_preserves_home(self):
        with patch.object(auto_exterior,'prepare',side_effect=ValueError('invalid source')):
            result=auto_exterior.run_optional({},Path('home.json'),{},Path('out'),{'settings':'settings','gpu':0},None,sys.executable)
        self.assertEqual(result['status'],'failed-preserved')
        self.assertFalse(result['automatic_promotion'])
        self.assertIn('home retained',result['fallback'])

    def test_legacy_unit_guard_remains_strict(self):
        home={'videos':[{'id':'unknown','sameUnit':'unknown'},{'id':'yes','sameUnit':True,'unitContinuousVerified':True}]}
        meta={'videos':[{'id':'unknown','youtubeId':'a'},{'id':'yes','youtubeId':'b'}]}
        accepted,excluded=auto_exterior.eligible_sources(home,meta)
        self.assertEqual([v['id'] for v in accepted],['yes'])
        self.assertEqual([v['id'] for v in excluded],['unknown'])

    def test_frozen_diagnosis_precedes_single_frame_asset_and_tie_is_deterministic(self):
        import cv2,hashlib
        from PIL import Image
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)
            im=np.zeros((48,48,3),np.uint8);im[::2]=255;mask=np.full((48,48),255,np.uint8)
            cv2.imwrite(str(folder/'a.png'),im);cv2.imwrite(str(folder/'m.png'),mask)
            src={'frame':'a.png','clean_mask':'m.png','seconds':9}
            job={'comparison_only':True,'windows':[{'id':'w','room':'living','facade':'face-0'}],'segments':[],
                'videos':[{'id':'video1','youtubeId':'id','sameUnit':'unknown'}],'single_photo_policy_sha256':'fixed',
                'settings':{'webp_quality':86,'internal_mask_feather_pixels':8},
                'single_photo_policy':{'candidate_pool':{'minimum_clean_pixels':1000},'promotion':{'automatic':False},'projection':{'assumed_vertical_fov_degrees':70,'horizon_uv':.5,'horizon_status':'unmeasured'}}}
            report={'videos':[{'id':'video1','frames':[],'selected':[{'facade':'face-0','clean_pixels':2304,'raw_mask_pixels':2304}]}],
                'facades':[{'facade':'face-0','video':'video1','sameUnit':'unknown','sources':[src,{**src,'seconds':7}]}]}
            photo.dump(folder/'report.json',report);before=photo.sha(folder/'report.json');photo.finish(folder,job,report)
            diagnosis=json.loads((folder/'diagnosis-frozen.json').read_text())
            self.assertFalse(diagnosis['candidate_assets_created']);self.assertEqual(diagnosis['source_pools_sha256'],before)
            selected=report['facades'][0];self.assertEqual(selected['source_seconds'],7)
            self.assertEqual(selected['sameUnit'],'unknown');self.assertFalse(selected['automatic_promotion'])
            self.assertLessEqual(diagnosis['created_at'],selected['created_at'])
            self.assertEqual(selected['sha256'],photo.sha(folder/selected['file']))
