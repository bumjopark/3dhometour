import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import unittest
from plan_region import variant_kind
class PrintedVariantTests(unittest.TestCase):
 def test_expanded_heading_and_optional_package_note(self):
  for text in ['확장형','확장형 (유상옵션)','확장형(유상움션)','확장기본형','확장형（유상옵션）','발코니 확장+추가선택품목']:
   self.assertEqual(variant_kind(text),'expanded',text)
 def test_option_caption_does_not_become_main_expanded(self):
  for text in ['기본제공옵션(확장형)','유상옵션 확장형','선택품목','선택형2']:
   self.assertEqual(variant_kind(text),'option',text)
 def test_negative_prefix_and_basic_are_not_expanded(self):
  for text in ['비확장형','미확장형','기본형']:
   self.assertEqual(variant_kind(text),'basic',text)
  self.assertIsNone(variant_kind('84A UNIT PLAN'))
if __name__=='__main__':unittest.main()
