import unittest,tempfile,json,hashlib,sys
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from check_visual_options import verified_reuse_cases
class CaptureReuse(unittest.TestCase):
 def test_only_proven_pixel_equal_cases_can_be_reused(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'old').mkdir();(p/'ref').mkdir();cfg=p/'cfg.json';cfg.write_text('{}')
   Image.new('RGB',(3,3),'white').save(p/'old/a.png');Image.new('RGB',(3,3),'white').save(p/'ref/a.png')
   report=p/'old/report.json';report.write_text(json.dumps({'config_sha256':hashlib.sha256(cfg.read_bytes()).hexdigest(),'cases':[{'name':'a','image':'a.png','pixel_equal':True},{'name':'bad','pixel_equal':False}]}))
   self.assertEqual(list(verified_reuse_cases(report,cfg,p/'ref')),['a'])
   im=Image.open(p/'old/a.png');im.putpixel((0,0),(254,255,255));im.save(p/'old/a.png')
   with self.assertRaisesRegex(ValueError,'do not match'):verified_reuse_cases(report,cfg,p/'ref')
