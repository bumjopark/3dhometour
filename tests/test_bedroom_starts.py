import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from bedroom_starts import bake, changes


class BedroomStartsTest(unittest.TestCase):
    def setUp(self):
        self.home = {'id': 'example', 'rooms': [
            {'id': 'bedroom1', 'name': '침실1', 'autoKind': 'bedroom', 'spawn': [1, 2], 'yaw': 0},
            {'id': 'living1', 'name': '거실', 'autoKind': 'living', 'spawn': [3, 4], 'yaw': 0}],
            'start': {'x': 3, 'z': 4}, 'furnishings': [{'kind': 'bed', 'x': 1}]}

    def test_rejects_unrelated_changes_even_when_bedroom_pose_is_valid(self):
        for mutate in [lambda h: h['start'].update(x=8),
                       lambda h: h['furnishings'][0].update(x=8),
                       lambda h: h['rooms'][1].update(pitch=-.08),
                       lambda h: h['rooms'][0].update(name='다른 이름'),
                       lambda h: h['rooms'].reverse()]:
            with self.subTest(mutate=mutate):
                after = copy.deepcopy(self.home)
                after['rooms'][0].update(spawn=[2, 1], yaw=1, pitch=-.08)
                mutate(after)
                with self.assertRaisesRegex(ValueError, 'outside bedroom'):
                    changes(self.home, after)

    def test_records_only_allowed_pose_fields_and_added_pitch(self):
        after = copy.deepcopy(self.home)
        after['rooms'][0].update(spawn=[2, 1], yaw=1, pitch=-.08)
        self.assertEqual(changes(self.home, self.home), [])
        row = changes(self.home, after)[0]
        self.assertEqual(row['fields'], ['spawn', 'yaw', 'pitch'])
        self.assertEqual((row['room'], row['button']), ('bedroom1', '침실1'))
        self.assertNotIn('pitch', row['before'])

    def test_real_stage_records_every_bedroom_and_preserves_the_rest(self):
        source = ROOT / 'viewer/public/homes/cheongjugreenity84a-full-auto-v4.json'
        called = []
        def command(stage, argv):
            called.append(stage)
            subprocess.run([str(v) for v in argv], cwd=ROOT, check=True, capture_output=True)
        with tempfile.TemporaryDirectory() as tmp:
            home, report = bake(source, Path(tmp) / 'doorway', command)
        self.assertEqual(called, ['doorway-starts'])
        self.assertTrue(report['only_bedroom_pose_changed'])
        self.assertEqual(len(report['rooms']), 3)
        self.assertEqual({r['room'] for r in report['rooms']},
                         {r['id'] for r in home['rooms'] if r.get('autoKind') == 'bedroom'})
        changes(json.loads(source.read_text()), home)
