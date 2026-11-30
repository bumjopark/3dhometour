import argparse
import ast
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import vlm_review
import vlm_stages
import vlm_usage
from roomtour_settings import ENV_FILE, usage_ledger


class DeploymentSettings(unittest.TestCase):
    def test_file_and_environment_model_settings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            path = Path(tmp) / 'settings'
            with self.assertRaisesRegex(vlm_review.SafeError, 'OPENAI_API_KEY'):
                vlm_review.load_config(path)
            with patch.dict(os.environ, OPENAI_API_KEY='test-credential'):
                config = vlm_review.load_config(path)
                self.assertEqual((config.base, config.budget), ('https://api.openai.com/v1', 20))
            path.write_text('OPENAI_API_KEY=file-only\nROOMTOUR_MONTHLY_BUDGET_USD=9\n')
            with patch.dict(os.environ, OPENAI_API_KEY='override-only', ROOMTOUR_OPENAI_BASE_URL='https://endpoint.invalid/v1'):
                config = vlm_review.load_config(path)
                self.assertEqual((config.secrets, config.base, config.budget),
                                 (('override-only',), 'https://endpoint.invalid/v1', 9))
                self.assertNotIn('override-only', repr(config))
            with patch.dict(os.environ, ROOMTOUR_OPENAI_BASE_URL='https://[file-only]'):
                with self.assertRaises(vlm_review.SafeError) as error:
                    vlm_review.load_config(path)
                self.assertNotIn('file-only', str(error.exception))
            path.write_text('VLM_PROVIDER=openai\nVLM_BASE_URL=https://legacy.invalid/v1\nVLM_API_KEY="legacy token" # comment\n')
            with patch.dict(os.environ, OPENAI_API_KEY='override-only', ROOMTOUR_MONTHLY_BUDGET_USD='9'):
                config = vlm_review.load_config(path)
                self.assertEqual((config.secrets, config.budget), (('legacy token',), 180))

    def test_missing_key_cli_exits_before_input_or_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = [sys.executable, 'scripts/vlm_review.py', '--config-file', str(Path(tmp)/'absent'),
                   '--image', 'unused', '--prompt-file', 'unused', '--output', 'work/unused-key-check']
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                    env={**os.environ, 'OPENAI_API_KEY': ''})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing OPENAI_API_KEY', result.stderr)

    def test_ledger_is_resolved_at_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / '.env'
            self.assertEqual(usage_ledger(path, {}), root/'work/vlm-usage.jsonl')
            path.write_text('ROOMTOUR_WORK_DIR=other\n')
            self.assertEqual(usage_ledger(path, {}), root/'other/vlm-usage.jsonl')
            self.assertEqual(usage_ledger(path, {'ROOMTOUR_USAGE_LEDGER': 'records/history'}), root/'records/history')

    def test_price_table_defines_the_stage_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            book, policy = Path(tmp)/'book.json', Path(tmp)/'stages.json'
            model = 'fixture-model-2030-01-01'
            policy.write_text(json.dumps({'stages': {'example': {'model': model, 'reasoning_effort': 'low'}},
                                          'reasoning_max_output_tokens': 1000}))
            cfg = vlm_review.Configuration('openai', '', '', {}, ())
            with patch.object(vlm_usage, 'PRICING', book):
                book.write_text('{"models": {}}')
                with self.assertRaisesRegex(ValueError, 'Unsupported stage model'):
                    vlm_stages.select(cfg, 'example', 100, policy)
                book.write_text(json.dumps({'models': {model: {}}}))
                selected, _, _ = vlm_stages.select(cfg, 'example', 100, policy)
                self.assertEqual(selected.model, model)
                self.assertEqual(vlm_usage.rates(model), {})

    def test_all_parser_defaults_flow_into_child_command_arguments(self):
        scripts = ('auto_evidence', 'auto_video_sequence', 'auto_window_view', 'build_home_full',
                   'generate_home', 'neighbor_room_type', 'plan_evidence', 'refine_plan_text',
                   'room_inventory', 'run_full_auto_batch', 'window_view_type')
        class ParserSeen(Exception):
            pass
        parsed = {}
        def capture(parser):
            cli = []
            for action in parser._actions:
                if action.required:
                    if action.option_strings:
                        cli.append(action.option_strings[0])
                    cli.append(next(iter(action.choices)) if action.choices else '1')
            parsed[name], unknown = parser.parse_known_args(cli)
            self.assertFalse(unknown)
            self.assertEqual(parsed[name].model_config, str(ENV_FILE))
            raise ParserSeen
        for name in scripts:
            with self.subTest(name=name), patch.object(argparse.ArgumentParser, 'parse_args', capture), self.assertRaises(ParserSeen):
                runpy.run_path(str(ROOT/'scripts'/f'{name}.py'), run_name='__main__')

        # Evaluate the actual flag/argument pairs, including branches outside fixtures-only replay.
        checked = set()
        for name in (*scripts, 'auto_video_pipeline'):
            args = parsed.get(name, parsed['generate_home'])
            tree = ast.parse((ROOT/'scripts'/f'{name}.py').read_text())
            for cmd in (n for n in ast.walk(tree) if isinstance(n, ast.List)):
                for flag, value in zip(cmd.elts, cmd.elts[1:]):
                    if isinstance(flag, ast.Constant) and flag.value in ('--model-config', '--config-file'):
                        pair = ast.Expression(ast.copy_location(ast.List([flag, value], ast.Load()), cmd))
                        argv = eval(compile(pair, '<command arguments>', 'eval'),
                                    {'__builtins__': {}, 'args': args, 'a': args,
                                     'model_config': args.model_config, 'config': args.model_config})
                        self.assertEqual(argv[1], str(ENV_FILE), (name, cmd.lineno))
                        checked.add((name, cmd.lineno, flag.col_offset))
        self.assertGreaterEqual(len(checked), 8)
        self.assertTrue(any(n == 'auto_video_pipeline' for n, _, _ in checked))

    def test_full_build_reaches_both_children_using_default_path(self):
        import build_home_full
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)/'build'
            cli = ['build_home_full.py', '--manifest', 'example.json', '--output', str(output)]
            def child(argv, **kwargs):
                if 'scripts/generate_home.py' in argv:
                    output.mkdir()
                    (output/'report.json').write_text('{"status":"completed-needs-review"}')
                return subprocess.CompletedProcess(argv, 0)
            with patch.object(sys, 'argv', cli), patch.object(subprocess, 'run', side_effect=child) as calls:
                self.assertEqual(build_home_full.main(), 0)
            self.assertEqual(len(calls.call_args_list), 2)
            for call in calls.call_args_list:
                argv = call.args[0]
                self.assertEqual(argv[argv.index('--model-config')+1], str(ENV_FILE))
