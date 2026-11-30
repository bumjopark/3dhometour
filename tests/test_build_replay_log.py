import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_replay_log as replay  # noqa: E402


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False))


class BuildReplayLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name); self.run = d / 'run'; self.plan = d / 'plan.png'
        Image.new('RGB', (800, 600), 'white').save(self.plan)
        room = {'id': 'living1', 'name': '거실', 'autoKind': 'living', 'bounds': [0, 0, 4, 3]}
        floor = {'minX': 0, 'minZ': 0, 'maxX': 4, 'maxZ': 3, 'y': 0}
        home = {'rooms': [room], 'walls': [{'from': [0, 0], 'to': [4, 0], 'thickness': .2, 'height': 2.3}], 'floor': floor}
        write(self.run / 'report.json', {'status': 'completed-needs-review', 'started_at': '2026-11-06T05:10:08+00:00', 'wall_seconds': 100.0,
            'manifest': '/mnt/sample/private/manifest.json',
            'stages': [{'stage': 'ocr-wait', 'wall_seconds': 20}, {'stage': 'plan-label-review', 'wall_seconds': 5},
                       {'stage': 'room-and-wall-proposals', 'wall_seconds': 2}, {'stage': 'card-reread-pass2-room-and-wall-proposals', 'wall_seconds': 1},
                       {'stage': 'video-classification', 'wall_seconds': 60}, {'stage': 'photo-faces', 'wall_seconds': None}],
            'draft_screening': {'passed': False, 'errors': [{'type': 'fixture-room'}, {'type': 'fixture-room'}]}})
        write(self.run / 'plan/plan-audit.json', {'originPixel': [300, 200], 'scale': {'meters_per_pixel_axes': [.02, .02],
            'selected': {'text': '3500', 'axis': 0, 'pixelFrom': 320, 'pixelTo': 495, 'center': [400, 190], 'metersPerPixel': .02}},
            'region_selection': {'selected': {'box': [300, 200, 500, 350]}}, 'footprintPixels': [[300, 200], [500, 200], [500, 350], [300, 350]]})
        write(self.run / 'plan/home.json', home)
        write(self.run / 'furnished/home.json', {'furnishings': [{'id': 'f1', 'kind': 'sofa', 'x': 1, 'z': 1, 'rotation': 0, 'room': 'living1'},
                                                                 {'id': 'f2', 'kind': 'basin', 'x': 2, 'z': 2, 'rotation': 0, 'room': 'living1'}]})
        write(self.run / 'home.json', {**home, 'openings': [{'from': [1, 3], 'to': [2, 3]}], 'videos': [{'id': 'video1'}],
            'meshInterior': {'fixtures': [{'type': 'window', 'position': [2, 1.4, 0], 'size': [1.5, 1.6, .08], 'rotationY': 0}, {'type': 'door'}]},
            'furnishings': [{'id': 'f1', 'kind': 'sofa', 'x': 1, 'z': 1, 'rotation': 0}, {'id': 'f3', 'kind': 'toilet', 'x': 3, 'z': 2, 'rotation': 1.5708}],
            'roomVideo': [{'room': 'living1', 'startSeconds': 10, 'endSeconds': 18}]})
        write(self.run / 'navigation.json', {'passed': True, 'rooms': [{'id': 'living1', 'reachable': True}],
            'walks': [{'room': 'living1', 'path': [{'x': 0.5, 'z': 0.5}, {'x': 3, 'z': 0.5}]}, {'room': 'x', 'path': [{'x': 1, 'z': 1}]}]})
        write(self.run / 'ocr-result/ocr.json', {'words': [
            {'text': '거실', 'polygon': [[380, 250], [420, 250], [420, 270], [380, 270]]},
            {'text': '전용면적', 'polygon': [[10, 5], [60, 5], [60, 20], [10, 20]]}]})
        write(self.run / 'video-classification/report.json', {'samples': [1, 2, 3]})
        write(self.run / 'video-classification/batch-1/review.json', {})
        self.published = d / 'pub.json'; write(self.published, {'id': 'demo84a-auto-v1', 'title': '데모 84A · 자동 생성'})

    def tearDown(self):
        self.tmp.cleanup()

    def test_unfinished_room_events_are_prefix_of_export(self):
        from live_build import snapshot

        full = replay.read(self.run / 'report.json')
        full['stages'].append({'stage': 'entrance-strips', 'returncode': 0})
        write(self.run / 'report.json', full)
        expected, _ = replay.export(self.run, self.published, self.plan)
        before = dict(full, stages=full['stages'][:-1])
        self.assertEqual(snapshot(self.run, self.plan, report=before)['stages'], [])
        partial = snapshot(self.run, self.plan)['stages']
        self.assertEqual([r['id'] for r in partial], ['read', 'outline', 'rooms'])
        self.assertEqual(partial, expected['stages'][:len(partial)])

    def test_printed_name_bath_kinds_are_marked(self):
        report = json.loads((self.run / 'report.json').read_text())
        report['bath_kind_names'] = {'status': 'decided', 'entries': [{'name': '욕실1', 'water_kind': 'bathtub'}, {'name': '욕실2', 'water_kind': 'shower'}]}
        write(self.run / 'report.json', report)
        log, _ = replay.export(self.run, self.published, self.plan)
        self.assertEqual({s['id']: s for s in log['stages']}['fixtures']['bathKinds'], 'printed-names')

    def test_window_view_stages_carry_search_reuse_and_the_inside_check(self):
        stages = []
        write(self.run / 'window-view/report.json', {'outcome': 'fallback', 'reason': 'no living-room frame was read as taken from inside a home', 'disclosure': 'x', 'stages': [
            {'stage': 'search', 'wall_seconds': 0.0, 'reused': 'earlier/selection.json', 'chosen': ['a', 'b']}, {'stage': 'download', 'wall_seconds': 0.1, 'downloaded': ['a', 'b']},
            {'stage': 'scan', 'wall_seconds': 10, 'frames_scanned': 100, 'decode_defects': []}, {'stage': 'frames', 'wall_seconds': 0, 'passing': 3, 'picked': 3},
            {'stage': 'neighbors', 'wall_seconds': 5}, {'stage': 'room', 'wall_seconds': 2, 'qwen': 9, 'living_frames': 2}, {'stage': 'view', 'wall_seconds': 1, 'qwen': 2, 'inside': False}]})
        out = replay.window_view_stages(self.run, stages)
        rows = {r['id']: r for r in stages}
        self.assertTrue(rows['ext-search']['reused'])
        self.assertEqual((rows['ext-room']['viewQwen'], rows['ext-room']['inside'], rows['ext-room']['seconds']), (2, False, 8))
        self.assertTrue(rows['ext-room']['fallback']); self.assertEqual(out['outcome'], 'fallback')

    def test_export_keeps_only_listed_values_in_world_metres(self):
        log, crop = replay.export(self.run, self.published, self.plan)
        text = json.dumps(log, ensure_ascii=False)
        self.assertNotIn('/mnt/sample', text); self.assertNotIn('manifest', text)
        stages = {s['id']: s for s in log['stages']}
        self.assertEqual([s['id'] for s in log['stages']], [s[0] for s in replay.STAGES])
        self.assertEqual(stages['read']['seconds'], 25)
        self.assertEqual(stages['rooms']['seconds'], 3)  # the second plan pass counts in the same stage
        self.assertEqual(stages['video']['seconds'], 60)
        self.assertEqual(stages['read']['words'], [{'t': '거실', 'b': [1.6, 1.0, 2.4, 1.4]}])  # the heading outside the crop is left out
        self.assertEqual(stages['outline']['dimension'], {'text': '3500', 'a': [0.4, -0.2], 'b': [3.9, -0.2], 'meters': 3.5})
        self.assertEqual([i['id'] for i in stages['fixtures']['items']], ['f3'])
        self.assertEqual(stages['fixtures']['removed'], ['f2'])
        self.assertNotIn('bathKinds', stages['fixtures'])  # no printed-name decision in this run
        self.assertEqual(len(stages['openings']['windows']), 1)
        self.assertEqual(stages['video']['clips'], [{'room': 'living1', 'name': '거실', 'seconds': 8.0}])
        self.assertEqual((stages['video']['samples'], stages['video']['qwen']), (3, 1))
        self.assertEqual(len(stages['walk']['walks']), 1)  # a one-point route is not drawn
        self.assertEqual(stages['check'], {**stages['check'], 'passed': False, 'issues': {'fixture-room': 2}})
        self.assertEqual(log['plan']['image'], './replay/demo84a-auto-v1-plan.webp')
        self.assertEqual(crop.size, (400, 350))  # figure box plus the 100 px margin, clipped to the image

    def test_forbidden_text_stops_the_export(self):
        ocr = json.loads((self.run / 'ocr-result/ocr.json').read_text())
        for path in (Path('/mnt/sample/record'), Path('/home') / 'sample' / 'record'):
            with self.subTest(path=path):
                ocr['words'][0]['text'] = str(path)
                (self.run / 'ocr-result/ocr.json').write_text(json.dumps(ocr))
                with self.assertRaises(SystemExit):
                    replay.export(self.run, self.published, self.plan)

    def test_unfinished_run_is_refused(self):
        report = json.loads((self.run / 'report.json').read_text()); report['status'] = 'failed'
        (self.run / 'report.json').write_text(json.dumps(report))
        with self.assertRaises(SystemExit):
            replay.export(self.run, self.published, self.plan)


if __name__ == '__main__':
    unittest.main()
