import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from area_source_rows import accepted_text,row_crops
class OriginalAreaRowsTests(unittest.TestCase):
 def test_untrusted_or_multiple_rows_never_supply_an_area(self):
  for value in [True,'high',float('nan'),1.01,.8]:self.assertFalse(accepted_text({'text':'전용면적84.9956㎡','confidence':value},'exclusive',.95))
  for text in ['전용면적84.9956','공급면적109.0779㎡','전용면적84.9956㎡ 공급면적109.0779㎡','전용면적??㎡']:
   self.assertFalse(accepted_text({'text':text,'confidence':1},'exclusive',.95))
  self.assertTrue(accepted_text({'text':'전용면적 : 84.9956㎡','confidence':.99},'exclusive',.95))
 def test_neighbor_column_ends_the_original_row_crop(self):
  word=lambda text,box:{'text':text,'confidence':1,'polygon':[[box[0],box[1]],[box[2],box[1]],[box[2],box[3]],[box[0],box[3]]]}
  words=[word('전용면적',[10,20,60,35]),word('공급면적',[180,20,230,35])]
  rows=row_crops(words,[500,400],{'horizontal_padding_heights':.4,'vertical_padding_heights':.25})
  self.assertEqual(rows[0]['box'][2],180);self.assertEqual(rows[1]['box'][2],500)
