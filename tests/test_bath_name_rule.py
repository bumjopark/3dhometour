import sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from bath_name_rule import decide, load, name_kind  # noqa: E402

RULE = load()


def label(name, readings=None, kind='bath'):
    return {'id': name, 'name': name, 'kind': kind, 'mergedReadings': readings or [name]}


class BathNameRule(unittest.TestCase):
    def test_named_pair(self):
        entries, _ = decide([label('부부욕실'), label('공용욕실'), label('거실', kind='living')], RULE)
        self.assertEqual(entries, [{'name': '부부욕실', 'water_kind': 'shower'}, {'name': '공용욕실', 'water_kind': 'bathtub'}])

    def test_numbered_pair_in_any_order(self):
        entries, _ = decide([label('욕실2'), label('욕실1')], RULE)
        self.assertEqual([e['water_kind'] for e in entries], ['shower', 'bathtub'])

    def test_family_and_master_bedroom_words(self):
        self.assertEqual(name_kind('가족욕실', RULE), 'bathtub')
        self.assertEqual(name_kind('안방 욕실', RULE), 'shower')

    def test_pipeline_numbers_are_not_printed_numbers(self):
        # Two printed 부부욕실 labels renamed 부부욕실1/2 by the pipeline: both point to a shower.
        entries, reason = decide([label('부부욕실1', ['부부욕실']), label('부부욕실2', ['부부욕실'])], RULE)
        self.assertIsNone(entries); self.assertIn('both names point to shower', reason)

    def test_unnumbered_duplicates_stay_with_the_size_rule(self):
        entries, reason = decide([label('욕실1', ['욕실']), label('욕실2', ['욕실'])], RULE)
        self.assertIsNone(entries); self.assertIn('gives no kind', reason)

    def test_needs_exactly_two(self):
        self.assertIsNone(decide([label('공용욕실')], RULE)[0])
        self.assertIsNone(decide([label('욕실1'), label('욕실2'), label('욕실3')], RULE)[0])

    def test_disagreeing_readings_or_unknown_number(self):
        self.assertIsNone(decide([label('욕실1', ['욕실1', '욕실7']), label('욕실2')], RULE)[0])
        self.assertIsNone(decide([label('욕실2'), label('욕실3')], RULE)[0])


if __name__ == '__main__':
    unittest.main()
