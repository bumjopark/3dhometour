import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from area_text import read_table
from retry_plan_ocr import merge_crop

def word(text,x,y,w=80,confidence=.9):
    return {'text':text,'polygon':[[x,y],[x+w,y],[x+w,y+16],[x,y+16]],'confidence':confidence}

class AreaTextTests(unittest.TestCase):
    def test_sum_rejects_plausible_but_wrong_exclusive_area(self):
        words=[word('주거전용면적',0,0),word('84.6375m²',100,0),word('주거공용면적',0,30),word('24.223Om²',100,30),word('공 급 면 적',0,60),word('108.9105m²',100,60)]
        r=read_table(words);self.assertFalse(r['accepted']);self.assertAlmostEqual(r['residual_m2'],.05)
        words[1]['text']='84.6875m²';self.assertTrue(read_table(words)['accepted'])

    def test_adjacent_columns_cannot_supply_each_others_values(self):
        r=read_table([word('전용면적',0,0),word('84.7621m²',100,0),word('주거공용면적',200,0),word('28.2287m²',300,0),word('공급면적',0,30),word('112.99o8',100,30)])
        self.assertTrue(r['complete']);self.assertEqual(r['values_m2']['exclusive'],84.7621);self.assertEqual(r['residual_m2'],0)

    def test_missing_table_is_explicit_and_numeric_retry_keeps_better_observation(self):
        old=[word('주거공용면적',0,0),word('24.2230m²',100,0)]
        new=[word('24.2280m²',100,0,confidence=.2)]
        merged=merge_crop(old,new,[0,0,200,100],True,'test-evidence')
        r=read_table(merged);self.assertEqual(r['status'],'합 검사 불가');self.assertEqual(r['values_m2']['common'],24.223)

    def test_numbers_are_never_adjusted_to_make_sum_fit(self):
        r=read_table([word('전용면적',0,0),word('84.63m²',100,0),word('공용면적',0,30),word('24.22m²',100,30),word('공급면적',0,60),word('108.91m²',100,60)])
        self.assertFalse(r['accepted']);self.assertEqual(r['values_m2']['exclusive'],84.63)

    def test_inline_area_columns_are_checked_individually(self):
        r=read_table([word('전용면적 84.9600㎡ · 공용면적 26.9400㎡ · 공급면적 111.9000㎡',0,0,700)])
        self.assertTrue(r['complete']);self.assertTrue(r['accepted']);self.assertEqual(r['values_m2'],{'exclusive':84.96,'common':26.94,'supply':111.9})

    def test_other_common_column_is_a_boundary_not_a_second_common_value(self):
        r=read_table([word('전용면적 : 80.9668m',0,0,250),word('공급면적 : 105.9469m',300,0,250),word('주거공용면적 : 24.9801m',0,30,250),word('기타공용면적 : 52.3590m',300,30,250)])
        self.assertTrue(r['accepted']);self.assertEqual(r['values_m2']['common'],24.9801)

    def test_bad_inline_numerals_require_retry_and_are_not_guessed(self):
        r=read_table([word('전용면적:8496OOm · 공용면적:26940Om',0,0,700),word('공급면적:777,9OOOn · 계약면적:765.52OOn',0,30,700)])
        self.assertFalse(r['accepted']);self.assertIsNone(r['values_m2']['exclusive'])

    def test_area_crop_does_not_expand_to_legal_prose(self):
        from area_text import table_crop
        words=[word('전용면적84.9600㎡ 공용면적26.9400㎡ 공급면적111.9000㎡',20,20,600),word('X 본 홍보물에 표기된 세대별 면적은 전용면적 기준이며 전체 계약면적과 다를 수 있습니다',20,800,900)]
        box=table_crop(words,(1000,1000));self.assertLess(box[3],100)


class AreaCorrectionTests(unittest.TestCase):
    """WO-144: two printed relations may fix exactly one misread value."""
    def table(self, exclusive, common, supply, other='56.1175m²', contract='167.3168m²'):
        return [word('전용면적', 0, 0), word(exclusive, 100, 0), word('주거공용면적', 0, 30), word(common, 100, 30),
                word('공급면적', 0, 60), word(supply, 100, 60), word('기타공용면적', 0, 90), word(other, 100, 90),
                word('계약면적', 0, 120), word(contract, 100, 120)]

    def test_one_answer_is_corrected_and_recorded(self):
        r = read_table(self.table('84.9986m²', '26.2007m²', '84.9986m²'))
        self.assertTrue(r['accepted']); self.assertEqual(r['values_m2']['exclusive'], 84.9986)
        self.assertEqual(r['area_text_correction']['field'], 'supply'); self.assertEqual(r['area_text_correction']['corrected'], '111.1993')

    def test_two_answers_need_a_reread_and_are_not_accepted(self):
        r = read_table(self.table('84.6375m²', '24.223Om²', '108.9105m²', '56.9316m²', '165.8421m²'))
        self.assertFalse(r['accepted'])
        self.assertEqual(sorted((c['field'], c['corrected']) for c in r['correction_candidates']), [('common', '24.2730'), ('exclusive', '84.6875')])

    def test_no_single_fix_and_passing_tables_are_unchanged(self):
        r = read_table(self.table('84.6375m²', '24.2230m²', '108.9105m²', '50.0000m²', '165.8421m²'))
        self.assertFalse(r['accepted']); self.assertNotIn('correction_candidates', r); self.assertNotIn('area_text_correction', r)
        ok = read_table(self.table('84.9986m²', '26.2007m²', '111.1993m²'))
        self.assertTrue(ok['accepted']); self.assertNotIn('area_text_correction', ok); self.assertEqual(ok['status'], '통과')

    def test_out_of_range_alternative_makes_the_single_fix_ambiguous(self):
        # WO-155: a 69.97 plan whose exclusive area is read as 89.97 must not "fix" common to 5.50.
        r = read_table(self.table('89.97m²', '25.50m²', '95.47m²', other='35.00m²', contract='130.47m²'))
        self.assertFalse(r['accepted']); self.assertNotIn('area_text_correction', r)
        self.assertEqual(sorted((c['field'], c['corrected'], bool(c.get('outside_range'))) for c in r['correction_candidates']),
                         [('common', '5.50', False), ('exclusive', '69.97', True)])

    def test_reread_confirming_an_out_of_range_exclusive_still_stops(self):
        # WO-155: if the digit reread confirms 69.97 (a non-84 plan), the area stage still refuses the table.
        import tempfile, hashlib, json
        from PIL import Image
        import area_value_reread
        words = self.table('89.97m²', '25.50m²', '95.47m²', other='35.00m²', contract='130.47m²')
        candidates = read_table(words)['correction_candidates']
        original = area_value_reread.review_batches
        self.addCleanup(setattr, area_value_reread, 'review_batches', original)
        with tempfile.TemporaryDirectory() as d:
            plan = Path(d) / 'plan.png'; Image.new('RGB', (300, 200), 'white').save(plan)
            ocr = {'plan_sha256': hashlib.sha256(plan.read_bytes()).hexdigest(), 'words': words}
            order = [c['field'] for c in candidates]
            readings = {order.index('exclusive'): '69.97', order.index('common'): '25.50'}
            area_value_reread.review_batches = lambda items, output, config, prompt, max_tokens=0, stage=None: [
                {**i, 'image': str(i['image']), 'classification': {'index': n, 'text': readings[i['candidate']]}} for n, i in enumerate(items)]
            path, report = area_value_reread.reread(plan, ocr, candidates, Path(d) / 'a', 'unused')
            if path is not None:
                self.assertFalse(read_table(json.loads(path.read_text())['words'])['accepted'])

    def test_reread_takes_only_an_exact_unique_reading(self):
        import tempfile, hashlib, json
        from PIL import Image
        import area_value_reread
        words = self.table('84.6375m²', '24.223Om²', '108.9105m²', '56.9316m²', '165.8421m²')
        candidates = read_table(words)['correction_candidates']
        original = area_value_reread.review_batches
        self.addCleanup(setattr, area_value_reread, 'review_batches', original)
        with tempfile.TemporaryDirectory() as d:
            plan = Path(d) / 'plan.png'; Image.new('RGB', (300, 200), 'white').save(plan)
            ocr = {'plan_sha256': hashlib.sha256(plan.read_bytes()).hexdigest(), 'words': words}
            def fake(readings):
                def review(items, output, config, prompt, max_tokens=0, stage=None):
                    return [{**i, 'image': str(i['image']), 'classification': {'index': n, 'text': readings[i['candidate']]}} for n, i in enumerate(items)]
                return review
            order = [c['field'] for c in candidates]
            area_value_reread.review_batches = fake({order.index('exclusive'): '84.6875', order.index('common'): '24.2230'})
            path, report = area_value_reread.reread(plan, ocr, candidates, Path(d) / 'a', 'unused')
            self.assertEqual(report['result'], 'resolved'); self.assertEqual(report['field'], 'exclusive')
            fixed = read_table(json.loads(path.read_text())['words']); self.assertTrue(fixed['accepted']); self.assertEqual(fixed['values_m2']['exclusive'], 84.6875)
            area_value_reread.review_batches = fake({order.index('exclusive'): '84.6375', order.index('common'): '24.2230'})
            path, report = area_value_reread.reread(plan, ocr, candidates, Path(d) / 'b', 'unused')
            self.assertIsNone(path); self.assertEqual(report['result'], 'not-resolved')
