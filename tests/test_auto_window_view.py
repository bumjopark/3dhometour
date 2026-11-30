import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import auto_window_view as wv  # noqa: E402

SELECTION = json.loads((ROOT / 'configs/automation/auto-window-view.json').read_text())['sources']['search']['selection']


class AutoWindowViewTest(unittest.TestCase):
    def test_window_stage_configuration_files_match_their_pins(self):
        rule = json.loads(wv.RULE.read_bytes())
        with self.subTest(file='adoption policy'):
            policy = rule['adoption']
            self.assertEqual(wv.sha(ROOT / policy['policy']), policy['policy_sha256'])
        room_rule = ROOT / rule['room']['rule'].split(' ')[0]
        for path in (room_rule, wv.VIEW_RULE):
            with self.subTest(file=path.name):
                self.assertTrue(path.is_file(), path.name)
                prompt = json.loads(path.read_bytes())['qwen_prompt']
                self.assertEqual(wv.sha(ROOT / prompt['path']), prompt['sha256'])

    def test_complex_name_comes_from_the_title(self):
        self.assertEqual(wv.complex_name('가상마을 솔빛뜰 늘푸른84A · 사람 손 없는 자동 완성 (비교)'), '가상마을 솔빛뜰 늘푸른')
        self.assertEqual(wv.complex_name('철산자이 더 헤리티지 84A · 자동 생성'), '철산자이 더 헤리티지')

    def test_name_match_needs_the_full_name_or_two_words(self):
        name = '가상마을 솔빛뜰 늘푸른'
        self.assertTrue(wv.name_match(name, '설명: 가상마을솔빛뜰늘푸른 입주'))
        self.assertTrue(wv.name_match(name, '솔빛뜰 늘푸른 사전점검'))
        self.assertFalse(wv.name_match(name, '늘푸른 다른 단지'))

    def test_selection_follows_the_frozen_rule(self):
        name = '가상마을 솔빛뜰 늘푸른'
        entries = [
            {'id': 'own', 'title': '가상마을 솔빛뜰 늘푸른 84', 'duration': 300, '_rank': 1, 'query_index': 1},
            {'id': 'ad', 'title': '가상마을 솔빛뜰 늘푸른 모델하우스', 'duration': 300, '_rank': 2, 'query_index': 1},
            {'id': 'short', 'title': '가상마을 솔빛뜰 늘푸른', 'duration': 30, '_rank': 3, 'query_index': 1},
            {'id': 'other', 'title': '다른 아파트 사전점검', 'duration': 300, '_rank': 4, 'query_index': 1},
            {'id': 'b', 'title': '솔빛뜰 늘푸른 입주', 'duration': 500, '_rank': 5, 'query_index': 1},
            {'id': 'a84', 'title': '솔빛뜰 늘푸른 84 사전점검', 'duration': 500, '_rank': 6, 'query_index': 2},
            {'id': 'desc', 'title': '거실폭 근황', 'description': '가상마을 솔빛뜰 늘푸른 입주예정', 'duration': 1266, '_rank': 7, 'query_index': 1},
            {'id': 'extra', 'title': '솔빛뜰 늘푸른 집들이', 'duration': 400, '_rank': 8, 'query_index': 3},
        ]
        chosen, rows = wv.select_videos(entries, name, {'own'}, SELECTION)
        self.assertEqual([c['id'] for c in chosen], ['a84', 'b', 'desc'])  # 84 first, then query order and rank; at most 3
        reasons = {r['id']: r['rejected'] for r in rows}
        self.assertEqual(reasons['own'], 'already an input video')
        self.assertEqual(reasons['ad'], 'excluded title word')
        self.assertEqual(reasons['short'], 'duration outside 60-2400 s')
        self.assertEqual(reasons['other'], 'complex not named in title or description')


if __name__ == '__main__':
    unittest.main()


class InsideViewChoiceTest(unittest.TestCase):
    """WO-163: the first living-room frame read as taken from inside a home is chosen, in WO-143 order."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory(); out = Path(self.tmp.name) / 'window-view'
        folder = out / 'neighbor-scan/result/analysis'; folder.mkdir(parents=True)
        saved = [{'seconds': s, 'frame': f'v/frame-{s:06d}.jpg'} for s in (10, 20, 30)]
        (folder / 'report.json').write_text(json.dumps({'videos': [{'youtubeId': 'vid', 'saved': saved}]}))
        self.out = out
        self.reading = {'frames': [{'youtubeId': 'vid', 'seconds': 10.0, 'living': True}, {'youtubeId': 'vid', 'seconds': 20.0, 'living': False},
                                   {'youtubeId': 'vid', 'seconds': 30.0, 'living': True}]}

    def tearDown(self):
        self.tmp.cleanup()

    def choose(self, answers):
        import window_view_type
        calls = []
        def fake(image, dest, config, rule):
            calls.append(Path(image).name); return {'view': answers[Path(image).name]}, 1, 'record'
        original = window_view_type.read_view; window_view_type.read_view = fake
        try: chosen, views = wv.choose_inside(self.reading, self.out, 'config', dest=self.out.parent / 'reads')
        finally: window_view_type.read_view = original
        return chosen, views, calls

    def test_a_drone_frame_is_skipped_for_the_next_living_frame(self):
        chosen, views, calls = self.choose({'frame-000010.jpg': '바깥', 'frame-000030.jpg': '집 안'})
        self.assertEqual(chosen, {'youtubeId': 'vid', 'seconds': 30.0})
        self.assertEqual(calls, ['frame-000010.jpg', 'frame-000030.jpg'])  # the non-living frame is never read

    def test_no_inside_frame_means_no_photo(self):
        chosen, views, _ = self.choose({'frame-000010.jpg': '바깥', 'frame-000030.jpg': '모름'})
        self.assertIsNone(chosen); self.assertEqual(len(views), 2)
        self.assertTrue((self.out.parent / 'reads/view-type.json').exists())
