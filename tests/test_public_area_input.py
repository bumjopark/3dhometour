import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from auto_area_scale import exclusive_area
from public_area_input import validate


def word(text, y=10):
    return {'text': text, 'confidence': .99,
            'polygon': [[10, y], [230, y], [230, y+20], [10, y+20]]}


class PublicAreaInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        self.identity = {'complex': '검증용 아파트', 'unit_type': '84A'}
        self.quote = '검증용 아파트 / 84A / 공급면적 110.30㎡ / 전용면적 84.95㎡'
        self.path = self.root / 'data/source.txt'
        self.path.write_text(self.quote)
        self.area = {'cohort': 'L', **self.identity, 'area_m2': 84.95,
                     'url': 'https://example.com/original-unit-page',
                     'source_path': 'data/source.txt',
                     'source_sha256': hashlib.sha256(self.path.read_bytes()).hexdigest(),
                     'evidence_quote': self.quote}

    def test_missing_table_uses_sourced_input_and_discloses_transcription(self):
        actual = validate(self.area, self.identity, self.root)
        with patch('public_area_input.validate', return_value=actual):
            result = exclusive_area([word('84A')], public_input=self.area, plan_identity=self.identity)
        self.assertEqual(result['area_m2'], 84.95)
        self.assertEqual(result['operator_area_values'], 1)
        self.assertTrue(result['input_preparation_only'])
        self.assertEqual(result['observations'][0]['role'], 'input-preparation-only-not-ground-truth')

    def test_different_complex_or_type_and_other_cohort_are_rejected(self):
        for key, value in [('complex', '다른 아파트'), ('unit_type', '84B')]:
            wrong = {**self.identity, key: value}
            with self.assertRaisesRegex(ValueError, 'identity mismatch'):
                validate(self.area, wrong, self.root)
        with self.assertRaisesRegex(ValueError, 'occupied-home'):
            validate({**self.area, 'cohort': 'S'}, self.identity, self.root)

    def test_tampered_source_or_nonexistent_quote_is_rejected(self):
        self.path.write_text(self.quote + ' altered')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            validate(self.area, self.identity, self.root)
        self.path.write_text(self.quote)
        with self.assertRaisesRegex(ValueError, 'absent'):
            validate({**self.area, 'evidence_quote': 'fabricated area'}, self.identity, self.root)

    def test_supply_value_wrong_exclusive_value_and_type_prefix_are_rejected(self):
        for quote in ['검증용 아파트 84A 공급면적84.95㎡',
                      '검증용 아파트 84A 전용면적84.50㎡',
                      '검증용 아파트 84A1 전용면적84.95㎡']:
            self.path.write_text(quote)
            area = {**self.area, 'evidence_quote': quote,
                    'source_sha256': hashlib.sha256(self.path.read_bytes()).hexdigest()}
            with self.assertRaises(ValueError):
                validate(area, self.identity, self.root)

    def test_public_input_cannot_rescue_ambiguous_or_existing_plan_table(self):
        actual = validate(self.area, self.identity, self.root)
        with patch('public_area_input.validate', return_value=actual):
            for words in [[word('전용면적84.95㎡')],
                          [word('전용면적84.95㎡'), word('전용면적84.85㎡', 50)],
                          [word('공급면적110.30㎡')]]:
                with self.assertRaises(ValueError):
                    exclusive_area(words, public_input=self.area, plan_identity=self.identity)

    def test_range_and_source_path_are_checked(self):
        for value in [79.99, 89.991, float('nan'), True]:
            with self.assertRaisesRegex(ValueError, '80–89.99'):
                validate({**self.area, 'area_m2': value}, self.identity, self.root)
        with self.assertRaisesRegex(ValueError, 'project file'):
            validate({**self.area, 'source_path': '../source.txt'}, self.identity, self.root)

    def test_manifest_schema_requires_identity_and_disallows_geometry_override(self):
        from jsonschema import Draft202012Validator
        root = Path(__file__).resolve().parents[1]
        validator = Draft202012Validator(json.loads((root/'configs/automation/input-manifest.schema.json').read_text()))
        meta = {'id': 'example', 'title': 'example', 'plan': 'data/plan.jpg',
                'plan_url': 'https://example.com/plan', 'videos': [], 'public_area_input': self.area}
        self.assertFalse(validator.is_valid(meta))
        meta['plan_identity'] = self.identity
        self.assertTrue(validator.is_valid(meta))
        meta['public_area_input'] = {**self.area, 'wall_coordinates': [1, 2]}
        self.assertFalse(validator.is_valid(meta))
