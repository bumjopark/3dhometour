import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from card_label_positions import candidates, confirmed_word


class StackedSourceLabelTests(unittest.TestCase):
    def setUp(self):
        self.box = [0, 0, 180, 120]
        self.audit = {'source_plan_sha256': 'source', 'region_selection': {'selected': {'box': self.box}},
                      'labels': [{'sourceLabelBoxes': [[112, 40, 136, 62]]}]}
        self.home = {'rooms': [{'name':'현관'}]}

    def observed(self, labels):
        return {'printed_room_inventory': {'independent': {
            'status':'complete', 'source_plan_sha256':'source', 'figure_box':self.box,
            'labels':[{'text':name,'position':[x,52],'confidence':.99} for name,x in labels]}}}

    def item(self, name):
        return {'name':name,'position':[60,52],'confidence':.99}

    def test_vertical_column(self):
        word = confirmed_word(self.item('팬트리'), {'kind':'room','lines':['팬','트','리']})
        self.assertEqual(word['text'], '팬트리')
        self.assertIsNone(confirmed_word(self.item('팬트리'), {'kind':'room','lines':['팬트리']}))

    def test_wrapped_label(self):
        word = confirmed_word(self.item('현관창고'), {'kind':'room','lines':['현관','창고']})
        self.assertEqual(word['evidence']['printed_lines'], ['현관','창고'])

    def test_furniture_next_to_pantry(self):
        data = self.observed([('장식장',24),('팬트리',60)])
        rows = candidates(['팬트리','장식장'], self.home, self.audit, data)
        self.assertEqual([r['name'] for r in rows], ['팬트리'])
        self.assertIsNone(confirmed_word(rows[0], {'kind':'other','lines':['장','식','장']}))
        self.assertIsNone(confirmed_word(rows[0], {'kind':'room','lines':['장팬','식트','장리']}))

    def test_attached_entry_and_entry_storage(self):
        data = self.observed([('현관창고',60),('현관',124)])
        rows = candidates(['현관','현관창고'], self.home, self.audit, data)
        self.assertEqual([r['name'] for r in rows], ['현관창고'])
        self.assertIsNone(confirmed_word(rows[0], {'kind':'room','lines':['현관 현관','창고']}))
        self.assertEqual(self.home['rooms'], [{'name':'현관'}])
        self.assertEqual(candidates(['현관','현관창고'], self.home, self.audit,
                                    self.observed([('현관창고',124)])), [])
