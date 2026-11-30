import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from room_dictionary import classify,settings
from room_inventory import tile_boxes,merge_labels,process_reads,model_coverage
from auto_evidence import accept_label_correction,bounded_label_crop
class RoomInventoryTests(unittest.TestCase):
 def test_independent_reader_joins_only_explicit_unique_same_tile_qualifier(self):
  box=[0,0,1000,800]
  source=[{'text':'안방','position':[150,530],'tile':'2'}, {'text':'(침실1)','position':[150,547],'tile':'2'}]
  value=merge_labels(source,box,settings())
  self.assertEqual([v['canonical'] for v in value['labels']],['침실1(안방)'])
  self.assertEqual(len(value['joined_parenthetical_reads']),1)
  import copy
  for change in [{'text':'침실1'},{'tile':'3'},{'position':[150,580]},{'position':[170,547]},{'text':'(침실1'}]:
   candidate=copy.deepcopy(source);candidate[1].update(change)
   self.assertFalse(merge_labels(candidate,box,settings())['joined_parenthetical_reads'],change)
  self.assertFalse(merge_labels(source+[dict(source[1])],box,settings())['joined_parenthetical_reads'])

 def test_valid_entrance_cannot_become_bedroom_from_reread(self):
  original={'text':'현관','confidence':.99}
  self.assertEqual(accept_label_correction(original,{'text':'침실','confidence':.99},.9,settings()),original)
  self.assertEqual(accept_label_correction(original,{'text':'침실','confidence':float('nan')},.9,settings()),original)
 def test_glyph_crop_never_includes_original_neighbor_pixels(self):
  from PIL import Image
  image=Image.new('RGB',(50,50),'red');image.paste('black',(10,10,20,20))
  crop,box=bounded_label_crop(image,[10,10,20,20],settings())
  self.assertEqual(box,[10,10,20,20]);self.assertEqual(crop.getpixel((0,0)),(255,255,255))
  self.assertFalse(any(r>g and r>b for count,(r,g,b) in crop.getcolors(crop.width*crop.height)))
 def test_equipment_does_not_become_room_and_unknown_is_review(self):
  for name in ['하향식 피난구','피난구','하향식','PD','현관 신발장','에어컨 옵션']:
   self.assertEqual(classify(name)['status'],'nonroom',name)
  self.assertEqual(classify('하양식')['status'],'needs_review')
  self.assertEqual(classify('상상공간')['status'],'needs_review')
 def test_compound_space_and_equipment_suffix_are_distinct(self):
  self.assertEqual(classify('현관 팬트리')['kind'],'utility')
  self.assertEqual(classify('주방 팬트리')['kind'],'utility')
  self.assertEqual(classify('안방욕실')['kind'],'bath')
  self.assertEqual(classify('실외기실 하향식피난구')['canonical'],'실외기실')
  self.assertEqual(classify('실외기실 대피공간')['canonical'],'실외기실대피공간')
 def test_unknown_room_number_is_not_invented(self):
  self.assertEqual(classify('침실')['number'],None)
  self.assertEqual(classify('침실 3')['number'],'3')
  self.assertEqual(classify('침실?')['status'],'needs_review')
 def test_option_glyphs_cannot_borrow_neighboring_room_name(self):
  config={**settings(),'enabled':True}
  for text in ['1','2','①','１２','"',"'",'…','-','(3)']:
   original={'text':text,'confidence':.9}
   self.assertEqual(classify(text)['status'],'nonroom',text)
   self.assertEqual(accept_label_correction(original,{'text':'현관','confidence':.99},.9,config),original)
  for text in ['', '알수없는방','침실?','ABC']:
   self.assertEqual(classify(text)['status'],'needs_review',text)
  self.assertEqual(classify('침실 3')['canonical'],'침실3')
 def test_two_retained_kitchen_fragments_are_one_full_label(self):
  cases=[([288,115,860,509],[{'text':'주방/','position':[628.8,450.2],'tile':'2'}, {'text':'주방/식당','position':[643.45,462.45],'tile':'3'}]),
         ([314,993,883,1405],[{'text':'주방/식당','position':[532.86,1064.68],'tile':'0'}, {'text':'/식당','position':[558.24,1057.0],'tile':'1'}])]
  for box,observations in cases:
   result=merge_labels(observations,box,settings())
   self.assertEqual([r['text'] for r in result['labels']],['주방/식당'])
   self.assertEqual(len(result['covered_partial_reads']),1)
 def test_whole_distinct_rooms_and_ambiguous_fragments_are_preserved(self):
  box=[0,0,1000,800]
  observations=[{'text':'주방','position':[600,100],'tile':'0'}, {'text':'주방/식당','position':[610,100],'tile':'1'}]
  self.assertEqual(len(merge_labels(observations,box,settings())['labels']),2)
  observations[0]['text']='주방/'
  observations.append({'text':'주방/식당','position':[620,100],'tile':'1'})
  self.assertEqual(len(merge_labels(observations,box,settings())['labels']),3)
  observations=observations[:2];observations[0]['position']=[200,100];observations[1]['position']=[210,100]
  self.assertEqual(len(merge_labels(observations,box,settings())['labels']),2)
 def test_overlap_deduplicates_same_print_but_preserves_same_named_rooms(self):
  v=[{'text':'욕실','position':[100,100],'tile':'0'}, {'text':'욕실','position':[102,101],'tile':'1'}, {'text':'욕실','position':[700,100],'tile':'1'}]
  r=merge_labels(v,[0,0,1000,800],settings());self.assertEqual(len(r['labels']),2);self.assertEqual(len(r['duplicate_reads']),1)
 def test_four_tiles_cover_original_and_overlap(self):
  boxes=tile_boxes([10,20,1010,820],.24);self.assertEqual(len(boxes),4)
  self.assertEqual(boxes[0][:2],[10,20]);self.assertEqual(boxes[-1][2:],[1010,820]);self.assertGreater(boxes[0][2],boxes[1][0]);self.assertGreater(boxes[0][3],boxes[2][1])
 def test_partial_unknown_requires_complete_neighbor_and_tile_edge(self):
  v=[{'text':'실외','position':[600,100],'tile':'0'},{'text':'실외기실','position':[610,100],'tile':'1'}]
  r=merge_labels(v,[0,0,1000,800],settings());self.assertEqual(len(r['covered_partial_reads']),1);self.assertFalse(r['needs_review']);self.assertEqual(len(r['labels']),1)
  v[0]['position']=[200,100];r=merge_labels(v,[0,0,1000,800],settings());self.assertEqual(len(r['needs_review']),1)
 def test_invalid_or_low_confidence_inventory_never_passes(self):
  boxes=tile_boxes([0,0,1000,800],.24)
  rows=[{'id':str(i),'box':b,'classification':{'labels':[]}} for i,b in enumerate(boxes)]
  rows[0]['classification']['labels']=[{'text':'거실','confidence':.6,'center':[.5,.5]}]
  result=process_reads(rows,[0,0,1000,800],settings());self.assertEqual(result['status'],'needs_review');self.assertTrue(result['empty_response'])
  rows[0]['classification']['labels'][0]['center']=[float('nan'),.5]
  result=process_reads(rows,[0,0,1000,800],settings());self.assertTrue(result['invalid_reads'])
 def test_valid_ocr_is_not_erased_by_unknown_reread_or_equipment_invented(self):
  config={**settings(),'enabled':True};source={'text':'팬트리','confidence':.9}
  self.assertEqual(accept_label_correction(source,{'text':'패트리','confidence':.95},.9,config),source)
  equipment={'text':'하향식 피난구','confidence':.9}
  self.assertEqual(accept_label_correction(equipment,{'text':'대피공간','confidence':.99},.9,config),equipment)
  self.assertEqual(accept_label_correction({'text':'멀리롬'}, {'text':'멀티룸','confidence':.99},.9,config)['text'],'멀티룸')
 def test_one_model_room_cannot_cover_two_printed_rooms(self):
  labels=[{'text':'팬트리','kind':'utility','position':[100,100]},{'text':'다용도실','kind':'utility','position':[110,100]}]
  inventory={'labels':labels,'status':'complete','figure_box':[0,0,1000,800]}
  home={'rooms':[{'id':'utility1','name':'팬트리'}]};audit={'labels':[{'id':'utility1','name':'팬트리','kind':'utility','position':[100,100]}]}
  result=model_coverage(inventory,home,audit);self.assertFalse(result['passed']);self.assertEqual(result['missing_inventory_labels'],['다용도실'])
  inventory['labels']=labels[:1];self.assertTrue(model_coverage(inventory,home,audit)['passed'])
  inventory['status']='needs_review';self.assertFalse(model_coverage(inventory,home,audit)['passed'])

 def test_observed_space_aliases_keep_equipment_and_unknown_separate(self):
  aliases={'실외기공간':'실외기실','세탁공간':'다용도실','가족욕실':'공용욕실','파우더':'파우더룸','현관창고':'현관창고','수납공간':'수납공간'}
  for source,canonical in aliases.items():self.assertEqual(classify(source)['canonical'],canonical)
  for source in ['현관 수납장','수납장']:self.assertEqual(classify(source)['status'],'nonroom')
  for source in ['실외기','공간','욕실2 세탁공간']:self.assertEqual(classify(source)['status'],'needs_review')
 def test_master_bedroom_alias_requires_explicit_single_space_and_keeps_number(self):
  for source in ['침실1(안방)','안방 (침실 1)','침실1(부부침실)']:
   value=classify(source);self.assertEqual(value['kind'],'bedroom');self.assertEqual(value['canonical'],'침실1(안방)');self.assertEqual(value['number'],'1')
  for source in ['침실1 안방','침실1(안방','침실1(침실2)','욕실1(안방)','안방(침실0)','침실1(안방) 침실2']:
   self.assertEqual(classify(source)['status'],'needs_review',source)
