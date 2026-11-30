import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from plan_evidence import retain_initial_room_reads


def word(text, x=10, y=10, confidence=.95, width=20):
    return {'text': text, 'confidence': confidence,
            'polygon': [[x,y],[x+width,y],[x+width,y+10],[x,y+10]]}


def ocr(*words):
    return {'plan_sha256': 'same-original', 'words': list(words)}


class RoomReadRetentionTests(unittest.TestCase):
    def test_unreadable_retry_cannot_erase_verified_source_name(self):
        first = ocr(word('욕실2'))
        later = ocr(word('실?'), word('욕실1', x=60))
        originals = copy.deepcopy((first, later))
        result, audit = retain_initial_room_reads(first, later, [0,0,100,100], .85)
        self.assertEqual([w['text'] for w in result['words']], ['실?', '욕실1', '욕실2'])
        self.assertEqual(audit['retained'][0]['word'], first['words'][0])
        self.assertEqual((first, later), originals)

    def test_recognized_overlap_wins_even_when_conflicting_or_low_confidence(self):
        for name in ['욕실2', '욕실1', '침실1']:
            with self.subTest(name=name):
                later = ocr(word(name, x=20, confidence=.4))
                result, audit = retain_initial_room_reads(ocr(word('욕실2')), later, [0,0,100,100], .85)
                self.assertEqual(result['words'], later['words'])
                self.assertEqual(audit['retained'], [])
                self.assertEqual(bool(audit['blocked_conflicts']), name != '욕실2')

    def test_outside_partial_low_unknown_and_equipment_are_not_restored(self):
        candidates = [word('욕실2', x=-1), word('욕실2', x=95),
                      word('욕실2', confidence=.84), word('욕실2', confidence=True),
                      word('욕실2', confidence=float('nan')),
                      word('욕실2', confidence=1.1), word('실?'), word('단천장')]
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                result, audit = retain_initial_room_reads(ocr(candidate), ocr(), [0,0,100,100], .85)
                self.assertEqual(result['words'], [])

    def test_one_unknown_retry_box_does_not_consume_two_distinct_source_names(self):
        first = ocr(word('현관창고'), word('현관', x=50))
        later = ocr(word('통골현관', width=65))
        result, audit = retain_initial_room_reads(first, later, [0,0,100,100], .85)
        self.assertEqual([w['text'] for w in result['words']], ['통골현관', '현관창고', '현관'])
        self.assertEqual(len(audit['retained']), 2)

    def test_duplicate_initial_reads_do_not_create_duplicate_rooms(self):
        first = ocr(word('욕실2'), word('욕실2', x=12))
        result, audit = retain_initial_room_reads(first, ocr(), [0,0,100,100], .85)
        self.assertEqual(len(result['words']), 1)

    def test_other_source_pixels_cannot_supply_missing_labels(self):
        with self.assertRaisesRegex(ValueError, 'different source plans'):
            retain_initial_room_reads(ocr(word('욕실2')), {'plan_sha256': 'different', 'words': []}, [0,0,100,100], .85)


if __name__ == '__main__':
    unittest.main()
