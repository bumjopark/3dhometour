"""Use the input card's printed room-name list (names only, no positions).

User decision 2026-11-05: the input card may list the room names printed on
the plan. The card never says where a room is. Here it is used for one thing:
an OCR word that glued two printed labels together ("드레스실 안방혹실") is split
when each of its tokens is within one character of a different card name. The
split box positions come from the OCR box and character offsets only.
"""
import re

from room_names import distance

STRIP = re.compile(r"[\s/|()\[\]{}'\".,·:;_\-]")


def compact(text):
    return STRIP.sub('', re.sub(r'\(확인\s*필요\)', '', text))


def card_match(token, names, max_distance=1):
    """Exact card name, or one character off for names of 3+ characters.
    Two-character names ("주방"/"안방") are too close to allow a typo."""
    t = compact(token)
    if len(t) < 2:
        return None
    exact = [n for n in names if compact(n) == t]
    if exact:
        return exact[0]
    if len(t) < 3:
        return None
    # A room number is never a typo: "침실2" must not become card "침실1".
    digits = re.sub(r'\D', '', t)
    hits = [n for n in names if len(compact(n)) >= 3 and re.sub(r'\D', '', compact(n)) == digits
            and distance(t, compact(n)) <= max_distance]
    return hits[0] if len(hits) == 1 else None


def split_merged_words(words, names, max_distance=1):
    """Return (words, audit). Unchanged unless a word holds >=2 distinct card names."""
    names = [n for n in (names or []) if isinstance(n, str) and compact(n)]
    if not names:
        return list(words), []
    out, audit = [], []
    for word in words:
        text = re.sub(r'\(확인\s*필요\)', '', word['text']).rstrip()
        if card_match(text, names, max_distance):
            out.append(word)  # the whole word is one printed name, e.g. "주방 팬트리"
            continue
        spans = [(m.start(), m.end(), m.group()) for m in re.finditer(r'\S+', text)]
        matches = [card_match(tok, names, max_distance) for _, _, tok in spans]
        found = [m for m in matches if m]
        # Glued room labels are short (two or three tokens); legends and notes are not split.
        if not 2 <= len(spans) <= 3 or len(found) < 2 or len(set(found)) != len(found):
            out.append(word)
            continue
        xs = [p[0] for p in word['polygon']]
        ys = [p[1] for p in word['polygon']]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        n = max(1, len(text))
        vertical = (y1 - y0) > 2 * (x1 - x0)  # stacked label: characters run top to bottom
        parts = []
        for (start, end, token), match in zip(spans, matches):
            if vertical:
                a = y0 + (y1 - y0) * start / n
                b = y0 + (y1 - y0) * end / n
                polygon = [[x0, a], [x1, a], [x1, b], [x0, b]]
            else:
                a = x0 + (x1 - x0) * start / n
                b = x0 + (x1 - x0) * end / n
                polygon = [[a, y0], [b, y0], [b, y1], [a, y1]]
            piece = {**word, 'text': match or token, 'polygon': polygon,
                     'card_split_source_text': word['text'], 'card_split_character_range': [start, end]}
            if match and compact(match) != compact(token):
                piece['card_name_correction'] = {'ocr': token, 'card': match}
            parts.append(piece)
        out.extend(parts)
        audit.append({'source_text': word['text'], 'parts': [p['text'] for p in parts]})
    return out, audit
