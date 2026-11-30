import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from card_room_names import split_merged_words  # noqa: E402

BOX = [[0, 0], [160, 0], [160, 20], [0, 20]]


def texts(text, names):
    words, audit = split_merged_words([{'text': text, 'polygon': BOX, 'confidence': .6}], names)
    return [w['text'] for w in words], words, audit


class CardRoomNamesTest(unittest.TestCase):
    def test_glued_labels_split_with_card_names_and_box_offsets(self):
        got, words, audit = texts('드레스실 안방혹실', ['드레스실', '안방욕실', '안방'])
        self.assertEqual(got, ['드레스실', '안방욕실'])
        self.assertEqual(words[1]['card_name_correction'], {'ocr': '안방혹실', 'card': '안방욕실'})
        self.assertLess(words[0]['polygon'][1][0], words[1]['polygon'][0][0] + 1e-9)
        self.assertEqual(len(audit), 1)

    def test_compound_printed_name_and_two_character_typos_are_not_split(self):
        names = ['주방/식당', '주방 팬트리', '안방', '팬트리', '실외기실 대피공간']
        self.assertEqual(texts('주방 팬트리', names)[0], ['주방 팬트리'])
        self.assertEqual(texts('실외기실 대피공간', names)[0], ['실외기실 대피공간'])
        self.assertEqual(texts('주방 안방', ['안방', '팬트리'])[0], ['주방 안방'])

    def test_room_number_is_never_corrected_as_a_typo(self):
        got, words, _ = texts('침실2 드레스룸', ['침실1', '드레스룸', '안방'])
        self.assertEqual(got, ['침실2 드레스룸'])  # only one card name matched: no split, no renumbering
        got, words, _ = texts('침실2 드레스룸', ['침실1', '침실2', '드레스룸'])
        self.assertEqual(got, ['침실2', '드레스룸'])
        self.assertNotIn('card_name_correction', words[0])

    def test_vertical_label_box_is_split_along_y(self):
        tall = [[0, 0], [20, 0], [20, 160], [0, 160]]
        words, _ = split_merged_words([{'text': '팬트리 드레스룸', 'polygon': tall, 'confidence': .6}], ['팬트리', '드레스룸'])
        self.assertEqual([w['text'] for w in words], ['팬트리', '드레스룸'])
        first, second = words[0]['polygon'], words[1]['polygon']
        self.assertEqual((first[0][0], first[1][0]), (0, 20))  # full width, split in height
        self.assertLessEqual(max(p[1] for p in first), min(p[1] for p in second) + 1e-9)

    def test_no_card_or_long_note_is_unchanged(self):
        self.assertEqual(texts('드레스실 안방혹실', [])[0], ['드레스실 안방혹실'])
        self.assertEqual(texts('2 거실 주방 현관 주방관트리', ['거실', '현관', '주방 팬트리'])[0], ['2 거실 주방 현관 주방관트리'])


if __name__ == '__main__':
    unittest.main()


class RoomNamesManifestTest(unittest.TestCase):
    def test_schema_accepts_names_only(self):
        import json
        from jsonschema import Draft202012Validator
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / 'configs/automation/input-manifest.schema.json').read_text())['properties']['room_names']
        v = Draft202012Validator(schema)
        self.assertTrue(v.is_valid(['안방욕실', '공용욕실']))
        self.assertFalse(v.is_valid([{'name': '안방욕실', 'x': 1}]))
        self.assertFalse(v.is_valid([''] ))
