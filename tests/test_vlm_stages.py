import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import vlm_review as qr
import vlm_stages as stages
import vlm_usage


class StageModels(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = qr.Configuration('openai', 'original', 'https://example.test/v1', {}, ())

    def test_unstaged_evaluator_remains_explicit(self):
        chosen, tokens, metadata = stages.select(self.config, None, 5500, self.root / 'missing.json')
        self.assertIs(chosen, self.config); self.assertEqual((tokens, metadata), (5500, {}))

    def test_video_stages_share_selection_and_reasoning_has_output_budget(self):
        a, tokens, meta = stages.select(self.config, 'video_frames', 2600)
        b, other, _ = stages.select(self.config, 'video_sequence', 5500)
        self.assertEqual((a.model, a.reasoning_effort), (b.model, b.reasoning_effort))
        self.assertEqual((tokens, other), (25000, 25000))
        self.assertEqual(meta['model_stage'], 'video_frames'); self.assertEqual(len(meta['stage_config_sha256']), 64)
        self.assertEqual(self.config.model, 'original')

    def test_none_retains_token_limit_and_invalid_policy_fails_before_call(self):
        c, tokens, _ = stages.select(self.config, 'plan_labels', 2200)
        self.assertEqual((c.model, c.reasoning_effort, tokens), ('gpt-6.1-terra', 'none', 2200))
        with self.assertRaises(qr.SafeError):
            qr.review(self.config, 'question', [], [], 200, 'review-jpeg', stage='missing-stage')

    def test_default_card_explicit_card_and_disabled_diagnostic(self):
        with patch.object(qr, 'load_config', return_value=self.config) as load:
            self.assertEqual(stages.generator_card_config('main'), 'main')
            load.reset_mock()
            self.assertEqual(stages.generator_card_config('main', 'separate'), 'separate'); load.assert_not_called()
            self.assertIsNone(stages.generator_card_config('main', disabled=True)); load.assert_not_called()
            with self.assertRaises(ValueError): stages.generator_card_config('main', 'separate', True)
        with patch.object(qr, 'load_config', side_effect=qr.SafeError('Unsupported VLM provider')):
            with self.assertRaisesRegex(qr.SafeError, 'Unsupported VLM provider'): stages.generator_card_config('main')

    def test_actual_request_cache_and_ledger_use_stage_model(self):
        payloads = []
        def serve(req):
            payloads.append(json.loads(req.content))
            return httpx.Response(200, json={'status':'completed', 'output':[{'type':'message', 'content':[{'type':'output_text','text':'{"view":"집 안"}'}]}], 'usage':{'input_tokens':100,'output_tokens':20}})
        with patch.object(vlm_usage, 'usage_ledger', return_value=self.root / 'ledger.jsonl'), httpx.Client(transport=httpx.MockTransport(serve)) as client:
            args = (self.config, 'unchanged question', [{'sent_sha256':'a' * 64}], ['same pixels'], 200, 'review-jpeg')
            first = qr.review(*args, cache=self.root/'cache', client=client, stage='window_scene')
            second = qr.review(*args, cache=self.root/'cache', client=client, stage='window_scene')
        self.assertEqual(first['status'], 'complete'); self.assertEqual(second['cache'], 'hit')
        self.assertEqual(len(payloads), 1); self.assertEqual(payloads[0]['model'], 'gpt-6.1-sol')
        self.assertEqual(payloads[0]['reasoning']['effort'], 'high'); self.assertEqual(payloads[0]['max_output_tokens'], 25000)
        self.assertEqual(payloads[0]['input'][0]['content'][0]['text'], 'unchanged question')
        rows = [json.loads(line) for line in (self.root/'ledger.jsonl').read_text().splitlines()]
        self.assertTrue(all(r['model_stage']=='window_scene' for r in rows)); self.assertEqual(rows[1]['estimated_cost_usd'], 0)

    def test_local_wrapper_cache_separates_sources(self):
        source = self.root/'image'; source.write_bytes(b'first')
        out = self.root/'reads'
        with patch.object(qr, 'load_config', return_value=self.config):
            a = stages.scoped_output(out, 'unused', 'window_scene', [source])
            source.write_bytes(b'second')
            b = stages.scoped_output(out, 'unused', 'window_scene', [source])
        self.assertNotEqual(a, b)
        with patch.object(qr, 'load_config', side_effect=qr.SafeError('Unsupported VLM provider')):
            with self.assertRaisesRegex(qr.SafeError, 'Unsupported VLM provider'): stages.scoped_output(out, 'unused', 'window_scene', [source])


if __name__ == '__main__': unittest.main()
