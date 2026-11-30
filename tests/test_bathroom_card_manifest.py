import json,sys,unittest
from pathlib import Path
from jsonschema import Draft202012Validator
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from generate_home import validate_manifest
class BathroomCardManifestTests(unittest.TestCase):
 def test_only_printed_name_and_water_kind_are_allowed(self):
  schema=json.loads((ROOT/'configs/automation/input-manifest.schema.json').read_text())['properties']['bathrooms'];v=Draft202012Validator(schema)
  self.assertTrue(v.is_valid([{'name':'욕실1','water_kind':'bathtub'}]));self.assertTrue(v.is_valid([]))
  for value in [[{'name':'욕실1','water_kind':'shower','x':1}],[{'name':'욕실1','water_kind':'shower-compact'}],[{'room':'bath1','water_kind':'bathtub'}]]:self.assertFalse(v.is_valid(value))
 def test_duplicate_printed_names_rejected_before_any_source_job(self):
  m={'id':'example','title':'test','plan':'missing.png','plan_url':'https://example.com','videos':[],'bathrooms':[{'name':'욕실1','water_kind':'shower'},{'name':'욕실 1','water_kind':'bathtub'}]}
  with self.assertRaisesRegex(ValueError,'unique'):validate_manifest(m)
