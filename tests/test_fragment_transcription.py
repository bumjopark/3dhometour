import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from auto_evidence import accept_label_correction
from auto_plan import merge_room_words, word_record, room_kind
from room_dictionary import settings, classify, room_name_fragment


def word(text, y=10):
    return {'text': text, 'confidence': .6,
            'polygon': [[10,y],[40,y],[40,y+18],[10,y+18]]}


def answer(text, confidence=.95, status='readable'):
    return {'text': text, 'confidence': confidence, 'status': status}


class FragmentTranscriptionTests(unittest.TestCase):
    def test_source_fragment_is_retained_but_cannot_become_a_room_alone(self):
        for old, new in [('더툼','더룸'), ('스톱','스룸'), ('가주','가족'), ('드러','드레')]:
            with self.subTest(old=old):
                out = accept_label_correction(word(old), answer(new), .85, settings())
                self.assertEqual(out['text'], new)
                self.assertEqual(out['recognition'], 'qwen-bounded-fragment')
                self.assertEqual(out['original_ocr'], old)
                self.assertEqual(classify(out['text'])['status'], 'needs_review')
                self.assertIsNone(room_kind(out['text']))

    def test_exact_source_fragments_join_only_with_observed_spatial_evidence(self):
        upper = word('파우', 10)
        lower = accept_label_correction(word('더툼', 28), answer('더룸'), .85, settings())
        words = [word_record(v) for v in [upper, lower]]
        empty = np.zeros((100,100), bool)
        joined = merge_room_words(words, empty)
        self.assertEqual(len(joined), 1)
        self.assertEqual(classify(joined[0]['text'])['canonical'], classify('파우더룸')['canonical'])
        wall = empty.copy(); wall[28,:] = True
        self.assertEqual(len(merge_room_words([word_record(v) for v in [upper,lower]], wall)), 2)

    def test_numeric_symbols_and_unrelated_transcriptions_stay_unpromoted(self):
        for old, new in [('D','드레'), ('7','더룸'), ('톤','안방침실'),
                         ('단전장','단천장'), ('스데9','구내식당'), ('권','가'),
                         ('포','화장'), ('권','공간')]:
            with self.subTest(old=old, new=new):
                original = word(old)
                self.assertEqual(accept_label_correction(original, answer(new), .85, settings()), original)

    def test_valid_room_name_cannot_be_replaced_by_just_a_fragment(self):
        original = word('드레스룸')
        self.assertEqual(accept_label_correction(original, answer('드레'), .85, settings()), original)

    def test_low_confidence_and_unreadable_fragment_are_preserved_as_unknown(self):
        original = word('더툼')
        for response in [answer('더룸',.8), answer('더룸',float('nan')),
                         answer('더룸',True), answer('더룸',.95,'needs_review')]:
            self.assertEqual(accept_label_correction(original, response, .85, settings()), original)

    def test_configuration_can_disable_fragment_correction(self):
        config = {**settings(), 'bounded_reader': {'fragment_transcription': {'enabled': False}}}
        original = word('더툼')
        self.assertFalse(room_name_fragment('더룸', config))
        self.assertEqual(accept_label_correction(original, answer('더룸'), .85, config), original)

    def test_unchanged_unknown_fragment_keeps_original_confidence_and_provenance(self):
        original = word('드레'); original['confidence'] = 1
        self.assertEqual(accept_label_correction(original, answer('드레'), .85, settings()), original)


if __name__ == '__main__':
    unittest.main()
