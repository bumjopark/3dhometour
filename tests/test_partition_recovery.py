import sys, unittest, json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from partition_recovery import recover_door_side_bands,paired_source_jambs,boundary_fragments,recover_core_tips,paired_cap_extents

class DoorSidePartitionTests(unittest.TestCase):
    def test_concave_envelope_does_not_own_interior_tail(self):
        source={'axis':'v','from':[20,0],'to':[20,100],'thicknessPixels':5}
        outer={'from':[20,30],'to':[20,0],'outer':True}
        actual=boundary_fragments(source,[outer],[.02,.02])
        self.assertEqual([(w['from'],w['to']) for w in actual],[([20,30],[20,100])])
        self.assertEqual(boundary_fragments(source,[{**outer,'from':[20,100]}],[.02,.02]),[])

    def test_faint_tip_requires_a_long_dominant_observed_dark_core(self):
        params=json.loads((Path(__file__).resolve().parents[1]/'configs/automation/default-rules.json').read_text())['plan']
        core={'axis':'h','from':[0,20],'to':[80,20],'thicknessPixels':5,'darkCoreThicknessPixels':4}
        broad={**core,'to':[100,20]}
        actual=recover_core_tips([core],[broad],[.02,.02],params)
        self.assertEqual([(w['from'],w['to']) for w in actual],[([80,20],[100,20])])
        self.assertEqual(recover_core_tips([core],[{**broad,'to':[130,20]}],[.02,.02],params),[])
        self.assertEqual(recover_core_tips([{**core,'to':[20,20]}],[broad],[.02,.02],params),[])

    def test_cell_clipped_caps_recover_native_ends_and_preserve_the_door(self):
        rgb,_,_,params=self.fixture()
        rgb[:]=255;rgb[59:62,10:51]=20;rgb[59:62,100:151]=20
        strokes=[{'axis':'h','from':[20,60],'to':[50,60],'thicknessPixels':3},
                 {'axis':'h','from':[100,60],'to':[140,60],'thicknessPixels':3}]
        pair={'strokes':strokes,'gap_m':1}
        mapping,audit=paired_cap_extents([pair],rgb,rgb.mean(2),np.ones(rgb.shape[:2],bool),np.array([.02,.02]),params)
        json.dumps(audit)  # Native NumPy scale must still produce a serializable audit.
        self.assertEqual(pair['strokes'][0]['from'],[10,60]);self.assertEqual(pair['strokes'][1]['to'],[150,60])
        self.assertEqual(pair['gap_m'],1);self.assertTrue(audit[0]['accepted'])
        # A coloured graphic cannot extend the cap into the white passage.
        rgb[59:62,51:100]=[180,20,180]
        pair={'strokes':strokes,'gap_m':1}
        paired_cap_extents([pair],rgb,rgb.mean(2),np.ones(rgb.shape[:2],bool),[.02,.02],params)
        self.assertEqual(pair['gap_m'],1)

    def fixture(self, gap=(50,100), colored=False):
        rgb=np.full((130,170,3),255,dtype=np.uint8)
        color=[180,0,180] if colored else [20,20,20]
        rgb[58:62,10:gap[0]]=color;rgb[58:62,gap[1]:151]=color
        rooms=[{'id':'a','bounds':[10,10,150,58]},{'id':'b','bounds':[10,62,150,120]}]
        labels=[{'id':'a','kind':'dress'},{'id':'b','kind':'bedroom'}]
        params=json.loads((Path(__file__).resolve().parents[1]/'configs/automation/default-rules.json').read_text())['plan']
        return rgb,rooms,labels,params
    def recover(self, gap=(50,100), colored=False):
        rgb,rooms,labels,p=self.fixture(gap,colored)
        return recover_door_side_bands(rgb,rgb.mean(2),np.ones(rgb.shape[:2],bool),rooms,labels,[],[.02,.02],p)
    def test_observed_short_jambs_preserve_one_metre_door(self):
        walls,audit=self.recover();self.assertEqual(len(walls),2)
        self.assertTrue(audit[0]['accepted']);self.assertAlmostEqual(audit[0]['gaps_after_m'][0],1.02)
        for w in walls:self.assertTrue(w['to'][0]<=50 or w['from'][0]>=100)
    def test_no_recovery_when_only_sub_camera_or_oversize_gap_remains(self):
        for gap in [(70,90),(30,120)]:
            walls,audit=self.recover(gap);self.assertEqual(walls,[]);self.assertFalse(audit[0]['accepted'])
    def test_colored_option_stroke_is_not_wall_evidence(self):
        self.assertEqual(self.recover(colored=True)[0],[])
    def test_connected_outer_network_does_not_hide_short_jamb(self):
        rgb,rooms,labels,p=self.fixture();rgb[5:125,145:151]=20
        walls,audit=recover_door_side_bands(rgb,rgb.mean(2),np.ones(rgb.shape[:2],bool),rooms,labels,[],[.02,.02],p)
        self.assertEqual(len(walls),2);self.assertTrue(audit[0]['accepted'])
    def test_paired_caps_need_two_collinear_strokes_and_both_solid_anchors(self):
        strokes=[{'from':[10,60],'to':[50,60],'axis':'h','thicknessPixels':3,'boundary_rooms':['a','b']},
                 {'from':[100,60],'to':[150,60],'axis':'h','thicknessPixels':3,'boundary_rooms':['a','b']}]
        anchors=[{'from':[x,10],'to':[x,120],'axis':'v','thicknessPixels':8} for x in [10,150]]
        settings={'enabled':True,'maximum_line_offset_m':.04,'anchor_slack_m':.12}
        got,audit=paired_source_jambs(strokes,anchors,[.02,.02],settings)
        self.assertEqual(got,strokes);self.assertAlmostEqual(audit[0]['gap_m'],1)
        self.assertEqual(paired_source_jambs(strokes[:1],anchors,[.02,.02],settings)[0],[])
        self.assertEqual(paired_source_jambs(strokes,anchors[:1],[.02,.02],settings)[0],[])
        staggered=[strokes[0],{**strokes[1],'from':[100,64],'to':[150,64]}]
        self.assertEqual(paired_source_jambs(staggered,anchors,[.02,.02],settings)[0],[])
