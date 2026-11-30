import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import auto_video_pipeline as pipeline


class VideoObservationCacheTests(unittest.TestCase):
    def run_case(self, change=None):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source={'id':'video1','youtubeId':'abcdefghijk','sha256':'original-video-hash'}
            coarse={'status':'completed','sources':[source.copy()],'sample_seconds':4,'manual_coordinates':0,'samples':[]}
            if change:change(coarse)
            files={'context.json':{'sources':[source]},'coarse.json':coarse,
                   'rules.json':{'video':{'sample_seconds':4}},'topology.json':{'revision':'new walls'}}
            for name,value in files.items():(root/name).write_text(json.dumps(value))
            stages=[]
            def command(label,argv):
                stages.append(label);folder=root/'out/cuts';folder.mkdir();(folder/'report.json').write_text('{}')
            with patch.object(pipeline,'fuse_files',return_value=({'recomputed':True},{})) as fuse:
                result,_=pipeline.collect(root/'manifest.json',root/'context.json',root/'topology.json',root/'rules.json','unused',root/'out',command,root/'coarse.json')
                self.assertEqual(stages,['video-scene-cuts'])
                self.assertEqual(fuse.call_args.args[2],root/'topology.json')
                self.assertTrue(result['recomputed'])
                proof=json.loads((root/'out/provenance.json').read_text())
                self.assertEqual(proof['coarse_observation_cache']['sha256'],pipeline.sha(root/'coarse.json'))

    def test_valid_raw_observations_recompute_cuts_and_fusion_with_new_topology(self):
        self.run_case()

    def test_wrong_video_or_sampling_or_manual_geometry_is_rejected(self):
        for change in [lambda d:d['sources'][0].update(sha256='different'),
                       lambda d:d.update(sample_seconds=8),
                       lambda d:d.update(manual_coordinates=2)]:
            with self.subTest(change=change),self.assertRaises(ValueError):self.run_case(change)
