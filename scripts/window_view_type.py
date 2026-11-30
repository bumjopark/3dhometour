#!/usr/bin/env python3
"""WO-163: read whether a window-view frame was taken from inside a home (the VLM reads only).

Rule: configs/automation/window-view-type.json (prompt hash checked). One answer from a fixed
list per frame; a failed or unparsable read is retried once and otherwise counts as 모름.
Usage (validation): window_view_type.py --frames FRAMES.json --model-config PATH --output DIR
  FRAMES.json: [{"image": path, ...any labels...}]; writes DIR/view-type.json
"""
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path
from roomtour_settings import ENV_FILE

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / 'configs/automation/window-view-type.json'


def load(path=RULE):
    rule = json.loads(Path(path).read_text()); prompt = ROOT / rule['qwen_prompt']['path']
    if hashlib.sha256(prompt.read_bytes()).hexdigest() != rule['qwen_prompt']['sha256']: raise ValueError('Prompt differs from the frozen rule')
    return rule


def read_view(image, out, config, rule):
    """(answer dict, attempt, record folder). A complete earlier try is reused; failures stay as evidence."""
    answers = rule['answers']
    def parse(dest):
        rec = json.loads((dest / 'review.json').read_text()) if (dest / 'review.json').exists() else {'status': 'failed'}
        m = re.search(r'\{.*?\}', rec.get('response') or '', re.S)
        try: ans = json.loads(m.group()) if m else None
        except ValueError: ans = None
        return rec.get('status') == 'complete' and rec.get('finish_reason') != 'length' and isinstance(ans, dict) and ans.get('view') in answers, ans
    from vlm_stages import scoped_output
    out = scoped_output(Path(out).resolve(), config, 'window_scene', (image, ROOT / rule['qwen_prompt']['path']))
    tries = sorted(out.parent.glob(f'{out.name}-try*'), key=lambda d: int(d.name.rsplit('try', 1)[1]))
    for dest in tries:
        ok, ans = parse(dest)
        if ok: return ans, int(dest.name.rsplit('try', 1)[1]), str(dest.relative_to(ROOT))
    first = max([int(d.name.rsplit('try', 1)[1]) for d in tries] + [0]) + 1
    for attempt in (first, first + 1):
        dest = out.parent / f'{out.name}-try{attempt}'
        subprocess.run([sys.executable, 'scripts/vlm_review.py', '--config-file', config, '--image', str(Path(image).resolve().relative_to(ROOT)),
                        '--prompt-file', rule['qwen_prompt']['path'], '--output', str(dest.relative_to(ROOT)), '--max-tokens', str(rule['max_tokens']), '--stage', 'window_scene'],
                       cwd=ROOT, check=False, capture_output=True)
        ok, ans = parse(dest)
        if ok: return ans, attempt, str(dest.relative_to(ROOT))
    return {'view': '모름', 'evidence': 'read failed twice'}, attempt, str(dest.relative_to(ROOT))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--frames', type=Path, required=True); p.add_argument('--model-config', default=str(ENV_FILE)); p.add_argument('--output', type=Path, required=True)
    p.add_argument('--rule', type=Path, default=RULE)
    a = p.parse_args(); rule = load(a.rule); out = a.output.resolve(); out.mkdir(parents=True, exist_ok=True); rows = []
    for i, f in enumerate(json.loads(a.frames.read_text())):
        ans, attempt, record = read_view(ROOT / f['image'], out / f'frame-{i:03d}', a.model_config, rule)
        rows.append({**f, 'answer': ans, 'attempts': attempt, 'record': record, 'adopt': ans.get('view') == rule['adopt_answer']})
        print(json.dumps({'frame': i, 'view': ans.get('view')}, ensure_ascii=False), flush=True)
    (out / 'view-type.json').write_text(json.dumps({'rule': str(a.rule), 'rows': rows}, ensure_ascii=False, indent=1) + '\n')


if __name__ == '__main__':
    main()
