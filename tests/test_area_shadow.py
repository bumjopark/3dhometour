import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from area_shadow import record
from auto_plan import sha


class AreaShadowTests(unittest.TestCase):
    def test_foreign_ocr_is_retained_as_unavailable_not_zero_or_prediction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); plan = root / 'plan.png'
            Image.new('RGB', (80, 80), 'white').save(plan)
            with patch('area_shadow.infer') as infer:
                result = record(plan, {'plan_sha256': 'other-image', 'words': []},
                                {'id': 'test'}, root / 'shadow', root / 'activation.json')
                infer.assert_not_called()
            prediction = json.loads((root / 'shadow/prediction.json').read_text())
            self.assertEqual(result['status'], 'unavailable')
            self.assertIsNone(prediction['axes'])
            self.assertIsNone(prediction['whole_extent_m'])
            self.assertFalse(prediction['used_for_generation'])
            self.assertEqual(result['sha256'], sha(root / 'shadow/prediction.json'))

    def test_missing_area_keeps_failure_and_prevents_overwriting_first_prediction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); plan = root / 'plan.png'
            Image.new('RGB', (80, 80), 'white').save(plan)
            ocr = {'plan_sha256': sha(plan), 'words': []}
            with patch('area_shadow.infer', side_effect=ValueError('면적 필요')):
                result = record(plan, ocr, {'id': 'test'}, root / 'shadow', root / 'activation.json')
            original = (root / 'shadow/prediction.json').read_bytes()
            self.assertIn('면적 필요', original.decode())
            self.assertEqual(result['status'], 'unavailable')
            with self.assertRaises(FileExistsError):
                record(plan, ocr, {'id': 'test'}, root / 'shadow', root / 'activation.json')
            self.assertEqual(original, (root / 'shadow/prediction.json').read_bytes())
