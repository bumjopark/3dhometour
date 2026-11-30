"""Deterministic display-name cleanup after OCR, without changing room identity."""
import re

NAMES = {
    'bedroom': ['침실', '안방'], 'bath': ['욕실', '부부욕실', '공용욕실'],
    'living': ['거실'], 'kitchen': ['주방', '주방식당', '식당주방', '식당'],
    'entry': ['현관'], 'alpha': ['알파룸', '알파공간', '멀티룸'],
    'dress': ['드레스룸', '드레스실', '파우더룸'], 'balcony': ['발코니', '오픈발코니'],
    'utility': ['실외기실', '다용도실', '다목적실', '팬트리', '펜트리', '대피공간'],
}


def distance(a, b):
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j-1] + (x != y)))
        previous = current
    return previous[-1]


def clean_printed_name(text, kind):
    """Recognize literal labels without replacing their printed dictionary aliases.

    Older audits classified pantry compounds by their leading kitchen/entry
    word. Those exact dictionary phrases remain compatible with that existing
    identity; this function never changes a room's kind.
    """
    from room_dictionary import classify
    if (re.search(r'확인\s*필요|[?？\[\]{}\'\"]', text)
            or text.count('(') != text.count(')')):
        return False
    observed = classify(text)
    if observed['status'] != 'room':
        return False
    if any(int(n) < 1 for n in re.findall(r'\d+', text)):
        return False
    if observed['kind'] == kind:
        return True
    return (observed['kind'] == 'utility' and kind in ('kitchen', 'entry')
            and observed['canonical'].startswith({'kitchen': '주방', 'entry': '현관'}[kind]))


def normalize_name(text, kind):
    if clean_printed_name(text, kind):
        return text
    names = NAMES.get(kind, ['방'])
    compact = re.sub(r'\(확인\s*필요\)', '', text)
    compact = re.sub(r'[\s/|]', '', compact).strip("'\"[](){}.,·:;_-")
    digits = ''.join(re.findall(r'\d+', compact))
    base = re.sub(r'[\d?？]', '', compact)
    if base in names:
        return base + digits + (' (확인 필요)' if '확인' in text and '필요' in text else '')
    close = [n for n in names if distance(base, n) <= 1]
    if len(close) == 1:
        return close[0] + digits
    # A merged OCR phrase may contain several room labels. Keep the longest
    # known label compatible with the EXISTING kind; never infer a new kind.
    contained = sorted((n for n in names if n in base), key=lambda n: (-len(n), n))
    if contained:
        return contained[0] + digits
    return names[0] + ' (확인 필요)'


def unique_room_names(names):
    keys = [re.sub(r'\s+', '', name) for name in names]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate final room button names')


def has_number_slot(original, corrected):
    """Distinguish a bad numeric suffix from a misspelling inside the room word."""
    text = re.sub(r'\(확인\s*필요\)', '', original)
    text = re.sub(r'[\s/|]', '', text).strip("'\"[](){}.,·:;_-")
    base = re.sub(r'[\d\s/|]', '', corrected.replace(' (확인 필요)', ''))
    return bool(re.search(r'\d|[?？]$', text)
                or (text.startswith(base) and len(text) == len(base) + 1))


def numbered_name(name, number):
    marker = ' (확인 필요)' if name.endswith(' (확인 필요)') else ''
    base = re.sub(r'\d+', '', name.removesuffix(marker) if marker else name)
    return (base.replace('(', str(number)+'(', 1) if '(' in base else base+str(number)) + marker


def normalize_room_names(rooms):
    """Preserve distinct clean labels; number only ambiguous slots or repeated names.

    Exact clean duplicates receive positional numbers within their own base.
    Final public-button collision rejection belongs to the application stage.
    """
    proposals, groups = {}, {}
    for room in rooms:
        kind = room.get('kind') or room.get('autoKind') or re.sub(r'\d+$', '', room['id'])
        original = room['name']
        name = normalize_name(original, kind)
        # Spaces in a clean printed number do not create a separate number pool.
        base = re.sub(r'[\d\s/|]+', '', name.replace(' (확인 필요)', ''))
        groups.setdefault((kind, base), []).append((room, name, clean_printed_name(original, kind)))
        proposals[room['id']] = name
    for subgroup in groups.values():
        counts = {}
        for _, name, clean in subgroup:
            if clean:
                counts[name] = counts.get(name, 0) + 1
        duplicated = [row for row in subgroup if row[2] and counts[row[1]] > 1]
        used = {int(n) for _, name, clean in subgroup if clean and counts[name] == 1
                for n in re.findall(r'\d+', name)}
        def position(item):
            room = item[0]
            x, y = room.get('position', room.get('spawn', [0, 0]))
            return y, x, room['id']
        uncertain = sorted((row for row in subgroup if not row[2]
                            and (len(subgroup) > 1 or has_number_slot(row[0]['name'], row[1]))), key=position)
        # A legible positive number on an uncertain word can still be retained.
        reserved = {}
        for room, name, _ in uncertain:
            numbers = re.findall(r'\d+', name)
            if len(numbers) == 1 and int(numbers[0]) > 0 and not re.search('[?？]', room['name']) and int(numbers[0]) not in used:
                reserved[room['id']] = int(numbers[0]); used.add(int(numbers[0]))
        for room, name, _ in sorted(duplicated, key=position) + uncertain:
            number = reserved.get(room['id'])
            if number is None:
                number = 1
                while number in used:
                    number += 1
                used.add(number)
            proposals[room['id']] = numbered_name(name, number)
    for room in rooms:
        room['name'] = proposals[room['id']]
    return rooms
