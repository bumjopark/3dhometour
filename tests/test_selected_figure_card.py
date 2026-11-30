import argparse,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import selected_figure_card as sf
import vlm_input_card as vc
from vlm_review import Configuration


class SelectedFigureCardTest(unittest.TestCase):
    def fixture(self,root,box=None):
        image=root/'sheet.png';im=Image.new('RGB',(120,80))
        im.putpixel((40,20),(120,45,90));im.save(image)
        evidence=root/'evidence.json';sf.save(evidence,{'source_plan_sha256':sf.sha(image),'selected':{'box':box or [20,10,100,60]}})
        return image,evidence

    def test_native_crop_and_full_sheet_skip(self):
        with tempfile.TemporaryDirectory(dir=sf.ROOT/'data') as tmp:
            root=Path(tmp);image,evidence=self.fixture(root)
            crop,info=sf.crop_selected(image,image,evidence,root/'crop')
            with Image.open(image) as source,Image.open(crop) as actual:
                self.assertEqual(actual.size,(80,50));self.assertEqual(actual.tobytes(),source.crop((20,10,100,60)).tobytes())
            self.assertTrue(Path(info['overlay']).is_file())
            sf.save(evidence,{'source_plan_sha256':sf.sha(image),'selected':{'box':[0,0,120,80]}})
            audit={'source':'no-card-fallback','attempts':[{'valid':False}]*2,'question_count':2}
            with patch.object(sf,'write_card') as ask:
                result,report=sf.retry_selected({'plan':str(image)},'unused',audit,image,image,evidence,root/'skip')
            self.assertIsNone(result);ask.assert_not_called();self.assertEqual(report['selected_figure_retry']['reason'],'selected-figure-is-full-sheet')

    def test_valid_full_sheet_or_insufficient_failures_never_trigger(self):
        with patch.object(sf,'crop_selected') as crop:
            for audit in ({'source':'vlm-card'}, {'source':'no-card-fallback','attempts':[{'valid':False}]},
                          {'source':'no-card-fallback','attempts':[{'valid':False},{'valid':True}]}):
                result,_=sf.retry_selected({},'unused',audit,'missing','missing','missing','unused')
                self.assertIsNone(result)
            crop.assert_not_called()

    def test_two_failed_original_questions_then_one_native_fresh_crop_question(self):
        with tempfile.TemporaryDirectory(dir=sf.ROOT/'data') as tmp:
            root=Path(tmp);image,evidence=self.fixture(root)
            valid={'status':'complete','response':json.dumps({'room_names':['거실'],'bathrooms':[]})}
            audit={'source':'no-card-fallback','attempts':[{'valid':False}]*2,'question_count':2}
            with patch.object(vc.qr,'load_config',return_value=Configuration('openai','test','unused',{},())),patch.object(vc.qr,'review',return_value=valid) as ask:
                card,report=sf.retry_selected({'plan':str(image)},'unused',audit,image,image,evidence,root/'retry')
            self.assertEqual(ask.call_count,1);self.assertIsNone(ask.call_args.kwargs['cache'])
            self.assertEqual(ask.call_args.args[1],(sf.ROOT/'configs/evaluation/vlm-card-writer-question.txt').read_text())
            expected = json.loads((sf.ROOT / 'configs/automation/vlm-stages.json').read_text())['stages']['input_card']
            self.assertEqual(ask.call_args.kwargs['stage'], 'input_card')
            self.assertEqual(ask.call_args.args[0].model, expected['model'])
            self.assertEqual(ask.call_args.args[0].reasoning_effort, expected['reasoning_effort'])
            self.assertEqual(ask.call_args.args[4:6], (25000, 'native-png'))
            self.assertEqual(card['question_count'],3);self.assertEqual(report['question_count'],3)
            self.assertEqual(card['image_source'],'selected-figure');self.assertEqual(card['source_box'],[20,10,100,60])
            self.assertTrue(sf.selection_matches(report,[20,10,100,60]));self.assertFalse(sf.selection_matches(report,[21,10,100,60]))

    def test_reject_wrong_source_or_coordinate_system_without_question(self):
        with tempfile.TemporaryDirectory(dir=sf.ROOT/'data') as tmp:
            root=Path(tmp);image,evidence=self.fixture(root);other=root/'other.png';Image.new('RGB',(120,80),'white').save(other)
            with self.assertRaisesRegex(ValueError,'coordinate system'):sf.crop_selected(other,image,evidence,root/'bad')
            with self.assertRaisesRegex(ValueError,'source hash'):sf.crop_selected(image,other,evidence,root/'bad2')

    def test_final_selection_change_preserves_failed_run_and_replays_without_card(self):
        with tempfile.TemporaryDirectory(dir=sf.ROOT/'data') as tmp:
            root=Path(tmp);out=root/'run';out.mkdir();raw=out/'raw.json';raw.write_text('original OCR')
            sf.save(out/'auto-card.json',{'status':'accepted','room_names':['wrong figure']})
            manifest=root/'manifest.json';manifest.write_text('{}')
            args=argparse.Namespace(output=out,manifest=manifest,card_model_config='unused',card_selected_figure_control=True)
            error=sf.SelectedFigureChanged('plan-audit differs',{'image_source':'selected-figure','source_box':[1,2,3,4],'question_count':3,'crop_path':str(out/'crop.png')},raw,manifest)
            calls=[]
            def normal(replay):
                calls.append(replay);self.assertIsNone(replay.card_model_config);self.assertFalse(replay.card_selected_figure_control)
                self.assertTrue(replay.no_model_card)
                self.assertEqual(replay.ocr_cache.read_text(),'original OCR')
                replay.output.mkdir();sf.save(replay.output/'report.json',{'status':'fixtures-only-completed'})
                sf.save(replay.output/'home.json',{'rooms':['normal-no-card']})
            sf.replay_without_card(args,error,normal)
            self.assertEqual(len(calls),1);self.assertTrue((root/'run-selected-card-rejected/auto-card.json').is_file())
            report=json.loads((out/'report.json').read_text());self.assertTrue(report['input_card']['discarded'])
            self.assertEqual(json.loads((out/'auto-card.json').read_text())['room_names'],[])
            self.assertIn('run-selected-card-rejected',report['input_card']['crop_path'])

    def test_crop_errors_continue_without_a_card_or_question(self):
        with tempfile.TemporaryDirectory(dir=sf.ROOT/'data') as tmp:
            root=Path(tmp);image,evidence=self.fixture(root)
            audit={'source':'no-card-fallback','attempts':[{'valid':False}]*2,'question_count':2}
            for error in [ValueError('source hash mismatch'),KeyError('selected'),TypeError('invalid box'),OSError('crop unavailable')]:
                with patch.object(sf,'crop_selected',side_effect=error),patch.object(sf,'write_card') as ask:
                    card,report=sf.retry_selected({},'unused',audit,image,image,evidence,root/'retry')
                self.assertIsNone(card);ask.assert_not_called()
                self.assertEqual(report['source'],'no-card-fallback')
                self.assertEqual(report['question_count'],2)
                self.assertEqual(report['selected_figure_retry']['reason'],'crop-failed-no-card')
                self.assertEqual(report['selected_figure_retry']['error_type'],type(error).__name__)

    def test_existing_retry_directory_is_preserved_without_a_question(self):
        with tempfile.TemporaryDirectory(dir=sf.ROOT/'data') as tmp:
            root=Path(tmp);image,evidence=self.fixture(root);out=root/'retry';out.mkdir()
            kept=out/'retained.txt';kept.write_bytes(b'previous evidence')
            audit={'source':'no-card-fallback','diagnostic_skip_full_sheet':True,'question_count':0}
            with patch.object(sf,'write_card') as ask:
                card,report=sf.retry_selected({},'unused',audit,image,image,evidence,out)
            self.assertIsNone(card);ask.assert_not_called();self.assertEqual(kept.read_bytes(),b'previous evidence')
            self.assertEqual(report['selected_figure_retry']['error_type'],'FileExistsError')
            self.assertEqual(list(out.iterdir()),[kept])

    def test_faults_cannot_be_enabled_for_a_normal_full_build(self):
        import generate_home
        args=argparse.Namespace(card_selected_figure_fault='crop-box',fixtures_only=False,
                                card_model_config='unused',card_selected_figure_control=True)
        with patch.object(generate_home,'_run') as runner:
            with self.assertRaisesRegex(ValueError,'fixtures-only'):generate_home.run(args)
            runner.assert_not_called()
