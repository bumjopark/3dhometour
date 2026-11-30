#!/usr/bin/env python3
"""WO-139 GPU worker: 1 fps scan of new videos for window views that fill the frame.

Reuses the existing exterior VideoReader and Detector (outdoor segmentation +
privacy removal of people, faces, text and frame borders). Saves only frames
whose privacy-clean outdoor mask fills at least ``prefilter_fill`` of the frame.
No frame is chosen here; selection happens locally with the frozen criterion.
"""
import argparse, datetime, fcntl, hashlib, json, math, os, re, signal, sys, time
from pathlib import Path


def dump(p, v): p.write_text(json.dumps(v, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def interrupted(signum, frame): raise InterruptedError('Signal ' + str(signum))


def main():
    p = argparse.ArgumentParser(); p.add_argument('--root', type=Path, required=True); p.add_argument('job'); a = p.parse_args()
    if not re.fullmatch('[a-z0-9_-]{1,64}', a.job): raise ValueError('Invalid job ID')
    source = a.root / 'jobs/inbox' / a.job; job = json.loads((source / 'job.json').read_text())
    if job['id'] != a.job or job['kind'] != 'frame-scan' or type(job['gpu']) is not int or job['gpu'] < 0: raise ValueError('Invalid job metadata')
    if any(q.is_symlink() for q in source.rglob('*')): raise ValueError('Symlinks forbidden')
    start = time.monotonic()
    with (a.root / 'locks' / f"gpu{job['gpu']}.lock").open('a+') as gl:
        fcntl.flock(gl, fcntl.LOCK_EX); target = a.root / 'jobs/running' / a.job; source.rename(target)
        result = {'id': a.job, 'kind': 'frame-scan', 'started_at': utc(), 'gpu': job['gpu'], 'status': 'failed'}
        signal.signal(signal.SIGTERM, interrupted); signal.signal(signal.SIGINT, interrupted)
        try:
            os.environ['CUDA_VISIBLE_DEVICES'] = str(job['gpu']); os.environ['OMP_NUM_THREADS'] = '2'; os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
            sys.path.insert(0, str(target / 'tools'))
            import cv2, numpy as np
            from exterior_panorama import Detector, VideoReader
            settings = job['settings']; detector = Detector(a.root, settings); out = target / 'analysis'; out.mkdir()
            report = {'videos': [], 'settings': settings, 'prefilter_fill': job['prefilter_fill']}
            for v in job['videos']:
                path = target / v['input']
                if sha(path) != v['sha256']: raise ValueError('Video digest mismatch')
                reader = VideoReader(path, settings.get('decode_backend', 'auto')); vdir = out / v['id']; vdir.mkdir()
                row = {'id': v['id'], 'youtubeId': v['youtubeId'], 'duration_seconds': reader.duration, 'frames_scanned': 0, 'saved': []}
                # Optional explicit times (WO-143 neighbor frames): only those are analysed,
                # every one is saved with its fill and the separate outdoor/privacy masks.
                times = {round(float(s), 3) for s in v.get('times', [])}
                for number, sec, im in reader.scan(settings['sample_seconds'], settings['scan_max_dimension']):
                    if im is None: continue
                    if times and round(float(sec), 3) not in times: continue
                    row['frames_scanned'] += 1
                    mask, labels, summary = detector.exterior_mask(im)
                    if not times and summary['outdoor_fraction'] < job['prefilter_fill']: continue
                    excluded, record = detector.private_mask(im)
                    clean = (mask > 0) & (excluded == 0); fill = float(clean.mean())
                    if not times and fill < job['prefilter_fill']: continue
                    lap = cv2.Laplacian(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.CV_32F)
                    sharp = math.sqrt(max(0, float(lap[clean].var()))) if clean.sum() else 0.
                    name = f'frame-{number:06d}'
                    cv2.imwrite(str(vdir / (name + '.jpg')), im, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    cv2.imwrite(str(vdir / (name + '-clean.png')), clean.astype(np.uint8) * 255)
                    if times:
                        cv2.imwrite(str(vdir / (name + '-outdoor.png')), (mask > 0).astype(np.uint8) * 255)
                        cv2.imwrite(str(vdir / (name + '-private.png')), (excluded > 0).astype(np.uint8) * 255)
                    row['saved'].append({'seconds': float(sec), 'frame': f"{v['id']}/{name}.jpg", 'clean_mask': f"{v['id']}/{name}-clean.png",
                                         'outdoor_fraction': summary['outdoor_fraction'], 'window_fraction': summary['window_fraction'],
                                         'frame_fill': fill, 'sharpness': sharp, 'privacy': {k: record.get(k) for k in ('removed_fraction',)},
                                         'pixels': [im.shape[1], im.shape[0]]})
                report['videos'].append(row); dump(out / 'report.json', report)
            result.update(status='completed', vram_peak_allocated_bytes=int(detector.torch.cuda.max_memory_allocated()))
        except Exception as e:
            import traceback
            (target / 'error.log').write_text(traceback.format_exc()); result.update(status='interrupted' if isinstance(e, InterruptedError) else 'failed', error=repr(e))
        finally:
            result.update(ended_at=utc(), wall_seconds=time.monotonic() - start); dump(target / 'result.json', result); target.rename(a.root / 'jobs/outbox' / a.job)
    print(json.dumps(result)); return 0 if result['status'] == 'completed' else 1


if __name__ == '__main__': raise SystemExit(main())
