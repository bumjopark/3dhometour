import importlib.util,json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1];spec=importlib.util.spec_from_file_location('seams',ROOT/'scripts/exterior_seam_metrics.py');seams=importlib.util.module_from_spec(spec);spec.loader.exec_module(seams)

class SeamTests(unittest.TestCase):
    def test_absent_photo_has_no_invented_measurement_or_success(self):
        result=seams.unobserved()
        self.assertFalse(result['numeric_pass'])
        for key in ['boundary_samples','rgb_difference_p95','luminance_difference_p95','gradient_difference_p95','photo_core_pixels']:
            self.assertIsNone(result[key])
        self.assertNotIn('samples',result)

    def test_missing_boundary_is_unknown_and_never_passes(self):
        policy=json.loads((ROOT/'configs/evaluation/wo-36-policy.json').read_text())['seam']
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);image=np.full((20,20,3),100,np.uint8)
            for name in ['full','mask','fallback']:Image.fromarray(image).save(p/(name+'.png'))
            r=seams.measure(p/'full.png',p/'mask.png',p/'fallback.png',policy,p/'samples.npz')
            self.assertIsNone(r['rgb_difference_p95']);self.assertFalse(r['numeric_pass'])

    def test_large_visible_colour_difference_fails_even_with_flat_gradient(self):
        policy=json.loads((ROOT/'configs/evaluation/wo-36-policy.json').read_text())['seam']
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);mask=np.full((20,20,3),[255,188,255],np.uint8)
            Image.fromarray(mask).save(p/'mask.png');Image.new('RGB',(20,20),(200,200,200)).save(p/'full.png');Image.new('RGB',(20,20),(20,20,20)).save(p/'fallback.png')
            r=seams.measure(p/'full.png',p/'mask.png',p/'fallback.png',policy,p/'samples.npz')
            self.assertEqual(r['boundary_samples'],400);self.assertFalse(r['numeric_pass']);self.assertGreater(r['luminance_difference_p95'],.5)

if __name__=='__main__':unittest.main()
