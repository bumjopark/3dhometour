import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from room_dictionary import classify  # noqa: E402
from card_cell_reread import already_read  # noqa: E402


class StemRuleTest(unittest.TestCase):
    def kind(self, text):
        r = classify(text); return r['status'], r['kind']

    def test_room_shaped_names_with_one_kind_become_rooms(self):
        self.assertEqual(self.kind('다용도공간'), ('room', 'utility'))   # WO-156 철산자이
        self.assertEqual(classify('다용도공간2')['canonical'], '다용도공간2')
        self.assertEqual(self.kind("'거실"), ('room', 'living'))       # stray OCR quote (WO-103 to 110 reads)
        self.assertEqual(self.kind('침실인방)'), ('room', 'bedroom'))      # an OCR variant of 침실1(안방) with one stem

    def test_mixed_or_odd_names_stay_unknown(self):
        self.assertEqual(self.kind('욕실2 세탁공간'), ('needs_review', None))  # two labels read as one
        self.assertEqual(self.kind('거실주방'), ('needs_review', None))
        self.assertEqual(self.kind('침실1안방)'), ('needs_review', None))  # two stems: kept for the earlier master-bedroom rule
        self.assertEqual(self.kind('침실1(침실2)'), ('needs_review', None))
        self.assertEqual(self.kind('드레스'), ('needs_review', None))          # not shaped like a room name
        self.assertEqual(self.kind('가나다라마바사아자실'), ('needs_review', None))
        self.assertEqual(self.kind('다용도실수납'), ('nonroom', None))         # nonroom words keep priority

    def test_existing_aliases_are_unchanged(self):
        self.assertEqual(classify('실외기공간')['canonical'], '실외기실')
        self.assertEqual(classify('세탁실')['canonical'], '다용도실')
        self.assertIsNone(classify('욕실').get('rule'))


class AlreadyReadTest(unittest.TestCase):
    def test_missing_name_already_in_the_ocr_is_not_reread(self):
        home = {'rooms': [{'name': '거실'}, {'name': '주방/식당'}]}
        words = [{'text': '거실'}, {'text': '다용도 공간'}, {'text': '주방/식당'}]
        self.assertEqual(already_read(['거실', '다용도공간', '주방/식당', '드레스룸'], home, words), ['다용도공간'])


if __name__ == '__main__':
    unittest.main()
