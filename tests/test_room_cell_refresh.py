import copy,sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from auto_plan import room_cells,refresh_room_cells


class RoomCellRefreshTests(unittest.TestCase):
    def setUp(self):
        self.footprint=np.ones((100,100),bool)
        self.mask=np.zeros_like(self.footprint)
        self.labels=[{'id':'bedroom1','room_id':'bedroom1','name':'침실1','position':[20,50]}]
        self.params={'partition_room_bounds':True,'refresh_room_cells':{'enabled':True,'door_closure_width_pixels':3}}
        self.rooms=room_cells(self.footprint,self.mask,self.labels,self.params)
        self.polygon=[[0,0],[99,0],[99,99],[0,99]]

    def refresh(self,walls,doors):
        return refresh_room_cells(self.rooms,self.labels,self.footprint,self.mask,walls,doors,self.params,self.polygon,False)

    def test_recovered_wall_delimits_cells_without_writing_geometry(self):
        walls=[{'from':[60,0],'to':[60,99],'thicknessPixels':3,'recovery':'source-observed-validated-partition'}]
        original=copy.deepcopy(walls)
        rooms,physical,audit=self.refresh(walls,[])
        self.assertTrue(audit['accepted']);self.assertLess(rooms[0]['bounds'][2],60)
        self.assertTrue(physical[50,60]);self.assertEqual(walls,original)
        self.assertEqual(rooms[0]['id'],'bedroom1')

    def test_certified_door_closes_only_semantic_cell_not_physical_passage(self):
        doors=[{'from':[60,0],'to':[60,99],'connects':['bedroom1','entry1']}]
        rooms,physical,audit=self.refresh([],doors)
        self.assertTrue(audit['accepted']);self.assertLess(rooms[0]['bounds'][2],60)
        self.assertTrue(np.array_equal(physical,self.mask));self.assertGreater(audit['semantic_only_closure_pixels'],0)
        self.assertFalse(audit['door_closures_in_physical_mask'])

    def test_wall_over_source_label_holds_original_cells_with_explicit_reason(self):
        walls=[{'from':[20,0],'to':[20,99],'thicknessPixels':3,'recovery':'source-observed-validated-partition'}]
        rooms,physical,audit=self.refresh(walls,[])
        self.assertFalse(audit['accepted']);self.assertEqual(rooms,self.rooms)
        self.assertEqual(audit['labels_on_semantic_barrier'],[{'room_id':'bedroom1','button_name':'침실1'}])

    def test_absent_new_evidence_preserves_cells_exactly(self):
        rooms,physical,audit=self.refresh([],[])
        self.assertTrue(audit['accepted']);self.assertEqual(rooms,self.rooms)
        self.assertTrue(np.array_equal(physical,self.mask));self.assertEqual(audit['changes'],[])
