import sys,unittest
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from source_doors import detect,cut_observed_doors
from partition_evidence import accepted_classification

class SourceDoorTests(unittest.TestCase):
    def test_unassociated_source_observation_never_becomes_opening(self):
        from unittest.mock import patch
        with patch('source_doors.room_pair',return_value=None):
            selected,audit=self.fixture()
        self.assertEqual(selected,[])
        self.assertTrue(audit['source_observations'])
        self.assertTrue(all(not r['admitted'] and r['rejection']=='room-cell-pair-unresolved' for r in audit['source_observations']))
    def sliding_fixture(self, lines=2, solid=False, jambs=True):
        im=Image.new('RGB',(300,220),(170,170,170));d=ImageDraw.Draw(im)
        bands=[{'from':[20,100],'to':[100,100],'axis':'h','thicknessPixels':15},
               {'from':[200,100],'to':[280,100],'axis':'h','thicknessPixels':15}]
        for band in bands:d.line([tuple(band['from']),tuple(band['to'])],fill='black',width=15)
        for y in [95,105][:lines]:d.line([(100,y),(200,y)],fill=(80,80,80),width=5)
        if solid:d.rectangle((100,85,200,115),fill='black')
        rooms=[{'id':'utility','bounds':[20,10,280,100]},{'id':'hall','bounds':[20,100,280,210]}]
        labels=[{'id':'utility','kind':'utility'},{'id':'hall','kind':'entry'}]
        settings={'enabled':True,'ink_gray_max':185,'neutral_spread_max':32,'ink_tolerance_px':1.2,'minimum_width_m':.6,'maximum_width_m':1.3,'minimum_arc_support':2,'maximum_arc_flank_support':.4,'minimum_leaf_support':.8,
          'sliding_maximum_stroke_thickness_m':.07,'sliding_local_contrast':{'enabled':True,'flank_offsets_m':[.04,.06,.09],'minimum_contrast':18}}
        rgb=np.array(im)
        return detect(rgb,np.array(im.convert('L')),np.ones(rgb.shape[:2],bool),rooms,labels,bands if jambs else [],np.array([.01,.01]),{'source_door_symbols':settings})[0]
    def test_gray_floor_sliding_lines_keep_physical_thickness_across_resolution(self):
        doors=self.sliding_fixture();self.assertEqual(len(doors),1);self.assertEqual(doors[0]['kind'],'paired-sliding-strokes');self.assertAlmostEqual(doors[0]['width_m'],1)
    def test_single_line_gray_fill_or_unbounded_strokes_do_not_open_wall(self):
        self.assertEqual(self.sliding_fixture(lines=1),[])
        self.assertEqual(self.sliding_fixture(lines=0),[])
        self.assertEqual(self.sliding_fixture(solid=True),[])
        self.assertEqual(self.sliding_fixture(jambs=False),[])
    def fixture(self, full_circle=False, leaf=True, radius=40):
        im=Image.new('RGB',(200,160),'white');d=ImageDraw.Draw(im)
        d.line([(20,80),(80,80)],fill='black',width=5)
        d.line([(80+radius,80),(180,80)],fill='black',width=5)
        if leaf:d.line([(80,80),(80,80+radius)],fill='black',width=2)
        d.arc((80-radius,80-radius,80+radius,80+radius),0,360 if full_circle else 90,fill='black',width=2)
        rooms=[{'id':'bed','bounds':[20,10,180,80]},{'id':'hall','bounds':[20,80,180,159]}]
        labels=[{'id':'bed','kind':'bedroom'},{'id':'hall','kind':'entry'}]
        bands=[{'from':[20,80],'to':[80,80],'axis':'h','thicknessPixels':5},{'from':[80+radius,80],'to':[180,80],'axis':'h','thicknessPixels':5}]
        params={'source_door_symbols':{'enabled':True,'ink_gray_max':185,'neutral_spread_max':32,'ink_tolerance_px':1.2,'minimum_width_m':.6,'maximum_width_m':1.3,'minimum_arc_support':.85,'maximum_arc_flank_support':.4,'minimum_leaf_support':.8}}
        rgb=np.array(im)
        return detect(rgb,np.array(im.convert('L')),np.ones(rgb.shape[:2],bool),rooms,labels,bands,np.array([.025,.025]),params)
    def test_quarter_arc_requires_visible_leaf_and_uses_radius(self):
        doors,_=self.fixture();self.assertEqual(len(doors),1);self.assertAlmostEqual(doors[0]['width_m'],1,delta=.04)
        self.assertEqual(self.fixture(leaf=False)[0],[])
    def test_round_fixture_and_out_of_range_arcs_never_create_door(self):
        self.assertEqual(self.fixture(full_circle=True)[0],[])
        for radius in [18,60]:self.assertEqual(self.fixture(radius=radius)[0],[])
    def test_cut_uses_only_observed_span_and_preserves_exterior(self):
        walls=[{'from':[0,80],'to':[200,80],'axis':'h'},{'from':[0,80],'to':[200,80],'outer':True}]
        before=repr(walls);doors,_=self.fixture();result=cut_observed_doors(walls,doors,[.025,.025])
        self.assertEqual(repr(walls),before);self.assertEqual(len(result),3);self.assertEqual(result[-1],walls[-1])
        self.assertEqual(result[0]['to'],doors[0]['from']);self.assertEqual(result[1]['from'],doors[0]['to'])
    def test_classification_cannot_invent_geometry_or_accept_mixed_gap(self):
        good={'classification':'partition-wall','confidence':.96,'visible_wall_body':True,'entire_stroke_is_wall':True,'contains_opening_or_glazing':False,'furniture_or_appliance_edge':False,'movable_door_leaf':False}
        self.assertTrue(accepted_classification(good))
        for key,value in [('confidence','high'),('contains_opening_or_glazing',True),('entire_stroke_is_wall',False),('furniture_or_appliance_edge',True)]:
            self.assertFalse(accepted_classification({**good,key:value}))
