#!/usr/bin/env python3
"""WO-157 A: export one generator run as a public build-replay log (whitelist only).

The replay shows how the generator built a home, stage by stage, from that run's own
outputs and real stage seconds. Nothing new is drawn or modelled. Only listed fields
are copied: numbers in world metres, printed plan words, room names and kinds. No
paths, hosts, model settings or video frames leave the run folder.

Usage: build_replay_log.py --run RUN_DIR --published HOME.json --plan PLAN_IMAGE
         --output-json viewer/public/replay/<id>.json --output-image viewer/public/replay/<id>-plan.webp
"""
import argparse, json, re
from pathlib import Path

from PIL import Image

SCHEMA = 1
ROOT = Path(__file__).resolve().parents[1]
MARGIN_PX = 100
# Stage rows of report.json grouped into replay stages, in generator order.
STAGES = [
    ('read', '도면 글자 읽기', ['ocr-upload', 'ocr-submit', 'ocr-wait', 'ocr-download', 'plan-label-review']),
    ('outline', '바깥 외곽과 축척', ['input-triage', 'area-shadow', 'plan-footprint', 'metric-scale-proposal']),
    ('rooms', '방과 벽 나누기', ['room-and-wall-proposals', 'card-cell-reread']),
    ('openings', '문과 창 찾기', ['openings-windows-and-assembly', 'entrance-strips']),
    ('furniture', '예시 가구 놓기', ['furniture-spawns']),
    ('fixtures', '욕실 설비와 현관문', ['required-fixtures']),
    ('video', '영상에서 방 찾기', ['video-classification', 'video-independent-type', 'video-scene-cuts', 'room-video-assignment', 'clip-scene-review']),
    ('walk', '걸어서 확인', ['navigation']),
    ('check', '자동 점검', ['draft-screening']),
]
FORBIDDEN = re.compile(r'/home/|/mnt/|\.env|private|ssh|password|token|\b\d{1,3}(?:\.\d{1,3}){3}\b')


def r3(v):
    return round(float(v), 3)


def stage_seconds(report, names):
    rows = report.get('stages') or []
    total = 0.0
    for row in rows:
        stage = row.get('stage', '')
        base = stage.removeprefix('card-reread-pass2-')
        if base in names and isinstance(row.get('wall_seconds'), (int, float)):
            total += row['wall_seconds']
    return round(total, 2)


WINDOW_STAGES = [('ext-search', '같은 단지 영상 찾기', ['search', 'download']), ('ext-scan', '창밖 장면 훑기', ['scan', 'frames']),
                 ('ext-room', '앞뒤 장면으로 방 읽기', ['neighbors', 'room', 'view']), ('ext-photo', '거실 창에 붙이기', ['photo'])]


def window_view_stages(run, stages, *, partial=False):
    """WO-159: the automatic window-view stage, appended in order; only stages that ran are shown."""
    path = Path(run) / 'window-view/report.json'
    if not path.exists(): return None
    wv = json.loads(path.read_text()); rows = {r['stage']: r for r in wv['stages']}
    for index, (sid, title, names) in enumerate(WINDOW_STAGES):
        next_job = {'ext-search': 'scan', 'ext-scan': 'neighbor-scan'}.get(sid)
        submitted = partial and next_job and (path.parent/next_job/'input/job.json').is_file()
        if partial and not submitted and not wv.get('outcome') and not any(
                n in rows for _, _, later in WINDOW_STAGES[index + 1:] for n in later):
            break
        ran = [rows[n] for n in names if n in rows]
        if not ran: continue
        row = {'id': sid, 'title': title, 'seconds': round(sum(r['wall_seconds'] for r in ran), 2)}
        if sid == 'ext-search':
            row.update(queries=rows['search'].get('queries', 0), results=rows['search'].get('results', 0), chosen=len(rows['search'].get('chosen', [])),
                       downloaded=len(rows.get('download', {}).get('downloaded', [])), **({'reused': True} if rows['search'].get('reused') else {}))
        elif sid == 'ext-scan':
            row.update(frames=rows['scan'].get('frames_scanned', 0), passing=rows.get('frames', {}).get('passing', 0), picked=rows.get('frames', {}).get('picked', 0),
                       decodeDefects=len(rows['scan'].get('decode_defects', [])))
        elif sid == 'ext-room':
            row.update(qwen=rows.get('room', {}).get('qwen') or 0, living=rows.get('room', {}).get('living_frames') or 0)
            if 'view' in rows: row.update(viewQwen=rows['view'].get('qwen') or 0, inside=bool(rows['view'].get('inside')))  # WO-163
        else:
            m = rows['photo'].get('adoption_metrics') or {}
            row.update(passed=bool(rows['photo'].get('adoption_passed')), provenance=rows['photo'].get('provenance'),
                       coverage={k: r3(v.get('coverage', 0)) for k, v in m.items()})
        stages.append(row)
    last = next((r for r in reversed(stages) if r['id'].startswith('ext-')), None)
    if last is not None and wv.get('outcome') == 'fallback': last['fallback'] = True  # the last stage that ran states the outcome
    policy = json.loads((ROOT / 'configs/automation/auto-window-adoption.json').read_text())
    out = {'outcome': wv.get('outcome'), 'reason': wv.get('reason'), 'disclosure': wv.get('disclosure'), 'minimumCoverage': policy['minimum_coverage']}
    if wv.get('outcome') == 'photo':
        spec = wv['photo']['spec']; out['photo'] = {'url': spec['url'], 'window': wv['photo']['window'], 'room': wv['photo']['room']}
    return out


def to_world(audit):
    (ox, oy), (ax, az) = audit['originPixel'], audit['scale']['meters_per_pixel_axes']
    return lambda px, py: [r3((px - ox) * ax), r3((py - oy) * az)]



def read(path):
    return json.loads(Path(path).read_bytes())


def read_ocr(run, report):
    path = run / 'ocr-result/ocr.json'
    if not path.is_file():
        path = ROOT / report['derived_cache']['ocr']['path']
    return read(path)


def selected_box(audit, size):
    sel = audit['region_selection']['selected']['box']
    box = [max(0, sel[0] - MARGIN_PX), max(0, sel[1] - MARGIN_PX), min(size[0], sel[2] + MARGIN_PX), min(size[1], sel[3] + MARGIN_PX)]
    return box


def read_values(ocr, w, box):
    inside = lambda px, py: box[0] <= px <= box[2] and box[1] <= py <= box[3]

    words = []
    for word in ocr['words']:
        xs = [p[0] for p in word['polygon']]; ys = [p[1] for p in word['polygon']]
        if not inside((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2): continue
        text = str(word.get('text', '')).strip()
        if not text: continue
        words.append({'t': text, 'b': w(min(xs), min(ys)) + w(max(xs), max(ys))})
    return {'words': words, 'count': len(words)}


def outline_values(audit, w):
    scale = audit['scale']; selected = scale.get('selected') or {}
    dimension = None
    if selected.get('pixelFrom') is not None and selected.get('center'):
        cy = selected['center'][1] if selected.get('axis') == 0 else selected['center'][0]
        if selected.get('axis') == 0:
            a, b = w(selected['pixelFrom'], cy), w(selected['pixelTo'], cy)
        else:
            a, b = w(cy, selected['pixelFrom']), w(cy, selected['pixelTo'])
        dimension = {'text': str(selected.get('text', '')), 'a': a, 'b': b, 'meters': r3(abs(selected['pixelTo'] - selected['pixelFrom']) * selected['metersPerPixel'])}
    return {'footprint': [w(*p) for p in audit['footprintPixels']], 'dimension': dimension,
            'scaleBasis': 'printed-dimension' if dimension else 'exclusive-area'}


def room_values(plan_home):
    rooms = [{'id': r['id'], 'name': r['name'], 'kind': r.get('autoKind'), 'b': [r3(v) for v in r['bounds']]} for r in plan_home['rooms']]
    walls = [{'a': [r3(v) for v in x['from']], 'b': [r3(v) for v in x['to']], 't': r3(x.get('thickness', .12)), 'h': r3(x.get('height', 2.3))} for x in plan_home['walls']]
    return {'rooms': rooms, 'walls': walls}


def opening_values(final):
    doors = [{'a': [r3(v) for v in o['from']], 'b': [r3(v) for v in o['to']]} for o in final.get('openings', []) if o.get('from') and o.get('to')]
    windows = [{'id': f.get('id'), 'p': [r3(v) for v in f['position']], 's': [r3(v) for v in f['size']], 'r': r3(f.get('rotationY', 0))}
               for f in (final.get('meshInterior') or {}).get('fixtures', []) if f.get('type') == 'window']
    return {'doors': doors, 'windows': windows}


def item(f):
    return {'id': f['id'], 'k': f['kind'], 'x': r3(f['x']), 'z': r3(f['z']), 'r': r3(f.get('rotation', 0)), 'room': f.get('room')}

def fixture_values(furnished, final, report):
    spawned = {f['id']: f for f in furnished.get('furnishings', [])}
    kept = {f['id'] for f in final.get('furnishings', [])}
    fixtures = [item(f) for f in final.get('furnishings', []) if f['id'] not in spawned]
    removed = sorted(i for i in spawned if i not in kept)
    return {'items': fixtures, 'removed': removed, **({'bathKinds': 'printed-names'} if (report.get('bath_kind_names') or {}).get('status') == 'decided' else {})}


def video_values(run, final):
    names = {r['id']: r['name'] for r in final['rooms']}
    clips = [{'room': v['room'], 'name': names.get(v['room'], v['room']), 'seconds': r3(v['endSeconds'] - v['startSeconds'])} for v in final.get('roomVideo', [])]
    samples = json.loads((run / 'video-classification/report.json').read_text()).get('samples', [])
    return {'clips': clips, 'samples': len(samples), 'qwen': len(list((run / 'video-classification').rglob('review.json')))}


def walk_values(navigation):
    walks = []
    for row in navigation.get('walks', []):
        path = [[r3(p['x']), r3(p['z'])] for p in row.get('path', [])]
        if len(path) >= 2: walks.append({'room': row['room'], 'path': path})
    reach = [r for r in navigation.get('rooms', [])]
    return {'walks': walks, 'reachable': sum(1 for r in reach if r.get('reachable')), 'rooms': len(reach), 'passed': bool(navigation.get('passed'))}


def check_values(report):
    screening = report.get('draft_screening') or {}
    issues = {}
    for e in screening.get('errors', []): issues[e.get('type', 'other')] = issues.get(e.get('type', 'other'), 0) + 1

    return {'passed': bool(screening.get('passed')), 'issues': issues}


def build_stages(run, report, plan, *, complete):
    rows = {r['stage'].removeprefix('card-reread-pass2-'): r for r in report.get('stages', [])}
    stages = []
    card = report.get('input_card') or {}
    if card.get('source') == 'vlm-card' and (complete or 'vlm-input-card' in rows):
        stages.append({'id':'card','title':'도면 입력 카드 읽기','seconds':stage_seconds(report,['vlm-input-card']),'count':card['room_names']})
    if not complete and 'entrance-strips' not in rows:
        return stages, None
    audit = read(run/'plan/plan-audit.json')
    ph = read(run/'plan/home.json')
    w = to_world(audit)
    with Image.open(plan) as sheet:
        box = selected_box(audit, sheet.size)
    geometry = (ph['floor'], w, box)
    def finished(name):
        return rows.get(name, {}).get('returncode') == 0
    for sid, title, names in STAGES:
        if sid == 'read':
            values = read_values(read_ocr(run, report), w, box)
        elif sid == 'outline':
            values = outline_values(audit, w)
        elif sid == 'rooms':
            values = room_values(ph)
            renamed = (report.get('card_label_reread') or {}).get('changed', [])
            if renamed:
                title += ' · 글자 재확인: ' + ', '.join(r['before_button']+' → '+r['button'] for r in renamed)
        elif sid == 'openings':
            if not complete and not finished('required-fixtures'):
                break
            final = read(run/('home.json' if complete else 'required-fixtures/home.json'))
            values = opening_values(final)
        elif sid == 'furniture':
            if not complete and not finished('furniture-spawns'):
                break
            furnished = read(run/'furnished/home.json')
            values = {'items': [item(f) for f in furnished.get('furnishings', [])]}
        elif sid == 'fixtures':
            values = fixture_values(furnished, final, report)
        elif sid == 'video':
            if not complete and 'navigation' not in rows:
                break
            values = video_values(run, read(run/'home.json'))
        elif sid == 'walk':
            if not complete and not finished('navigation'):
                break
            values = walk_values(read(run/'navigation.json'))
        else:
            if not complete and not finished('draft-screening'):
                break
            values = check_values(report)
        seconds = stage_seconds(report, names)
        if sid == 'rooms' and renamed:
            seconds = round(seconds + stage_seconds(report, ['card-label-reread']), 2)
        stages.append({'id': sid, 'title': title, 'seconds': seconds, **values})
    return stages, geometry


def plan_crop(plan, box):
    with Image.open(plan) as source:
        crop = source.convert('RGB').crop(tuple(box))
    if crop.width > 1400:
        crop = crop.resize((1400, round(crop.height * 1400 / crop.width)), Image.Resampling.LANCZOS)
    return crop


def export(run, published, plan, *, private=False):
    run = Path(run)
    report = json.loads((run / 'report.json').read_text())
    if report.get('status') != 'completed-needs-review':
        raise SystemExit('Run is not a completed home: ' + str(report.get('status')))
    pub = read(published)
    final = read(run/'home.json')
    stages, (_, w, box) = build_stages(run, report, plan, complete=True)
    exterior = window_view_stages(run, stages)
    automatic = pub['id'] == final.get('id')
    full = json.loads((run / 'full-report.json').read_text()) if (run / 'full-report.json').exists() else None
    floor = final['floor']
    log = {'schema': SCHEMA, 'home': pub['id'], 'title': pub.get('title', pub['id']),
           'recorded': report.get('started_at', '')[:10], 'totalSeconds': round(float((full or report).get('wall_seconds') or 0), 1),
           'source': '도면·영상에서 창밖까지 사람 손 없이 한 번에 지은 실행 기록' if automatic else '같은 도면·영상으로 오늘 생성기를 다시 돌린 실행 기록',
           'final': 'automatic' if automatic else 'published', 'exterior': exterior,
           'inputs': {'plans': 1, 'videos': len(final.get('videos', []))},
           'floor': {k: r3(floor[k]) for k in ('minX', 'minZ', 'maxX', 'maxZ', 'y')},
           'plan': {'image': f"./replay/{pub['id']}-plan.webp", 'world': w(box[0], box[1]) + w(box[2], box[3])},
           'stages': stages,
           'after': ('사람 손 없이 자동으로 완성됐어요. 도면 읽기부터 창밖까지 모두 자동 규칙으로 정했어요.' if automatic else
                     '이후 사람이 확인·보정을 거쳐 지금의 집이 됐어요. 창밖 사진, 시작 위치, 방 이름 다듬기 같은 단계예요.')}
    living = next((r for r in final['rooms'] if r.get('autoKind') == 'living'), None)
    if automatic and living: log['ending'] = {'room': living['id'], 'window': (exterior or {}).get('photo', {}).get('window')}
    checked = log
    if private:
        # Only the leaves originating in the supplied title or printed plan are exempt.
        from copy import deepcopy
        checked = deepcopy(log)
        checked['title'] = ''
        for stage in checked['stages']:
            for word in stage.get('words', []):
                word['t'] = ''
            for room in stage.get('rooms', []) if stage['id'] == 'rooms' else []:
                room['name'] = ''
            for clip in stage.get('clips', []):
                clip['name'] = ''
            if stage.get('dimension'):
                stage['dimension']['text'] = ''
            if stage['id'] == 'rooms':
                stage['title'] = stage['title'].split(' · 글자 재확인: ')[0]
    text = json.dumps(checked, ensure_ascii=False)
    hit = FORBIDDEN.search(text)
    if hit: raise SystemExit('Forbidden text in the public log: ' + hit.group(0))
    return log, plan_crop(plan, box)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', required=True); p.add_argument('--published', required=True); p.add_argument('--plan', required=True)
    p.add_argument('--output-json', type=Path, required=True); p.add_argument('--output-image', type=Path, required=True)
    a = p.parse_args()
    log, crop = export(a.run, a.published, a.plan)
    a.output_json.parent.mkdir(parents=True, exist_ok=True)
    a.output_json.write_text(json.dumps(log, ensure_ascii=False, separators=(',', ':')) + '\n')
    crop.save(a.output_image, 'WEBP', quality=82, method=6)
    print(json.dumps({'stages': [(s['id'], s['seconds']) for s in log['stages']], 'total': log['totalSeconds'], 'bytes': a.output_json.stat().st_size, 'image': list(crop.size)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
