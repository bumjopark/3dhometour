#!/usr/bin/env python3
"""WO-159: automatic window view for one generated home (no human step).

Runs after generate_home.py on its output folder, under the frozen rule
configs/automation/auto-window-view.json. Each stage is timed for the build replay:
  search    same-complex videos (frozen WO-139 queries and selection)
  download  the chosen videos (yt-dlp, at most 720p, untrusted folder)
  scan      GPU frame scan of the own and same-complex videos (WO-139 detector)
  frames    frozen frame criterion (photo-frame-fill.json)
  neighbors GPU scan of the neighbour times and the passing frames (separate masks)
  room      the VLM (GPT, vlm_review.py) reads the neighbour frames (frozen WO-143 room rule)
  photo     the living frame on the largest living-room window (WO-143 hole rule),
            measured with the recalibrated adoption policy (auto-window-adoption.json)
The outcome is a window photo for this run home, or the example fallback. Either way
the reason and disclosure are recorded. Nothing here asks a person.
Usage: auto_window_view.py --run RUN --manifest MANIFEST --model-config PATH [--gpu 1]
"""
import argparse, hashlib, json, math, re, subprocess, sys, time
from pathlib import Path
from roomtour_settings import ENV_FILE, nonnegative_gpu, window_video_directory

import cv2
from youtube_input import YTDLP, download_command
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
RULE = ROOT / 'configs/automation/auto-window-view.json'
VIEW_RULE = ROOT / 'configs/automation/window-view-type.json'


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p, v): Path(p).write_text(json.dumps(v, ensure_ascii=False, indent=1) + '\n')


def search_youtube(query, count):
    return subprocess.run([*YTDLP, '--flat-playlist', '-J', f'ytsearch{count}:{query}'],
                          cwd=ROOT, capture_output=True, text=True)


def complex_name(title):
    """The manifest title before the first ' · ', without a trailing type such as 84A."""
    return re.sub(r'\s*\d{2,3}[A-Za-z]?\d?$', '', title.split(' · ')[0]).strip()


def name_match(name, text):
    compact = re.sub(r'\s+', '', name); words = [w for w in name.split() if len(w) >= 3]
    flat = re.sub(r'\s+', '', text or '')
    return bool(compact) and compact in flat or sum(w in (text or '') for w in words) >= 2


def select_videos(entries, name, existing, selection):
    """WO-139 selection: interior titles only, 60-2400 s, the complex named, new ids, 84 first."""
    rows, seen = [], set()
    for e in entries:
        vid, title, desc = e.get('id'), e.get('title') or '', e.get('description') or ''
        if not vid or vid in seen: continue
        seen.add(vid)
        reason = None
        if vid in existing: reason = 'already an input video'
        elif any(w in title for w in selection['excluded_title_words']): reason = 'excluded title word'
        elif not (selection['minimum_seconds'] <= (e.get('duration') or 0) <= selection['maximum_seconds']): reason = 'duration outside 60-2400 s'
        elif not name_match(name, title + ' ' + desc): reason = 'complex not named in title or description'
        rows.append({'id': vid, 'title': title, 'duration': e.get('duration'), 'query': e.get('_query'), 'query_index': e.get('query_index'), 'rank': e.get('_rank'),
                     'same_type_in_title': '84' in title, 'rejected': reason})
    ok = [r for r in rows if not r['rejected']]
    ok.sort(key=lambda r: (not r['same_type_in_title'], r['query_index'] or 99, r['rank'] or 99))
    return ok[:selection['per_complex_max']], rows


def run(cmd, log):
    with open(log, 'w') as f:
        return subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode


def living_room(home):
    return next((r for r in home['rooms'] if r.get('autoKind') == 'living'), None)


def largest_living_window(home, room):
    b = room['bounds']
    wins = [w for w in (home.get('meshInterior') or {}).get('fixtures', []) if w.get('type') in ('window', 'living-window')
            and b[0] - .2 <= w['position'][0] <= b[2] + .2 and b[1] - .2 <= w['position'][2] <= b[3] + .2]
    return max(wins, key=lambda w: (w['size'][0] * w['size'][1], w['id'])) if wins else None


def build_photo(frame, outdoor, private, rule, home, window, room, source, seconds, provenance, out, adoption, start=None):
    """WO-143 hole rule (own pixels only, privacy stays removed) and single-photo projection."""
    image = cv2.imread(str(frame)); outdoor = cv2.imread(str(outdoor), 0) > 0; private = cv2.imread(str(private), 0) > 0
    h, w = outdoor.shape; radius = max(1, round(w * 0.015))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    closed = cv2.morphologyEx(outdoor.astype(np.uint8), cv2.MORPH_CLOSE, kernel) > 0
    after = closed & ~private
    ys, xs = np.nonzero(after); x0, x1, y0, y1 = int(xs.min()), int(xs.max() + 1), int(ys.min()), int(ys.max() + 1)
    alpha = np.clip(cv2.distanceTransform(after.astype(np.uint8), cv2.DIST_L2, 3) / 8, 0, 1)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB); rgb[~after] = 0
    rgba = np.dstack((rgb, np.rint(alpha * 255).astype(np.uint8)))[y0:y1, x0:x1]
    (out / 'visual/outside').mkdir(parents=True, exist_ok=True)
    tmp = out / 'tmp.webp'; Image.fromarray(rgba).save(tmp, 'WEBP', quality=86, method=6)
    digest = sha(tmp); name = f"{home['id']}-window-{digest[:12]}.webp"; dest = out / 'visual/outside' / name; tmp.rename(dest)
    proj = rule['photo']['projection']; focal = math.tan(math.radians(proj['assumed_vertical_fov_degrees'] / 2))
    spec = {'tanHorizontal': focal * (x1 - x0) / h, 'tanVertical': focal * (y1 - y0) / h, 'horizonUV': proj['horizon_uv'],
            'sameUnit': 'unknown' if provenance == 'own-video' else False, 'url': '/visual/outside/' + name, 'source': source,
            'sourceSeconds': [seconds], 'anchor': [window['position'][0], window['position'][2]], 'radius': proj['radius_m'],
            'feather': proj['feather'], 'comparisonOnly': False, 'provenance': provenance, 'disclosure': rule['disclosure'][provenance]}
    from photo_adoption import projected_alpha, components
    ang = window.get('rotationY', 0); metrics = {}
    # WO-166: the start is the pose the viewer will use once this photo is adopted (window_start_pose.mjs).
    start_cam = [start['x'], start['z']] if start else room['spawn']
    for pose, cam in {'start': start_cam, 'near': [window['position'][0] + math.sin(ang), window['position'][2] + math.cos(ang)]}.items():
        al = projected_alpha(Image.open(dest), window, spec, home, cam, adoption['grid'])
        metrics[pose] = {**components(al >= adoption['alpha_threshold']), 'mean_alpha': float(al.mean())}
    passed = (min(m['coverage'] for m in metrics.values()) >= adoption['minimum_coverage'] and
              min(m['largest_fraction'] for m in metrics.values()) >= adoption['minimum_largest_fraction'] and
              max(m['detached_pieces'] for m in metrics.values()) <= adoption['maximum_detached_pieces'])
    return {'asset': str(dest.relative_to(ROOT)), 'asset_sha256': sha(dest), 'crop_pixels': [x0, y0, x1, y1], 'closing_radius_px': radius,
            'spec': spec, 'window': window['id'], 'room': room['id'], 'adoption_metrics': metrics, 'adoption_passed': bool(passed), 'generative_fill': False,
            'start_pose': start or {'status': 'stored', 'x': room['spawn'][0], 'z': room['spawn'][1]}}


def adoption_start(home_path, room, window):
    """WO-166: the start the viewer uses once a photo is adopted (viewer/src/window-start.js);
    the stored start when no window-facing start exists or the tool fails."""
    r = subprocess.run(['scripts/with-node.sh', 'node', 'scripts/window_start_pose.mjs', str(home_path), room['id'], window['id']], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return {'status': 'stored', 'reason': (r.stderr or 'no output')[-300:], 'x': room['spawn'][0], 'z': room['spawn'][1]}
    return json.loads(r.stdout.strip().splitlines()[-1])


def choose_inside(reading, out, model_config, dest=None):
    """WO-163: the first living-room frame (WO-143 order) that the VLM reads as taken from inside a home.
    Reads the saved frames of out/neighbor-scan; writes the reads to dest (default out/view-type)."""
    from window_view_type import load as load_view, read_view
    rule = load_view(VIEW_RULE); folder = out / 'neighbor-scan/result/analysis'; nscan = json.loads((folder / 'report.json').read_text())
    dest = dest or out / 'view-type'; dest.mkdir(parents=True, exist_ok=True); views = []; chosen = None
    for f in (r for r in reading['frames'] if r['living']):
        saved = next(s for v in nscan['videos'] if v['youtubeId'] == f['youtubeId'] for s in v['saved'] if float(s['seconds']) == float(f['seconds']))
        ans, attempt, record = read_view(folder / saved['frame'], dest / f"{f['youtubeId']}-{int(f['seconds']):05d}", model_config, rule)
        views.append({'youtubeId': f['youtubeId'], 'seconds': f['seconds'], 'answer': ans, 'attempts': attempt, 'record': record})
        if ans.get('view') == rule['adopt_answer']: chosen = {'youtubeId': f['youtubeId'], 'seconds': f['seconds']}; break
    dump(dest / 'view-type.json', {'rule': str(VIEW_RULE.relative_to(ROOT)), 'reads': views, 'chosen': chosen})
    return chosen, views


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True); p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--model-config', default=str(ENV_FILE)); p.add_argument('--gpu', type=nonnegative_gpu)
    p.add_argument('--reuse-search', type=Path, help='WO-163: search/selection.json of an earlier run of the same home; its chosen videos are used without a new search')
    p.add_argument('--vlm-cache', type=Path, help='Optional per-call VLM cache; empty folder for first-run evaluation')
    a = p.parse_args()
    from vlm_review import configure_cache
    configure_cache(a.vlm_cache)
    run_dir = a.run.resolve(); out = run_dir / 'window-view'; out.mkdir(exist_ok=False)
    rule = json.loads(RULE.read_text()); adoption_path = ROOT / rule['adoption']['policy']
    if sha(adoption_path) != rule['adoption']['policy_sha256']: raise SystemExit('Adoption policy differs from the frozen rule')
    adoption = json.loads(adoption_path.read_text()); crit = json.loads((ROOT / 'configs/automation/photo-frame-fill.json').read_text())
    meta = json.loads(a.manifest.read_text()); home = json.loads((run_dir / 'home.json').read_text())
    report = {'rule': str(RULE.relative_to(ROOT)), 'rule_sha256': sha(RULE), 'home': home['id'], 'stages': [], 'outcome': None}
    def stage(name, began, **extra):
        row = {'stage': name, 'wall_seconds': round(time.monotonic() - began, 2), **extra}; report['stages'].append(row); dump(out / 'report.json', report); return row
    def finish(outcome, reason, **extra):
        report.update(outcome=outcome, reason=reason, disclosure=rule['disclosure']['fallback'] if outcome == 'fallback' else extra.get('photo', {}).get('spec', {}).get('disclosure'), **extra)
        report['wall_seconds'] = round(sum(s['wall_seconds'] for s in report['stages']), 1); dump(out / 'report.json', report)
        print(json.dumps({'outcome': outcome, 'reason': reason, 'wall_seconds': report['wall_seconds']}, ensure_ascii=False)); return 0

    # Search.
    t = time.monotonic(); name = complex_name(meta['title']); search = rule['sources']['search']; entries = []
    (out / 'search').mkdir()
    if a.reuse_search:
        # Same home again: reuse the earlier chosen videos so the result does not drift with YouTube search (WO-160, WO-161).
        earlier = json.loads(a.reuse_search.read_text())
        if earlier.get('complex') != name: raise SystemExit('The reused search belongs to another complex')
        chosen = earlier['chosen']
        stage('search', t, complex=name, reused=str(a.reuse_search), chosen=[c['id'] for c in chosen])
        dump(out / 'search/selection.json', {**earlier, 'reused_from': str(a.reuse_search)})
    for qi, template in enumerate([] if a.reuse_search else search['queries'], 1):
        q = template.format(complex=name); dest = out / 'search' / f'query-{qi:02d}.json'
        r = search_youtube(q, search['per_query'])
        doc = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {'entries': [], 'error': r.stderr[-300:]}
        dest.write_text(json.dumps(doc, ensure_ascii=False) + '\n')
        for rank, e in enumerate(doc.get('entries') or [], 1): entries.append({**e, '_query': q, '_rank': rank, 'query_index': qi})
    if not a.reuse_search:
        own = {v['youtubeId'] for v in meta['videos']}
        chosen, rows = select_videos(entries, name, own, search['selection'])
        stage('search', t, complex=name, queries=len(search['queries']), results=len(entries), chosen=[c['id'] for c in chosen], rejected=sum(1 for r in rows if r['rejected']))
        dump(out / 'search/selection.json', {'complex': name, 'rows': rows, 'chosen': chosen})
    # Download.
    t = time.monotonic(); videos = [{'youtubeId': v['youtubeId'], 'path': ROOT / v['path'], 'provenance': 'own-video'} for v in meta['videos']]
    cache = window_video_directory()
    for c in chosen:
        height = rule['sources']['download_max_height']
        folder = cache / home['id'] / c['id']; folder.mkdir(parents=True, exist_ok=True); dest = folder / f"{c['id']}-{height}p.mp4"
        if not dest.exists():
            run(download_command(c['id'], height, dest), out / f"download-{c['id']}.log")
        if dest.exists(): videos.append({'youtubeId': c['id'], 'path': dest, 'provenance': 'same-complex', 'sha256': sha(dest)})
    stage('download', t, downloaded=[v['youtubeId'] for v in videos if v['provenance'] == 'same-complex'], failed=[c['id'] for c in chosen if not any(v['youtubeId'] == c['id'] for v in videos)])
    # GPU frame scan. The scan tool names videos by file stem, so the own videos are linked under their YouTube ids.
    t = time.monotonic(); links = out / 'videos'; links.mkdir()
    for v in videos:
        link = links / f"{v['youtubeId']}.mp4"; link.hardlink_to(Path(v['path']).resolve()); v['link'] = link
    size = str(rule['frames']['scan_max_dimension'])
    gpu_args = ['--gpu',str(a.gpu)] if a.gpu is not None else []
    code = run([sys.executable, 'scripts/scan_window_frames.py', '--videos', *[str(v['link']) for v in videos], *gpu_args, '--output', str(out / 'scan'), '--prefilter-fill', '0.55',
                '--scan-max-dimension', size], out / 'scan.log')
    scan_ok = code == 0 and (out / 'scan/result/analysis/report.json').exists()
    scan = json.loads((out / 'scan/result/analysis/report.json').read_text()) if scan_ok else {'videos': []}
    decode = [{'youtubeId': v['youtubeId'], 'duration_seconds': v.get('duration_seconds'), 'frames_scanned': v.get('frames_scanned'),
               'decoded_ratio': round((v.get('frames_scanned') or 0) / max(1, v.get('duration_seconds') or 1), 3)} for v in scan['videos']]
    defects = [d for d in decode if d['decoded_ratio'] < .5]
    stage('scan', t, status='completed' if scan_ok else 'failed', frames_scanned=sum(v.get('frames_scanned') or 0 for v in scan['videos']), decode=decode, decode_defects=defects)
    if not scan_ok: return finish('fallback', 'GPU frame scan failed', decode=decode)
    # Frame criterion.
    t = time.monotonic(); prov = {v['youtubeId']: v['provenance'] for v in videos}; passing = []
    for v in scan['videos']:
        for s in v['saved']:
            if s['frame_fill'] >= crit['minimum_frame_fill'] and s['sharpness'] >= crit['minimum_sharpness']:
                passing.append({'youtubeId': v['youtubeId'], 'seconds': float(s['seconds']), 'fill': s['frame_fill'], 'sharpness': s['sharpness'], 'duration': v.get('duration_seconds')})
    passing.sort(key=lambda f: -f['fill'] * f['sharpness']); picked = []
    for f in passing:
        if any(f['youtubeId'] == q['youtubeId'] and abs(f['seconds'] - q['seconds']) < 5 for q in picked): continue
        picked.append(f)
        if len(picked) >= rule['frames']['maximum_passing']: break
    stage('frames', t, saved=sum(len(v['saved']) for v in scan['videos']), passing=len(passing), picked=len(picked))
    if not picked: return finish('fallback', 'no frame passed the window-view criterion' + (' (decode defects recorded)' if defects else ''), decode=decode)
    # Neighbour scan (separate masks), then the frozen room rule.
    t = time.monotonic(); room_rule = json.loads((ROOT / rule['room']['rule'].split(' ')[0]).read_text()); times = {}
    for f in picked:
        for off in [0, *room_rule['neighbor_offsets_seconds']]:
            s = f['seconds'] + off
            if 0 <= s <= (f['duration'] or 1e9): times.setdefault(f['youtubeId'], set()).add(s)
    dump(out / 'neighbor-times.json', {k: sorted(v) for k, v in times.items()})
    used = [v for v in videos if v['youtubeId'] in times]
    code = run([sys.executable, 'scripts/scan_window_frames.py', '--videos', *[str(v['link']) for v in used], *gpu_args, '--output', str(out / 'neighbor-scan'),
                '--times-json', str(out / 'neighbor-times.json'), '--scan-max-dimension', size], out / 'neighbor-scan.log')
    stage('neighbors', t, status='completed' if code == 0 else 'failed', times=sum(len(v) for v in times.values()))
    if code != 0: return finish('fallback', 'neighbour frame scan failed')
    t = time.monotonic(); dump(out / 'passing.json', [{'youtubeId': f['youtubeId'], 'seconds': f['seconds']} for f in picked])
    code = run([sys.executable, 'scripts/neighbor_room_type.py', '--rule', str(ROOT / rule['room']['rule'].split(' ')[0]), '--scan', str(out / 'neighbor-scan'),
                '--passing', str(out / 'passing.json'), '--model-config', a.model_config, '--output', str(out / 'room-reading')], out / 'room-reading.log')
    reading = json.loads((out / 'room-reading/room-reading.json').read_text()) if (out / 'room-reading/room-reading.json').exists() else None
    stage('room', t, status='completed' if reading else 'failed', qwen=reading and reading['qwen_reads'], living_frames=reading and reading['living_frames'])
    if not reading or not reading['chosen']: return finish('fallback', 'no passing frame was read as the living room', decode=decode)
    ch = reading['chosen']
    view_rule = json.loads(VIEW_RULE.read_text())
    if view_rule.get('enabled'):
        # WO-163: only a frame read as taken from inside a home may become the window photo.
        t = time.monotonic(); ch, views = choose_inside(reading, out, a.model_config)
        stage('view', t, qwen=len(views), inside=bool(ch), rule=str(VIEW_RULE.relative_to(ROOT)), rule_sha256=sha(VIEW_RULE))
        if not ch: return finish('fallback', 'no living-room frame was read as taken from inside a home', decode=decode)
    # Photo and adoption on this run home.
    t = time.monotonic(); room = living_room(home); window = room and largest_living_window(home, room)
    if not window: stage('photo', t); return finish('fallback', 'no living-room window in this home')
    folder = out / 'neighbor-scan/result/analysis'; nscan = json.loads((folder / 'report.json').read_text())
    saved = next(s for v in nscan['videos'] if v['youtubeId'] == ch['youtubeId'] for s in v['saved'] if float(s['seconds']) == float(ch['seconds']))
    base = folder / saved['frame']; stem = str(base)[:-4]
    start = adoption_start(run_dir / 'home.json', room, window)
    photo = build_photo(base, stem + '-outdoor.png', stem + '-private.png', rule, home, window, room, f"https://www.youtube.com/watch?v={ch['youtubeId']}",
                        ch['seconds'], prov[ch['youtubeId']], out, adoption, start=start)
    stage('photo', t, window=window['id'], provenance=prov[ch['youtubeId']], frame=[ch['youtubeId'], ch['seconds']],
          adoption_passed=photo['adoption_passed'], adoption_metrics=photo['adoption_metrics'], policy=rule['adoption']['policy'], start_pose=photo['start_pose'])
    if not photo['adoption_passed']: return finish('fallback', 'the photo failed the adoption policy', photo=photo, decode=decode)
    return finish('photo', 'adopted by the automatic rule (no human approval)', photo=photo, decode=decode)


if __name__ == '__main__':
    raise SystemExit(main())
