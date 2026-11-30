#!/usr/bin/env python3
"""WO-161: run scripts/build_home_full.py for many homes in a few lanes, unattended.

Each lane runs its homes one after another and uses its own GPU for the window-view
scans. A failed home is recorded and the lane moves on; a home whose output folder
already holds full-report.json is skipped, so the batch can be restarted.
Usage: run_full_auto_batch.py --manifests DIR --output DIR --model-config PATH --lanes 2
"""
import argparse, datetime, json, subprocess, sys, threading, time
from pathlib import Path
from roomtour_settings import ENV_FILE, batch_options

ROOT = Path(__file__).resolve().parents[1]
LOCK = threading.Lock()


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()


def lane(index, homes, a, status):
    for manifest in homes:
        hid = json.loads(manifest.read_text())['id']; out = a.output / hid
        row = status['homes'][hid]
        if (out / 'full-report.json').exists():
            row.update(state='skipped (already built)'); continue
        if out.exists():
            row.update(state='left alone: an earlier unfinished output folder exists', folder=str(out.relative_to(ROOT))); continue
        prefix, gpu = batch_options(index)
        row.update(state='running', lane=index, gpu=gpu, started_at=now()); save(a, status)
        began = time.monotonic()
        reuse = a.reuse.get(hid)
        with open(a.output / f'{hid}.log', 'w') as log:
            code = subprocess.run([*prefix, sys.executable, 'scripts/build_home_full.py', '--manifest', str(manifest),
                                   '--output', str(out), '--model-config', a.model_config, '--gpu', str(gpu), *(['--reuse-search', reuse] if reuse else [])],
                                  cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
        full = json.loads((out / 'full-report.json').read_text()) if (out / 'full-report.json').exists() else None
        row.update(state='done' if code == 0 else 'failed', exit=code, ended_at=now(), wall_seconds=round(time.monotonic() - began, 1),
                   generator=full and full.get('generator_status'), window_view=full and (full.get('window_view') or {}).get('outcome'))
        save(a, status)


def save(a, status):
    with LOCK:
        (a.output / 'batch-status.json').write_text(json.dumps(status, ensure_ascii=False, indent=1) + '\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifests', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    p.add_argument('--model-config', default=str(ENV_FILE)); p.add_argument('--lanes', type=int, default=2)
    p.add_argument('--reuse-search', type=Path, help='WO-165: JSON {home id: earlier search/selection.json} for rebuilds of the same homes')
    a = p.parse_args(); a.output.mkdir(parents=True, exist_ok=True)
    a.reuse = json.loads(a.reuse_search.read_text()) if a.reuse_search else {}
    missing = [path for path in a.reuse.values() if not (ROOT / path).exists()]
    if missing: raise SystemExit(f'Reused search files missing: {missing}')
    manifests = sorted(a.manifests.glob('*.json'))
    order = json.loads((a.manifests.parent / 'batch-order.json').read_text()) if (a.manifests.parent / 'batch-order.json').exists() else [m.stem for m in manifests]
    manifests = [a.manifests / f'{hid}.json' for hid in order if (a.manifests / f'{hid}.json').exists()]
    status = {'started_at': now(), 'lanes': a.lanes, 'homes': {json.loads(m.read_text())['id']: {'state': 'waiting'} for m in manifests}}
    save(a, status)
    threads = [threading.Thread(target=lane, args=(i, manifests[i::a.lanes], a, status)) for i in range(a.lanes)]
    for t in threads: t.start()
    for t in threads: t.join()
    status['ended_at'] = now(); save(a, status)
    print(json.dumps({h: r.get('state') for h, r in status['homes'].items()}, ensure_ascii=False))


if __name__ == '__main__':
    main()
