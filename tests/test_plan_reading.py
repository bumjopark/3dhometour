import copy,json,sys,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from plan_region import select_region,footprint_completeness,save_footprint_evidence
from plan_input import classify
from generate_home import validate_manifest
from auto_plan import infer_scale,word_record

def word(text,x,y,w=70,h=20):
    return {'text':text,'confidence':.99,'polygon':[[x,y],[x+w,y],[x+w,y+h],[x,y+h]]}

class PlanReadingTests(unittest.TestCase):
    def setUp(self):
        self.rules=json.loads((ROOT/'configs/automation/area-scale-rules.json').read_text())
    def page(self):
        im=Image.new('RGB',(600,900),'white');d=ImageDraw.Draw(im)
        for y in (100,500):
            d.rectangle((150,y,550,y+300),fill='#ddd8c7',outline='black',width=10)
            d.line((350,y,350,y+300),fill='black',width=8)
            d.line((150,y+150,550,y+150),fill='black',width=8)
        return np.asarray(im)
    def test_expanded_caption_beats_more_readable_basic_copy(self):
        words=[word('확장형',50,65),word('비확장형',50,465)]+[word('침실',200+i*80,550) for i in range(4)]
        r=select_region(self.page(),self.rules['region_selection'],words)
        self.assertLess(r['box'][1],200)
        self.assertEqual(r['selection_method'],'printed-expanded-label-largest')
    def test_paid_option_caption_is_not_an_expanded_unit(self):
        words=[word('확장형',50,65),word('발코니 확장형 (유상선택품목)',50,465)]
        self.assertLess(select_region(self.page(),self.rules['region_selection'],words)['box'][1],200)
    def test_duplicate_selection_keeps_printed_names_until_a_large_copy_is_readable(self):
        im=Image.new('RGB',(600,900),'white');draw=ImageDraw.Draw(im)
        for x,y,w,h,t in [(80,50,200,150,5),(80,400,400,300,10)]:
            draw.rectangle((x,y,x+w,y+h),fill='#ddd8c7',outline='black',width=t)
            draw.line((x+w//2,y,x+w//2,y+h),fill='black',width=t)
            draw.line((x,y+h//2,x+w,y+h//2),fill='black',width=t)
        words=[word('침실',x,90,w=30,h=12) for x in (100,155,220)]
        r=select_region(np.asarray(im),self.rules['region_selection'],words)
        # WO108: the unlabeled large option presentation must not discard
        # the actual printed room names (native Ujeong regression).
        self.assertLess(r['box'][1],300)
        self.assertTrue(any(c.get('duplicate_readability_hold')for c in r['candidates']))
        words += [word('침실',x,470,w=30,h=12)for x in (100,220,340)]
        self.assertGreater(select_region(np.asarray(im),self.rules['region_selection'],words)['box'][1],300)
    def test_multiple_types_stop_before_metric_generation(self):
        verdict=classify(self.page(),[word('84A',10,10),word('103',10,420)],self.rules['region_selection'])
        self.assertEqual(verdict['status'],'불가');self.assertEqual(verdict['metrics']['type_count'],2)
        self.assertIn('2D 단일 타입 평면도 필요',verdict['reasons'])
    def test_small_building_number_is_not_a_second_unit_type(self):
        verdict=classify(self.page(),[word('84A',10,10,w=120,h=56),word('108',10,420,w=24,h=13)],self.rules['region_selection'])
        self.assertTrue(verdict['accepted']);self.assertEqual(verdict['metrics']['types'],['84A'])
        self.assertEqual(verdict['metrics']['excluded_smaller_numeric_labels'][0]['type'],'108')
    def test_caption_ink_is_removed_but_missing_wall_is_not(self):
        im=Image.new('RGB',(400,300),'white');d=ImageDraw.Draw(im)
        d.rectangle((100,50,360,270),outline='black',width=6)
        d.rectangle((15,15,85,35),fill='black')
        mask=np.zeros((300,400),bool);mask[50:271,100:361]=True
        words=[word('확장형',15,15)]
        r=footprint_completeness(np.asarray(im),mask,self.rules['completeness'],words=words)
        self.assertTrue(r['accepted']);self.assertEqual(r['threshold'],.02)
        mask[:,300:]=False
        r=footprint_completeness(np.asarray(im),mask,self.rules['completeness'],words=words)
        self.assertFalse(r['accepted']);self.assertGreater(r['missing_fraction'],.02)
    def test_rejected_geometry_and_pixels_are_saved(self):
        im=Image.new('RGB',(400,300),'white');ImageDraw.Draw(im).rectangle((30,30,360,270),outline='black',width=8)
        mask=np.zeros((300,400),bool);mask[30:271,30:201]=True
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'evidence';r=save_footprint_evidence(np.asarray(im),{'box':[0,0,400,300]},mask,[[30,30],[200,30],[200,270],[30,270]],self.rules['completeness'],out)
            self.assertFalse(r['completeness']['accepted']);self.assertTrue(r['outside_wall_pixels']);self.assertTrue((out/'overlay.jpg').exists())
            with self.assertRaises(FileExistsError):save_footprint_evidence(np.asarray(im),{'box':[0,0,400,300]},mask,r['polygon'],self.rules['completeness'],out)
    def test_bad_registration_fails_schema_before_files_or_gpu(self):
        with self.assertRaisesRegex(ValueError,'등록 오류'):
            validate_manifest({'id':'example','title':'t','plan':'missing.png','plan_url':'https://example.com','videos':[],
                               'plan_documents':[{'path':'source.pdf','url':'https://example.com','description':'invalid'}]})
    def test_small_printed_scale_requires_three_consistent_labels(self):
        im=Image.new('L',(160,140),255);d=ImageDraw.Draw(im)
        for x in (20,50,80,110):d.line((x,104,x,110),fill=0,width=1)
        words=[word_record(word('3000',x,112,8,6)) for x in (31,61,91)]
        params={'adaptive_printed_ticks':True,'maximum_meters_per_pixel':.2}
        _,audit=infer_scale(np.asarray(im),words,[[20,20],[110,20],[110,80],[20,80]],params)
        self.assertAlmostEqual(audit['meters_per_pixel_axes'][0],.1)
        with self.assertRaises(ValueError):infer_scale(np.asarray(im),words[:2],[[20,20],[110,20],[110,80],[20,80]],params)

class VariantCaptionTests(unittest.TestCase):
    def test_expanded_basic_is_expanded_but_negations_and_paid_options_are_not(self):
        from plan_region import variant_kind
        for text in ['확장기본형','확장형','발코니확장형','발코니 확장기본형']:
            self.assertEqual(variant_kind(text),'expanded',text)
        for text in ['비확장형','미확장','기본형']:
            self.assertEqual(variant_kind(text),'basic',text)
        self.assertEqual(variant_kind('발코니 확장형 (유상선택품목)'),'option')

class OutlineGuardTests(unittest.TestCase):
    def test_colour_panel_is_not_a_wall_supported_house_outline(self):
        from footprint_excess import inspect
        im=Image.new('RGB',(300,220),'#e1eddc');d=ImageDraw.Draw(im)
        d.rectangle((70,50,240,180),fill='#efe8dc',outline='black',width=12)
        rgb=np.asarray(im);full=np.ones((220,300),bool);house=np.zeros_like(full);house[50:181,70:241]=True
        settings={'reject_unsupported_background':True}
        report,_=inspect(rgb,full,settings=settings)
        self.assertFalse(report['accepted']);self.assertTrue(report['background_panel'])
        self.assertTrue(inspect(rgb,house,settings=settings)[0]['accepted'])

    def test_thin_coloured_callout_is_removed_but_broad_annex_remains(self):
        from plan_region import prune_thin_callouts
        im=Image.new('RGB',(400,300),'white');d=ImageDraw.Draw(im)
        d.rectangle((100,50,350,250),fill='#ddd8c7',outline='black',width=20)
        d.line((55,140,100,140),fill='gray',width=2);d.ellipse((35,130,55,150),fill='#df67aa')
        mask=np.zeros((300,400),bool);mask[50:251,100:351]=True;mask[130:151,35:56]=True;mask[139:142,55:101]=True
        audit={};new=prune_thin_callouts(np.asarray(im),mask,audit)
        self.assertFalse(new[140,45]);self.assertTrue(new[140,110]);self.assertGreater(audit['removed_pixels'],0)
        d.rectangle((50,170,110,230),fill='#ddd8c7',outline='black',width=8);mask[170:231,50:111]=True
        new=prune_thin_callouts(np.asarray(im),mask)
        self.assertTrue(new[200,60])

    def test_detached_external_coloured_disc_does_not_contribute_floor_area(self):
        from plan_region import prune_thin_callouts
        im=Image.new('RGB',(400,300),'white');d=ImageDraw.Draw(im)
        d.rectangle((60,50,330,250),fill='#ddd8c7',outline='black',width=20)
        d.ellipse((355,135,375,155),fill='#df67aa')
        mask=np.zeros((300,400),bool);mask[50:251,60:331]=True;mask[135:156,355:376]=True
        new=prune_thin_callouts(np.asarray(im),mask)
        self.assertFalse(new[145,365]);self.assertTrue(new[145,320])

class ThinExteriorStrokeTests(unittest.TestCase):
    def scene(self,stroke_width=2,mask_width=8):
        im=Image.new('RGB',(600,420),'white');draw=ImageDraw.Draw(im)
        polygon=[(220,60),(520,60),(520,360),(80,360),(80,210),(220,210)]
        draw.polygon(polygon,fill='#ddd8c7');draw.line(polygon+[polygon[0]],fill='black',width=16)
        draw.line((190,210,150,170),fill='#777777',width=stroke_width)
        mask=Image.new('L',im.size);d=ImageDraw.Draw(mask);d.polygon(polygon,fill=255);d.line(polygon+[polygon[0]],fill=255,width=16);d.line((190,210,150,170),fill=255,width=mask_width)
        return im,np.asarray(mask)>0
    def settings(self):
        return json.loads((ROOT/'configs/automation/area-scale-rules.json').read_text())['footprint']['thin_external_strokes']
    def test_neutral_leaf_in_local_concavity_removed_without_floor_loss(self):
        from plan_region import prune_thin_callouts
        im,mask=self.scene();audit={};new=prune_thin_callouts(np.asarray(im),mask,audit,self.settings())
        self.assertFalse(new[175,155]);self.assertTrue(new[300,100]);self.assertTrue(new[100,300]);self.assertTrue(any(r['removed'] for r in audit['local_strokes']))
    def test_broad_balcony_and_thick_diagonal_wall_are_retained(self):
        from plan_region import prune_thin_callouts
        im,mask=self.scene(stroke_width=18,mask_width=18)
        new=prune_thin_callouts(np.asarray(im),mask,stroke_settings=self.settings())
        self.assertTrue(new[180,160])
        im,mask=self.scene();ImageDraw.Draw(im).rectangle((20,260,100,330),fill='#ddd8c7',outline='black',width=12);mask[260:331,20:101]=True
        new=prune_thin_callouts(np.asarray(im),mask,stroke_settings=self.settings());self.assertTrue(new[290,30]);self.assertTrue(new[320,90])
    def test_opt_out_preserves_original_neutral_stroke(self):
        from plan_region import prune_thin_callouts
        im,mask=self.scene();self.assertTrue(prune_thin_callouts(np.asarray(im),mask)[175,155])
