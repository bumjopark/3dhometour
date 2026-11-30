#!/usr/bin/env python3
"""WO-143: read the room type of a window-filled frame from its neighbor frames.

Rule frozen in data/reports/work-orders/WO-143/room-rule.json before any neighbor
frame was extracted or read. The VLM reads only (one answer from a fixed list).
"""
import argparse, json, re, subprocess, sys, hashlib
from pathlib import Path
from roomtour_settings import ENV_FILE

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = ['거실', '침실', '주방', '그 밖', '모름']


def ask(image, prompt, out, config):
    """Up to two VLM tries per run. A complete earlier try is reused; failed or truncated tries stay as
    evidence and never become the result (WO-155): a rerun asks again under the next free try number."""
    def parse(dest):
        rec = json.loads((dest / 'review.json').read_text()) if (dest / 'review.json').exists() else {'status': 'failed'}
        m = re.search(r'\{.*?\}', rec.get('response') or '', re.S)
        try: ans = json.loads(m.group()) if m else None
        except ValueError: ans = None
        return rec.get('status') == 'complete' and rec.get('finish_reason') != 'length' and isinstance(ans, dict) and ans.get('room') in ANSWERS, ans
    from vlm_stages import scoped_output
    out = scoped_output(out, config, 'neighbor_type', (image, prompt))
    tries = sorted(out.parent.glob(f'{out.name}-try*'), key=lambda d: int(d.name.rsplit('try', 1)[1]))
    for dest in tries:
        ok, ans = parse(dest)
        if ok: return ans, int(dest.name.rsplit('try', 1)[1]), str(dest.relative_to(ROOT))
    first = max([int(d.name.rsplit('try', 1)[1]) for d in tries] + [0]) + 1
    for attempt in (first, first + 1):
        dest = out.parent / f'{out.name}-try{attempt}'
        subprocess.run([sys.executable, 'scripts/vlm_review.py', '--config-file', config, '--image', str(Path(image).resolve().relative_to(ROOT)),
                        '--prompt-file', str(Path(prompt).resolve().relative_to(ROOT)), '--output', str(dest.relative_to(ROOT)), '--max-tokens', '200', '--stage', 'neighbor_type'],
                       cwd=ROOT, check=False, capture_output=True)
        ok, ans = parse(dest)
        if ok: return ans, attempt, str(dest.relative_to(ROOT))
    return {'room': '모름', 'evidence': 'read failed twice'}, attempt, str(dest.relative_to(ROOT))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rule', type=Path, required=True); p.add_argument('--scan', type=Path, required=True)
    p.add_argument('--passing', type=Path, required=True, help='JSON list of {youtubeId, seconds} in WO-139 order')
    p.add_argument('--model-config', default=str(ENV_FILE)); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    rule = json.loads(a.rule.read_text()); prompt = ROOT / rule['qwen_prompt']['path']
    if hashlib.sha256(prompt.read_bytes()).hexdigest() != rule['qwen_prompt']['sha256']: raise ValueError('Prompt differs from the frozen rule')
    out = a.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    result = json.loads((a.scan / 'result/result.json').read_text()) if (a.scan / 'result/result.json').exists() else {}
    if result.get('status') != 'completed': raise SystemExit(f'{a.scan}: scan job not completed ({result.get("status")})')  # WO-155
    rep = json.loads((a.scan / 'result/analysis/report.json').read_text())
    frames = {(v['youtubeId'], float(s['seconds'])): {**s, 'folder': str(a.scan / 'result/analysis')} for v in rep['videos'] for s in v['saved']}
    limit = rule['qwen_input_filter']['maximum']; reads = {}
    passing = json.loads(a.passing.read_text()); rows = []
    for f in passing:
        neigh = []
        for off in rule['neighbor_offsets_seconds']:
            key = (f['youtubeId'], float(f['seconds'] + off)); s = frames.get(key)
            if s is None: neigh.append({'offset': off, 'status': 'outside-video-or-missing'}); continue
            if s['frame_fill'] > limit: neigh.append({'offset': off, 'seconds': key[1], 'fill': round(s['frame_fill'], 3), 'status': 'window-fills-frame'}); continue
            if key not in reads:
                ans, attempts, record = ask(Path(s['folder']) / s['frame'], prompt, out / f"{key[0]}-{int(key[1]):05d}", a.model_config)
                reads[key] = {'answer': ans, 'attempts': attempts, 'record': record}
            neigh.append({'offset': off, 'seconds': key[1], 'fill': round(s['frame_fill'], 3), 'status': 'read', **reads[key]})
        counts = {k: sum(1 for n in neigh if n.get('answer', {}).get('room') == k) for k in ANSWERS}
        living = counts['거실'] >= 2 and all(counts[k] <= counts['거실'] for k in ANSWERS if k not in ('거실', '모름'))
        rows.append({**f, 'neighbors': neigh, 'counts': counts, 'living': living})
        print(json.dumps({'frame': [f['youtubeId'], f['seconds']], 'counts': counts, 'living': living}, ensure_ascii=False), flush=True)
    chosen = next((r for r in rows if r['living']), None)
    doc = {'rule': str(a.rule), 'rule_sha256': hashlib.sha256(a.rule.read_bytes()).hexdigest(), 'frames': rows,
           'living_frames': sum(r['living'] for r in rows), 'qwen_reads': len(reads), 'chosen': chosen and {k: chosen[k] for k in ('youtubeId', 'seconds')}}
    (out / 'room-reading.json').write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps({'living_frames': doc['living_frames'], 'reads': len(reads), 'chosen': doc['chosen']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
