"""Reconcile a model card with observed printed labels, without changing geometry."""
import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re
from PIL import Image
from card_cell_reread import match_names
from card_room_names import compact
from room_dictionary import classify
import vlm_review as qr

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / 'configs/automation/card-label-reread.json'
CODE_PATHS = ['scripts/card_label_reread.py', 'scripts/card_cell_reread.py', 'scripts/auto_plan.py',
              'configs/automation/card-label-reread.json', 'configs/evaluation/card-label-reread-question.txt']

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value): Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
def base(name): return re.sub(r'\d+', '', compact(name))

def candidates(card_names, home, duplicate_base_only=False):
    missing, unused = match_names(card_names, home)
    stems = {base(home['rooms'][i]['name']) for i in unused}
    rooms = [r for r in home['rooms'] if base(r['name']) in stems]
    if duplicate_base_only:
        rooms = [r for r in rooms if sum(base(s['name']) == base(r['name']) for s in home['rooms']) > 1]
    return missing, rooms

def crop_box(label, size, margin):
    boxes = label.get('sourceLabelBoxes', [])
    if not boxes or any(len(b) != 4 or any(not isinstance(x, (int, float)) or not math.isfinite(x) for x in b)
                        or b[2] <= b[0] or b[3] <= b[1] for b in boxes): return None
    box = [max(0, math.floor(min(b[0] for b in boxes) - margin)),
           max(0, math.floor(min(b[1] for b in boxes) - margin)),
           min(size[0], math.ceil(max(b[2] for b in boxes) + margin)),
           min(size[1], math.ceil(max(b[3] for b in boxes) + margin))]
    return box if box[2] > box[0] and box[3] > box[1] else None

def parse(record, choices):
    if record.get('status') != 'complete' or record.get('finish_reason') == 'length': return None
    try: answer = json.loads(record.get('response', ''))
    except (ValueError, TypeError): return None
    if not isinstance(answer, dict) or set(answer) != {'name'}: return None
    return answer['name'] if isinstance(answer['name'], str) and answer['name'] in choices else None

def reconcile(plan, home, audit, card, model_config, output):
    report = {'enabled': False, 'queried': [], 'changed': [], 'skipped': [], 'model_called': False}
    if not card or not model_config:
        report['reason'] = 'no-accepted-model-card'; return home, audit, report
    policy = json.loads(POLICY.read_text()); report['enabled'] = bool(policy['enabled'])
    if not policy['enabled']:
        report['reason'] = 'policy-disabled'; return home, audit, report
    missing, rooms = candidates(card['room_names'], home, policy['duplicate_base_only'])
    report.update(missing_names=missing, surplus_rooms=[{'room':r['id'], 'button':r['name']} for r in rooms])
    if not missing or not rooms:
        report['reason'] = 'no-missing-name-or-no-surplus-room'; return home, audit, report
    out = Path(output); out.mkdir(parents=True, exist_ok=False)
    plan = Path(plan); image = Image.open(plan).convert('RGB')
    if sha(plan) != audit['source_plan_sha256']: raise ValueError('Label source plan differs from the audit')
    question_path = ROOT / policy['prompt']; question = question_path.read_text().strip()
    if sha(question_path) != policy['prompt_sha256']: raise ValueError('Frozen label question changed')
    items = []
    for room in rooms:
        labels = [l for l in audit['labels'] if l.get('room_id', l['id']) == room['id']]
        box = crop_box(labels[0], image.size, policy['margin_px']) if len(labels) == 1 else None
        if box is None:
            report['skipped'].append({'room':room['id'], 'button':room['name'], 'reason':'no-unique-printed-label-box'}); continue
        tile = image.crop(box); tile = tile.resize((tile.width * policy['enlarge'], tile.height * policy['enlarge']), Image.Resampling.LANCZOS)
        path = out / (room['id'] + '.png'); tile.save(path)
        choices = list(dict.fromkeys([base(room['name']), *missing]))
        items.append({'room':room['id'], 'button':room['name'], 'box':box, 'source_boxes':labels[0]['sourceLabelBoxes'],
                      'image':str(path), 'choices':choices, 'prompt':question.replace('{{candidates}}', json.dumps(choices, ensure_ascii=False))})
    if items:
        config = qr.load_config(model_config)
        if config.provider != 'openai': raise qr.SafeError('Card label reread requires the card OpenAI provider')
        from vlm_stages import select
        config, max_tokens, stage_info = select(config, 'card_label_reread', policy['max_output_tokens'])
        report.update(model=config.model, reasoning_effort=config.reasoning_effort, **stage_info)
        def ask(item):
            path = Path(item['image']); raw = path.read_bytes(); encoded, mime, dimensions = qr.encode_image(raw, policy['image_mode'])
            evidence = [{'path':str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
                         'sha256':sha(path), 'bytes':len(raw), 'sent_dimensions':dimensions, 'image_mode':policy['image_mode'],
                         'sent_sha256':hashlib.sha256(encoded).hexdigest()}]
            record = qr.review(config, item['prompt'], evidence, ['data:' + mime + ';base64,' + base64.b64encode(encoded).decode('ascii')],
                               max_tokens, policy['image_mode'], cache=None, stage='card_label_reread')
            response = out / (item['room'] + '-answer.json'); save(response, record)
            return {**item, 'answer':parse(record, item['choices']), 'response_file':str(response),
                    'status':record.get('status'), 'estimated_cost_usd':record.get('estimated_cost_usd')}
        with ThreadPoolExecutor(max_workers=policy['max_concurrency']) as pool: report['queried'] = list(pool.map(ask, items))
        report['model_called'] = True
    result, revised = deepcopy(home), deepcopy(audit)
    for name in dict.fromkeys(missing):
        hits = [r for r in report['queried'] if r['answer'] == name]
        if len(hits) != 1:
            if hits: report['skipped'].append({'name':name, 'reason':'multiple-rooms-selected-name', 'rooms':[r['room'] for r in hits]})
            continue
        hit = hits[0]; kind = classify(name)
        if kind['status'] != 'room':
            report['skipped'].append({'room':hit['room'], 'button':hit['button'], 'reason':'unrecognized-room-kind'}); continue
        room = next(r for r in result['rooms'] if r['id'] == hit['room'])
        room.update(name=name, autoKind=kind['kind'])
        for label in revised['labels']:
            if label.get('room_id', label['id']) == room['id']: label.update(name=name, kind=kind['kind'])
        for r in revised.get('rooms', []):
            if r['id'] == room['id']: r['name'] = name
        report['changed'].append({'room':room['id'], 'before_button':hit['button'], 'button':name, 'kind':kind['kind']})
    # Only name/kind semantics may change; geometry and identity are immutable.
    stripped = deepcopy(result)
    for a, b in zip(home['rooms'], stripped['rooms']):
        b['name'] = a['name']; b['autoKind'] = a['autoKind']
    if stripped != home: raise ValueError('Label reread changed geometry or non-label fields')
    report.update(reason='changed' if report['changed'] else 'held', policy_sha256=sha(POLICY), prompt_sha256=sha(question_path),
                  geometry_unchanged=True)
    save(out / 'report.json', report)
    return result, revised, report
