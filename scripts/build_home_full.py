#!/usr/bin/env python3
"""WO-159: one automatic build of a home, plan to window view, with no human step.

Runs generate_home.py and then auto_window_view.py on the same output folder, and
writes full-report.json with both stage lists and the total wall time. The build
replay (build_replay_log.py) reads this folder.
Usage: build_home_full.py --manifest M --output NEW-DIR --model-config PATH [--gpu 1]
"""
import argparse, json, subprocess, sys, time, datetime
from pathlib import Path
from roomtour_settings import ENV_FILE, nonnegative_gpu

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    p.add_argument('--model-config', default=str(ENV_FILE)); p.add_argument('--gpu', type=nonnegative_gpu)
    p.add_argument('--reuse-search', type=Path, help='WO-165: an earlier search/selection.json of the same home for the window-view step')
    for name in ('card-model-config','ocr-cache','coarse-cache','vlm-cache'):
        p.add_argument('--'+name, type=Path)
    a = p.parse_args()
    if a.output.exists(): raise SystemExit('New output folder required')
    gpu_args = ['--gpu',str(a.gpu)] if a.gpu is not None else []
    began = time.monotonic(); started = datetime.datetime.now(datetime.timezone.utc).isoformat(); rows = []
    t = time.monotonic()
    code = subprocess.run(['scripts/with-node.sh', sys.executable, 'scripts/generate_home.py', '--manifest', str(a.manifest), '--output', str(a.output),
                           '--model-config', a.model_config, *gpu_args, *[v for name in ('card-model-config','ocr-cache','coarse-cache','vlm-cache') if getattr(a,name.replace('-','_')) for v in ('--'+name,str(getattr(a,name.replace('-','_'))))]], cwd=ROOT).returncode
    rows.append({'step': 'generate_home', 'exit': code, 'wall_seconds': round(time.monotonic() - t, 1)})
    report = json.loads((a.output / 'report.json').read_text()) if (a.output / 'report.json').exists() else {}
    if code == 0 and report.get('status') == 'completed-needs-review':
        t = time.monotonic()
        code = subprocess.run([sys.executable, 'scripts/auto_window_view.py', '--run', str(a.output), '--manifest', str(a.manifest),
                               '--model-config', a.model_config, *gpu_args, *(['--reuse-search', str(a.reuse_search)] if a.reuse_search else [])], cwd=ROOT).returncode
        rows.append({'step': 'auto_window_view', 'exit': code, 'wall_seconds': round(time.monotonic() - t, 1)})
    window = json.loads((a.output / 'window-view/report.json').read_text()) if (a.output / 'window-view/report.json').exists() else None
    full = {'started_at': started, 'wall_seconds': round(time.monotonic() - began, 1), 'steps': rows, 'generator_status': report.get('status'),
            'window_view': window and {k: window.get(k) for k in ('outcome', 'reason', 'disclosure', 'wall_seconds')}, 'human_steps': 0,
            **({'reused_search': str(a.reuse_search)} if a.reuse_search else {})}
    (a.output / 'full-report.json').write_text(json.dumps(full, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps(full, ensure_ascii=False))
    return 0 if report.get('status') == 'completed-needs-review' else 1


if __name__ == '__main__':
    raise SystemExit(main())
