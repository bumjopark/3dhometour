"""Optional original-plan input card. No geometry, truth cards or video models are read."""
import argparse, base64, hashlib, json, os, re, time
from pathlib import Path
import vlm_review as qr

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / 'configs/automation/vlm-input-card.json'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p, value): Path(p).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')

def parse(record):
    if record.get('status') != 'complete' or record.get('finish_reason') == 'length': return None
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', record.get('response', '').strip())
    try: value = json.loads(text)
    except (ValueError, TypeError): return None
    if not isinstance(value, dict): return None
    names = value.get('room_names')
    if not isinstance(names, list) or not 1 <= len(names) <= 64 or any(not isinstance(n, str) or not n.strip() or len(n) > 80 for n in names): return None
    baths = value.get('bathrooms', [])
    if not isinstance(baths, list) or len(baths) > 32: return None
    for b in baths:
        if not isinstance(b, dict) or not isinstance(b.get('name'), str) or not b['name'].strip() or len(b['name']) > 80 or b.get('water_kind') not in ('bathtub', 'shower', 'unknown'): return None
    # Keep repeated printed names: identity must never be inferred from list order.
    return {'room_names': names, 'bathrooms': [{k:b[k] for k in ('name','water_kind')} for b in baths]}

def write_card(meta, model_config, output, *, source_plan=None, cache=None,
               image_source='full-sheet', source_box=None, max_attempts=None):
    """Return (card, audit); existing manifest fields always win, including empty lists."""
    if 'room_names' in meta or 'bathrooms' in meta:
        return None, {'source':'manifest', 'model_called':False, 'room_names':len(meta.get('room_names', []))}
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    policy = json.loads(POLICY.read_text()); prompt_path = ROOT / policy['prompt']
    if sha(prompt_path) != policy['prompt_sha256']: raise ValueError('Frozen card question changed')
    config = qr.load_config(model_config)
    if config.provider != 'openai': raise qr.SafeError('The optional card stage requires the OpenAI provider')
    from vlm_stages import select
    config, max_tokens, stage_info = select(config, 'input_card', policy['max_output_tokens'])
    path = Path(source_plan or ROOT / meta['plan']).resolve()
    if not path.is_relative_to(ROOT): raise ValueError('Card source must be a project original')
    original = path.read_bytes(); encoded, mime, dimensions = qr.encode_image(original, policy['image_mode'])
    evidence = [{'path':str(path.relative_to(ROOT)), 'sha256':sha(path), 'bytes':len(original), 'sent_dimensions':dimensions,
                 'image_mode':policy['image_mode'], 'sent_sha256':hashlib.sha256(encoded).hexdigest()}]
    images = ['data:' + mime + ';base64,' + base64.b64encode(encoded).decode('ascii')]
    limit = 1 + policy['invalid_answer_retries'] if max_attempts is None else max_attempts
    if type(limit) is not int or not 1 <= limit <= 2: raise ValueError('Card questions are bounded to two attempts')
    origin = {'image_source':image_source, 'source_box':source_box or [0,0,*dimensions],
              'image_sha256':sha(path), 'crop_sha256':sha(path) if image_source=='selected-figure' else None}
    attempts = []; began = time.monotonic(); answer = None
    for attempt in range(limit):
        record = qr.review(config, prompt_path.read_text(), evidence, images, max_tokens, policy['image_mode'], cache=cache if attempt == 0 else None, stage='input_card')
        response = out / f'answer-{attempt+1:02d}.json'; save(response, record)
        answer = parse(record)
        attempts.append({'response':str(response.relative_to(ROOT)), 'response_sha256':sha(response), 'valid':answer is not None,
                         'status':record.get('status'), 'cache':record.get('cache'), 'estimated_cost_usd':record.get('estimated_cost_usd')})
        if answer is not None: break
    audit = {'source':'vlm-card' if answer else 'no-card-fallback', 'model_called':True, 'model':config.model,
             'reasoning_effort':config.reasoning_effort, 'prompt_sha256':sha(prompt_path), 'policy_sha256':sha(POLICY),
             'attempts':attempts, 'wall_seconds':time.monotonic()-began, 'room_names':len(answer['room_names']) if answer else 0,
             **origin, 'question_count':len(attempts), **stage_info}
    card = {**(answer or {'room_names':[], 'bathrooms':[]}), 'source':'vlm-card', 'model':config.model,
            'reasoning_effort':config.reasoning_effort, 'prompt_sha256':sha(prompt_path), 'response_file':attempts[-1]['response'],
            'status':'accepted' if answer else 'invalid-fallback', **origin, 'question_count':len(attempts)}
    save(out / 'auto-card.json', card); save(out / 'report.json', audit)
    return (card if answer else None), audit

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--card-model-config',required=True); p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); _,audit=write_card(json.loads(a.manifest.read_text()),a.card_model_config,a.output)
    print(json.dumps(audit,ensure_ascii=False))
if __name__=='__main__': main()
