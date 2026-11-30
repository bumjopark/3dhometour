#!/usr/bin/env python3
"""Submit a WO-139 frame-scan job (new videos) to the GPU server and fetch results.

Videos stay out of viewer/public. Uses the private SSH alias by path only.
"""
import argparse, datetime, hashlib, json, shutil, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from gpu_runner import SCAN_LIMITS, submit_job
from roomtour_settings import nonnegative_gpu


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--videos', type=Path, nargs='+', required=True)
    p.add_argument('--gpu', type=nonnegative_gpu)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--prefilter-fill', type=float, default=0.55)
    p.add_argument('--times-json', type=Path, help='{youtubeId: [seconds]}: analyse and save only these times (all kept, with separate masks)')
    p.add_argument('--scan-max-dimension', type=int, help='WO-160: measure frames at most this many pixels on the long side (default: exterior-rules.json)')
    a = p.parse_args()
    times = json.loads(a.times_json.read_text()) if a.times_json else {}
    out = a.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    settings = json.loads((ROOT / 'configs/automation/exterior-rules.json').read_text())['processing']
    if a.scan_max_dimension: settings = {**settings, 'scan_max_dimension': a.scan_max_dimension}
    job = 'framescan-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    stage = out / 'input'; (stage / 'tools').mkdir(parents=True); (stage / 'videos').mkdir()
    shutil.copyfile(ROOT / 'deploy/gpu/run-frame-scan-job.py', stage / 'worker.py')
    shutil.copyfile(ROOT / 'scripts/exterior_panorama.py', stage / 'tools/exterior_panorama.py')
    videos = []
    for v in a.videos:
        dest = stage / 'videos' / v.name; dest.hardlink_to(v.resolve())
        row = {'id': v.stem.replace('-', '_').lower()[:40] or 'video', 'youtubeId': v.stem, 'input': 'videos/' + v.name, 'sha256': sha(v)}
        if times: row['times'] = sorted(float(x) for x in times.get(v.stem, []))
        # Lower-casing and '-'→'_' can map two YouTube IDs to one folder (WO-147 D).
        if any(o['id'] == row['id'] for o in videos): raise ValueError(f"Video folder id collision: {row['id']} ({v.stem})")
        videos.append(row)
    manifest = {'id': job, 'kind': 'frame-scan', 'settings': settings, 'prefilter_fill': a.prefilter_fill, 'videos': videos,
                'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (stage / 'job.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    receipt = {'job':job, 'videos':videos}
    def record_upload(phase, seconds, ok):
        if phase=='upload' and ok:
            receipt['upload_seconds']=round(seconds,1)
    submit_job(stage,job,out/'result',SCAN_LIMITS,gpu=a.gpu,exclude_dirs=('videos',),on_stage=record_upload)
    receipt['result'] = json.loads((out / 'result/result.json').read_text())
    (out / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    shutil.rmtree(stage / 'videos')
    print(json.dumps({'job': job, 'status': receipt['result']['status']}))


if __name__ == '__main__':
    main()
