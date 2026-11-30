import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import vlm_input_card as card
from vlm_review import Configuration

class InputCardTest(unittest.TestCase):
    def test_existing_manifest_never_loads_credentials_or_calls_model(self):
        with patch.object(card.qr,'load_config') as load:
            for meta in ({'room_names':['거실']},{'bathrooms':[]},{'room_names':[]}):
                result,audit=card.write_card(meta,'unused','unused')
                self.assertIsNone(result);self.assertEqual(audit['source'],'manifest')
            load.assert_not_called()

    def test_only_valid_names_and_bath_readings_are_retained(self):
        value={'room_names':['욕실','욕실'], 'bathrooms':[{'name':'욕실','water_kind':'unknown','x':99}], 'walls':[[1,2]]}
        r=card.parse({'status':'complete','response':json.dumps(value)})
        self.assertEqual(r,{'room_names':['욕실','욕실'],'bathrooms':[{'name':'욕실','water_kind':'unknown'}]})
        for answer in ('not json','[]','{"room_names":[]}','{"room_names":[3]}'):
            self.assertIsNone(card.parse({'status':'complete','response':answer}))
        self.assertIsNone(card.parse({'status':'incomplete','response':json.dumps(value)}))

    def test_invalid_cached_answer_retries_once_without_cache_native_image_unchanged(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(dir=card.ROOT/'data') as tmp:
            source=Path(tmp)/'source.png';Image.new('RGB',(1800,900),'white').save(source)
            valid={'status':'complete','response':json.dumps({'room_names':['거실'],'bathrooms':[]})}
            config=Configuration('openai','test-model','unused',{},())
            with patch.object(card.qr,'load_config',return_value=config),patch.object(card.qr,'review',side_effect=[{'status':'complete','response':'bad'},valid]) as review:
                result,audit=card.write_card({'plan':str(source)},'unused',(Path(tmp)/'out').relative_to(card.ROOT),cache='old-cache')
            self.assertEqual(review.call_count,2);self.assertEqual(review.call_args_list[0].kwargs['cache'],'old-cache')
            self.assertIsNone(review.call_args_list[1].kwargs['cache'])
            expected = json.loads((card.ROOT / 'configs/automation/vlm-stages.json').read_text())['stages']['input_card']
            for call in review.call_args_list:
                self.assertEqual(call.kwargs['stage'], 'input_card')
                self.assertEqual(call.args[0].model, expected['model'])
                self.assertEqual(call.args[0].reasoning_effort, expected['reasoning_effort'])
                self.assertEqual(call.args[4:6], (25000, 'native-png'))
                self.assertEqual(tuple(call.args[2][0]['sent_dimensions']),(1800,900))
                self.assertEqual(call.args[1],(card.ROOT/'configs/evaluation/vlm-card-writer-question.txt').read_text())
            self.assertEqual(result['room_names'],['거실']);self.assertEqual(audit['source'],'vlm-card')

    def test_two_invalid_answers_preserved_then_no_card(self):
        from PIL import Image
        with tempfile.TemporaryDirectory(dir=card.ROOT/'data') as tmp:
            source=Path(tmp)/'source.png';Image.new('RGB',(10,10)).save(source)
            with patch.object(card.qr,'load_config',return_value=Configuration('openai','test','unused',{},())),patch.object(card.qr,'review',return_value={'status':'complete','response':'{"room_names":[]}'}) as review:
                result,audit=card.write_card({'plan':str(source)},'unused',Path(tmp)/'out')
            self.assertIsNone(result);self.assertEqual(review.call_count,2);self.assertEqual(audit['source'],'no-card-fallback')
            self.assertEqual(len(list((Path(tmp)/'out').glob('answer-*.json'))),2)
