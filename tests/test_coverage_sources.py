import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from plan_evidence import coverage  # noqa: E402


class CoverageSourcesTest(unittest.TestCase):
    def test_reread_label_passes_under_its_own_source(self):
        # WO-155: a card-cell reread label still satisfies the gate but is not counted as printed OCR.
        home = {'rooms': [{'id': 'bath1', 'name': '욕실1'}, {'id': 'bedroom1', 'name': '침실1'}]}
        audit = {'labels': [{'id': 'bath1', 'kind': 'bath', 'position': [50, 50]}, {'id': 'bedroom1', 'kind': 'bedroom', 'position': [150, 50]}],
                 'footprintPixels': [[0, 0], [200, 0], [200, 100], [0, 100]], 'region_selection': {'box': [0, 0, 200, 100]}}
        ocr = {'words': [{'text': '욕실1', 'polygon': [[46, 46], [54, 46], [54, 54], [46, 54]], 'confidence': .99, 'recognition': 'card-cell-reread'},
                         {'text': '침실1', 'polygon': [[140, 44], [160, 44], [160, 56], [140, 56]], 'confidence': .95}], 'plan_sha256': 'x'}
        c = coverage(home, ocr, audit)
        self.assertTrue(c['passed'])
        self.assertEqual(c['label_sources'], {'ocr': 1, 'card_cell_reread': ['욕실1']})


if __name__ == '__main__':
    unittest.main()
