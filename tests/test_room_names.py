import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from room_names import normalize_name, normalize_room_names


class RoomNameTests(unittest.TestCase):
    def test_common_ocr_artifacts(self):
        for text, kind, expected in [('알파롭 (확인 필요)', 'alpha', '알파룸'),
                ('욕실리', 'bath', '욕실'), ('욕실t', 'bath', '욕실'),
                ('발코니]', 'balcony', '발코니'), ("'현관", 'entry', '현관'),
                ('드레스실 안방혹실 (확인 필요)', 'dress', '드레스실')]:
            self.assertEqual(normalize_name(text, kind), expected)
        self.assertEqual(normalize_name('unreadable', 'bedroom'), '침실 (확인 필요)')
        self.assertEqual(normalize_name('침실 (확인 필요)', 'bedroom'), '침실 (확인 필요)')

    def test_duplicate_group_only_is_numbered_without_changing_identity(self):
        rooms = [{'id': 'bedroom1', 'name': '침실?', 'kind': 'bedroom', 'position': [8, 4]},
                 {'id': 'bedroom2', 'name': '침실7', 'kind': 'bedroom', 'position': [2, 4]},
                 {'id': 'bedroom3', 'name': '침실7', 'kind': 'bedroom', 'position': [5, 1]}]
        before = copy.deepcopy(rooms)
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms], ['침실3','침실2','침실1'])
        self.assertEqual([{k:v for k,v in r.items() if k!='name'} for r in rooms],
                         [{k:v for k,v in r.items() if k!='name'} for r in before])

    def test_valid_named_subtypes_and_numbers_remain(self):
        rooms = [{'id': 'bedroom1', 'name': '안방'}, {'id': 'bedroom2', 'name': '침실1'},
                 {'id': 'bedroom3', 'name': '침실2'}, {'id': 'bath1', 'name': '부부욕실'},
                 {'id': 'bath2', 'name': '공용욕실'}]
        before = copy.deepcopy(rooms)
        self.assertEqual(normalize_room_names(rooms), before)

    def test_partial_missing_numbers_and_idempotence(self):
        rooms = [{'id': 'bath1', 'name': '욕실1', 'spawn': [1, 3]},
                 {'id': 'bath2', 'name': '욕실리', 'spawn': [1, 1]}]
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms], ['욕실1', '욕실2'])
        before = copy.deepcopy(rooms)
        self.assertEqual(normalize_room_names(rooms), before)

    def test_missing_master_does_not_rename_source_bedroom_four_as_one(self):
        rooms = [{'id': 'bedroom1', 'name': '침실4', 'kind': 'bedroom', 'position': [1, 1]},
                 {'id': 'bedroom2', 'name': '침실2', 'kind': 'bedroom', 'position': [8, 4]},
                 {'id': 'bedroom3', 'name': '침실3', 'kind': 'bedroom', 'position': [4, 5]}]
        before = copy.deepcopy(rooms)
        self.assertEqual(normalize_room_names(rooms), before)
        self.assertEqual(normalize_room_names(rooms), before)

class PrintedSubtypeTests(unittest.TestCase):
    def test_duplicate_laundry_keeps_utility_subtype_and_other_room_meanings(self):
        rooms=[{'id':'utility1','name':'다용도실','position':[1,1]},
               {'id':'utility2','name':'다용도실','position':[1,2]},
               {'id':'utility3','name':'실외기실','position':[2,2]}]
        before=copy.deepcopy(rooms)
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['다용도실1','다용도실2','실외기실'])
        self.assertEqual(normalize_room_names(copy.deepcopy(rooms)),rooms)
    def test_duplicate_compound_names_remain_stable_under_repeated_cleanup(self):
        rooms=[{'id':'bedroom1','name':'침실1(안방)','position':[1,1]},
               {'id':'bedroom2','name':'침실1(안방)','position':[2,1]}]
        before=copy.deepcopy(rooms)
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['침실1(안방)','침실2(안방)'])
        self.assertEqual(normalize_room_names(copy.deepcopy(rooms)),rooms)
    def test_duplicate_child_bedrooms_do_not_rename_the_master(self):
        rooms=[{'id':'bedroom1','name':'안방','position':[1,1]},
               {'id':'bedroom2','name':'침실','position':[2,1]},
               {'id':'bedroom3','name':'침실','position':[3,1]}]
        before=copy.deepcopy(rooms)
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['안방','침실1','침실2'])
        self.assertEqual(normalize_room_names(copy.deepcopy(rooms)),rooms)

    def test_exact_printed_aliases_compounds_and_spacing_are_preserved(self):
        for text,kind in [('알파공간','alpha'),('드레스실','dress'),('식당/주방','kitchen'),
                          ('현관 팬트리','entry'),('주방 팬트리','kitchen'),
                          ('실외기실 대피공간','utility'),('안방(침실3)','bedroom')]:
            self.assertEqual(normalize_name(text,kind),text)

    def test_only_uncertain_labels_take_lowest_unused_numbers(self):
        rooms=[{'id':'bath1','name':'욕실t','position':[1,5]},
               {'id':'bath2','name':'욕실2','position':[1,1]},
               {'id':'bedroom1','name':'안방'},
               {'id':'bedroom2','name':'침실1'},
               {'id':'bedroom3','name':'침실? (확인 필요)'},
               {'id':'alpha1','name':'알파롭 (확인 필요)'}]
        before=copy.deepcopy(rooms)
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['욕실1','욕실2','안방','침실1','침실2 (확인 필요)','알파룸'])
        self.assertEqual([{k:v for k,v in r.items() if k!='name'} for r in rooms],
                         [{k:v for k,v in r.items() if k!='name'} for r in before])
        self.assertEqual(normalize_room_names(copy.deepcopy(rooms)),rooms)

    def test_spaced_clean_number_reserves_its_number(self):
        rooms=[{'id':'bedroom1','name':'침실 1'},
               {'id':'bedroom2','name':'침실? (확인 필요)'}]
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['침실 1','침실2 (확인 필요)'])


class NumberScopeTests(unittest.TestCase):
    def test_single_misspelling_does_not_invent_a_number(self):
        rooms=[{'id':'alpha1','name':'알파롭 (확인 필요)'},
               {'id':'dress1','name':'드레스실 안방혹실 (확인 필요)'},
               {'id':'entry1','name':"'현관"}]
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['알파룸','드레스실','현관'])

    def test_bad_numeric_suffix_can_number_a_single_room(self):
        for text in ['욕실t','욕실리','욕실?','욕실？']:
            rooms=[{'id':'bath1','name':text}]
            normalize_room_names(rooms)
            self.assertEqual(rooms[0]['name'],'욕실1')

    def test_repeated_names_skip_numbers_of_other_clean_labels(self):
        rooms=[{'id':'balcony1','name':'발코니','position':[8,4]},
               {'id':'balcony2','name':'발코니','position':[2,4]},
               {'id':'balcony3','name':'발코니','position':[5,1]},
               {'id':'balcony4','name':'발코니','position':[9,1]},
               {'id':'balcony5','name':'발코니2','position':[0,0]},
               {'id':'bath1','name':'욕실','position':[1,1]},
               {'id':'bath2','name':'욕실','position':[2,1]},
               {'id':'bedroom1','name':'침실','position':[1,2]},
               {'id':'bedroom2','name':'침실','position':[2,2]},
               {'id':'bedroom3','name':'침실','position':[3,2]},
               {'id':'utility1','name':'실외기실','position':[1,3]},
               {'id':'utility2','name':'실외기실','position':[2,3]}]
        normalize_room_names(rooms)
        self.assertEqual([r['name'] for r in rooms],['발코니5','발코니4','발코니1','발코니3','발코니2',
                         '욕실1','욕실2','침실1','침실2','침실3','실외기실1','실외기실2'])
        self.assertEqual(normalize_room_names(copy.deepcopy(rooms)),rooms)

    def test_partly_read_bath_numbers_preserve_the_clean_number(self):
        for names,expected in [(['욕실t','욕실2'],['욕실1','욕실2']),
                               (['욕실1','욕실리 (확인 필요)'],['욕실1','욕실2'])]:
            rooms=[{'id':'bath'+str(i+1),'name':name,'position':[0,2-i]} for i,name in enumerate(names)]
            normalize_room_names(rooms)
            self.assertEqual([r['name'] for r in rooms],expected)
