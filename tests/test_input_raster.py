import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import json,tempfile,unittest
from pathlib import Path
from PIL import Image
from input_raster import normalize_manifest,sha
POLICY=json.loads((Path(__file__).resolve().parents[1]/'configs/automation/input-raster.json').read_text())
class RasterIntakeTests(unittest.TestCase):
 def setup_source(self,root,name,mode='RGBA'):
  im=Image.new(mode,(13,7));im.putdata([(x*17%256,x*29%256,x*31%256,x*47%256) if mode=='RGBA' else (x*17%256,x*29%256,x*31%256) for x in range(91)]);source=root/name;im.save(source,lossless=True);manifest=root/'input.json';manifest.write_text(json.dumps({'id':'test-home','plan':name,'plan_url':'https://example.invalid/plan','videos':[]}));return source,manifest
 def test_webp_preserves_alpha_decoded_pixels_and_original_bytes(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);source,manifest=self.setup_source(root,'plan.webp');before=(sha(source),sha(manifest));effective,meta,audit=normalize_manifest(manifest,root/'normalized',root,POLICY)
   self.assertTrue(audit['pixels_identical']);self.assertEqual(audit['pixel_mode'],'RGBA');self.assertEqual(before,(sha(source),sha(manifest)));self.assertEqual(meta['plan'],'normalized/plan.png');self.assertNotEqual(effective,manifest)
 def test_png_with_jpeg_suffix_keeps_original_encoding_and_path(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);source,manifest=self.setup_source(root,'source.png');disguised=root/'source.jpg';source.rename(disguised);manifest.write_text(json.dumps({'plan':'source.jpg'}));effective,meta,audit=normalize_manifest(manifest,root/'normalized',root,POLICY)
   self.assertFalse(audit['changed']);self.assertEqual(effective,manifest);self.assertEqual(meta['plan'],'source.jpg');self.assertFalse((root/'normalized').exists())
 def test_multiple_pages_or_invalid_image_stop_before_normalized_output(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);p=root/'source.tiff';Image.new('RGB',(5,5)).save(p,save_all=True,append_images=[Image.new('RGB',(5,5),'white')]);manifest=root/'input.json';manifest.write_text(json.dumps({'plan':'source.tiff'}))
   with self.assertRaisesRegex(ValueError,'Multiple'):normalize_manifest(manifest,root/'normalized',root,POLICY)
   self.assertFalse((root/'normalized').exists());p=root/'bad.webp';p.write_bytes(b'not an image');manifest.write_text(json.dumps({'plan':'bad.webp'}))
   with self.assertRaises(OSError):normalize_manifest(manifest,root/'normalized',root,POLICY)
if __name__=='__main__':unittest.main()
