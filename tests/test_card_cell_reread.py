import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from card_cell_reread import missing_names  # noqa: E402


def home(*names):
    return {'rooms': [{'name': n} for n in names]}


class MissingNamesTest(unittest.TestCase):
    def test_numbered_repeats_are_present(self):
        card = ['발코니', '발코니', '욕실', '욕실', '거실']
        self.assertEqual(missing_names(card, home('발코니1', '발코니2', '욕실1', '욕실2', '거실')), [])

    def test_really_missing_names_stay_missing(self):
        self.assertEqual(missing_names(['욕실1', '욕실2', '알파룸'], home('욕실2')), ['욕실1', '알파룸'])
        self.assertEqual(missing_names(['욕실', '욕실'], home('욕실1')), ['욕실'])
        self.assertEqual(missing_names(['침실1'], home('침실2')), ['침실1'])


if __name__ == '__main__':
    unittest.main()
