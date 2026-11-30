import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import roomtour
from generate_home import input_manifest_schema
from youtube_input import download_command, video_url, youtube_id


class RoomtourCLI(unittest.TestCase):
    def test_dash_id_and_urls_are_canonical_at_download(self):
        vid = '-abCD_12efG'
        address = 'https://www.youtube.com/watch?v=' + vid
        for value in (vid, address+'&t=20', 'https://youtu.be/'+vid, 'https://www.youtube.com/shorts/'+vid):
            self.assertEqual(youtube_id(value), vid)
            cmd = download_command(value, 720, Path('source.mp4'))
            self.assertEqual(cmd[-2:], ['--', address])
            self.assertIn('height<=720', cmd[cmd.index('-f')+1])
        args = roomtour.arguments(['build', '--plan', 'plan.png', '--video', vid, address,
                                   '--video='+vid, '--title', 'home', '--prepare-only'])
        self.assertEqual(args.video, [vid]*3)
        for value in ('https://example.org/'+vid, 'https://youtube.com.evil.invalid/watch?v='+vid, 'too-short'):
            with self.assertRaises(ValueError):
                video_url(value)

    def test_configuration_and_build_prefix(self):
        for opts in (['check'], ['build','--plan','a.png','--video','abcde012345','--title','one']):
            self.assertEqual(roomtour.arguments(opts).model_config, str(roomtour.ENV_FILE))
            args = roomtour.arguments(opts+['--model-config','explicit.env'])
            with patch.object(roomtour, 'batch_options', return_value=(['taskset','-c','2','nice','-n','5'], 2)):
                cmd = roomtour.build_command('manifest.json','output',args.model_config)
            self.assertEqual(cmd[:6], ['taskset','-c','2','nice','-n','5'])
            self.assertEqual(cmd[cmd.index('--model-config')+1], 'explicit.env')
            self.assertEqual(cmd[-2:], ['--gpu','2'])

    def test_missing_preflight_stops_build_before_preparation(self):
        with patch.object(roomtour, 'preflight', return_value={'passed': False, 'issues':['API']}) as check, \
             patch.object(roomtour, 'build') as build:
            self.assertNotEqual(roomtour.main(['build','--plan','a.png','--video','abcde012345',
                                               '--title','one','--model-config','explicit.env']), 0)
            check.assert_called_once_with('explicit.env')
            build.assert_not_called()

    def test_report_outcomes(self):
        cases = [({'status':'completed-needs-review'}, 0, ('완성',None)),
                 ({'status':'failed','input_triage':{'accepted':False},'error':'plan is ambiguous'},
                  1, ('입력 보류','plan is ambiguous')),
                 ({'status':'failed','error':'OCR worker failed'}, 1, ('실패','OCR worker failed'))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'report.json'
            for report, code, expected in cases:
                path.write_text(json.dumps(report))
                self.assertEqual(roomtour.outcome(roomtour.read_json(path), code), expected)

    def test_optional_source_keeps_other_schema_constraints(self):
        original = json.loads((ROOT/'configs/automation/input-manifest.schema.json').read_text())
        self.assertNotIn('plan_url', original['required'])
        self.assertEqual(input_manifest_schema(), original)

    def test_cost_excludes_concurrent_build_and_preserves_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp)/'usage.jsonl'
            rows = [{'run_id':'one','estimated_cost_usd':0.25},{'run_id':'other','estimated_cost_usd':8}]
            with patch.object(roomtour, 'usage_ledger', return_value=ledger):
                ledger.write_text('\n'.join(map(json.dumps, rows))+'\n')
                self.assertEqual(roomtour.run_cost('one'), 0.25)
                with ledger.open('a') as out:
                    out.write(json.dumps({'run_id':'one','estimated_cost_usd':None})+'\n')
                self.assertIsNone(roomtour.run_cost('one'))

    def test_retry_owns_only_its_reserved_input_folder(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            plan=Path(tmp)/'plan.png'
            Image.new('RGB',(10,10)).save(plan)
            args=roomtour.arguments(['build','--plan',str(plan),'--title','test','--video','abcde012345'])
            folder=Path(tmp)/'example-input'
            def failure(*args, stdout, **kwargs):
                stdout.write(b'ERROR: Video unavailable\n')
                return subprocess.CompletedProcess([],1)
            with patch.object(roomtour.subprocess,'run',side_effect=failure):
                for _ in range(2):
                    with self.assertRaisesRegex(ValueError, 'ERROR: Video unavailable'):
                        roomtour.prepare(args,folder,args.video)
                    self.assertFalse(folder.exists())
                folder.mkdir()
                (folder/'owner').touch()
                with self.assertRaises(FileExistsError):
                    roomtour.prepare(args,folder,args.video)
                self.assertTrue((folder/'owner').exists())

    def test_gpu_setup_existing_local_python_and_first_missing_folder(self):
        from roomtour_settings import GpuSettings
        from gpu_setup import gpu_environment, GPUFault
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'space'
            import shlex
            isolated=Path(tmp)/'python'
            isolated.write_text('#!/bin/sh\nexec '+shlex.quote(sys.executable)+' -I -S "$@"\n')
            isolated.chmod(0o700)
            cfg=GpuSettings('local', str(root), str(isolated), (0,), '', None)
            with patch('gpu_setup.load_gpu', return_value=cfg):
                with self.assertRaisesRegex(GPUFault, '^ROOMTOUR_GPU_ROOT$'):
                    gpu_environment()
                # An existing interpreter skips pip even when the base command is invalid.
                with self.assertRaisesRegex(GPUFault, '^torch$'):
                    gpu_environment('/does-not-exist')
                self.assertFalse((root/'gpu-install.log').exists())
                (root/'locks/setup.lock').unlink()
                (root/'locks').rmdir()
                with self.assertRaisesRegex(GPUFault,'^ROOMTOUR_GPU_ROOT/locks$'):
                    gpu_environment()

    def test_gpu_provision_installs_only_into_the_new_venv(self):
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location('gpu_side', ROOT/'deploy/gpu/environment.py')
        gpu_side = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gpu_side)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'workspace'
            target = root/'env/bin/python'
            calls = []
            def simulate(argv, **kwargs):
                calls.append(argv)
                if 'venv' in argv:
                    target.parent.mkdir()
                    target.touch()
                else:
                    self.assertEqual(argv[0], str(target))
                    self.assertEqual(Path(argv[-1]).read_text(), 'offline-fixture')
                return subprocess.CompletedProcess(argv, 0)
            cwd = Path.cwd()
            try:
                with patch.object(gpu_side.subprocess, 'run', side_effect=simulate):
                    self.assertEqual(gpu_side.provision(root, target, 'base-python', 'offline-fixture'), 'installed')
                    self.assertEqual(gpu_side.provision(root, target, 'base-python', 'offline-fixture'), 'existing interpreter')
            finally:
                os.chdir(cwd)
            self.assertEqual(len(calls), 2)
            self.assertTrue(all((root/d).is_dir() for d in gpu_side.FOLDERS))
