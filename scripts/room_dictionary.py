"""Exact source-name dictionary; unfamiliar text remains a review item."""
import functools,json,re,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/'configs/automation/room-label-dictionary.json'
@functools.lru_cache(maxsize=8)
def _read(path,mtime):return json.loads(Path(path).read_text())
def settings(path=DEFAULT):
 p=Path(path);return _read(str(p),p.stat().st_mtime_ns)
def normalized(text):return re.sub(r'[\s/|·ㆍ()\[\]{}:：,，]','',str(text)).strip().upper()
def room_name_fragment(text,config=None):
 """A proper printed Korean substring, never a standalone room name."""
 config=config or settings();rule=config.get('bounded_reader',{}).get('fragment_transcription',{})
 if not rule.get('enabled'):return False
 fragment=normalized(text)
 if len(fragment)<rule['minimum_characters'] or not re.fullmatch('[가-힣]+',fragment):return False
 return any(len(fragment)<len(normalized(alias)) and fragment in normalized(alias)
            for room in config['rooms'] for alias in room['aliases'])
def numbered_qualifier(text,config):
 # Parentheses explicitly state two names for ONE space. Do not merge nearby
 # labels merely because both are bedrooms or appear in one OCR rectangle.
 compact=re.sub(r'\s','',unicodedata.normalize('NFKC',str(text)))
 match=re.fullmatch(r'([^()]+)\(([^()]+)\)',compact)
 if not match:return None
 for rule in config.get('numbered_qualifier_aliases',[]):
  qualifiers={normalized(a) for a in rule['qualifier_aliases']}
  for numbered,qualifier in [match.groups(),match.groups()[::-1]]:
   if normalized(qualifier) not in qualifiers:continue
   for alias in rule['numbered_aliases']:
    observed=re.fullmatch(re.escape(normalized(alias))+r'(\d+)',normalized(numbered))
    if observed and int(observed[1])>0:
     number=observed[1]
     return {'status':'room','kind':rule['kind'],'canonical':rule['canonical_numbered']+number+'('+rule['canonical_qualifier']+')','number':number,'qualifier':rule['canonical_qualifier'],'source_text':text,'compound_alias':True}
 return None
def classify(text,config=None):
 config=config or settings();t=normalized(text)
 compound=numbered_qualifier(text,config)
 if compound:return compound
 for compound in config['allowed_equipment_suffixes']:
  for suffix in compound['suffixes']:
   if t==normalized(compound['room']+suffix):t=normalized(compound['room'])
 for row in config['rooms']:
  for alias in row['aliases']:
   match=re.fullmatch(re.escape(normalized(alias))+r'(\d*)',t)
   if match:return {'status':'room','kind':row['kind'],'canonical':row['canonical']+match[1],'number':match[1] or None,'source_text':text}
 # Option numbers and punctuation cannot name a room. In a padded reread a
 # nearby real name may be visible; marking the original glyph as nonroom
 # prevents that neighboring label from being assigned to the glyph's position.
 glyph=unicodedata.normalize('NFKC',str(text)).strip()
 for rule in config.get('nonroom_patterns',[]):
  if glyph and re.fullmatch(rule['pattern'],glyph):
   return {'status':'nonroom','kind':None,'canonical':None,'source_text':text,'nonroom_terms':[],'nonroom_pattern':rule['id']}
 found=[word for word in config['nonrooms'] if normalized(word) in t]
 if not found:
  stem=stem_kind(t)
  if stem:return {'status':'room','kind':stem[0],'canonical':stem[1],'number':stem[2] or None,'source_text':text,'rule':'stem'}
 return {'status':'nonroom' if found else 'needs_review','kind':None,'canonical':None,'source_text':text,'nonroom_terms':found}


# WO-158 A (amended for full automatic runs): a printed name missing from the dictionary, such as
# 다용도공간 (WO-156), is a room only when it is shaped like a room name (ends in 실/룸/공간/방,
# at most 8 characters before an optional number) and holds exactly one kind stem.
STEMS=[('kitchen',('주방','식당')),('living',('거실',)),('dress',('드레스','파우더')),('alpha',('알파','멀티룸')),('entry',('현관',)),
       ('utility',('실외기','다용도','다목적','팬트리','펜트리','대피공간','세탁')),('bath',('욕실',)),('bedroom',('침실','안방')),('balcony',('발코니',))]
ROOM_ENDINGS=('실','룸','공간','방')
def stem_kind(t):
 m=re.fullmatch(r'(.*?)(\d*)',t);core,number=m[1],m[2]
 if not core or len(core)>8 or not core.endswith(ROOM_ENDINGS):return None
 # Exactly one stem: two room words in one read (침실1 안방, 안방침실, 욕실2 세탁공간) may be two labels
 # or an unrelated transcription, which the earlier safeguards keep unpromoted.
 found=[(kind,stem) for kind,stems in STEMS for stem in stems for _ in range(core.count(stem))]
 return (found[0][0],core+number,number) if len(found)==1 else None
