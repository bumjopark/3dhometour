#!/usr/bin/env python3
"""WO-159: stage one full automatic build for the comparison URL, with no human choice.

Copies the run home unchanged to viewer/public/homes/<id>.json (not listed in the
catalogue), writes the window-photo entry the automatic rule chose (if any) into
configs/visual/exterior-published.json with approvalMode "automatic-rule", copies
that photo, and writes the build-replay log for the same id. Every value comes from
the run folder; the script makes no choice of its own.
Usage: publish_full_auto_home.py --run RUN --plan PLAN_IMAGE [--check]
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
GROUND_BELOW_FLOOR = 18  # pipeline default (scripts/prepare_exterior_job.mjs)


def exterior_entry(photo, url=None):
    return {'photos': {photo['window']: dict(photo['spec'], url=url) if url is not None else dict(photo['spec'])}, 'groundBelowFloor': GROUND_BELOW_FLOOR, 'windowRooms': {photo['window']: photo['room']},
                 'automaticPhotoApproved': True, 'approvalMode': 'automatic-rule',
                 'approval': 'automatic: WO-159 rule (configs/automation/auto-window-view.json), no human approval'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True); p.add_argument('--plan', type=Path, required=True); p.add_argument('--check', action='store_true')
    a = p.parse_args(); run = a.run.resolve()
    full = json.loads((run / 'full-report.json').read_text())
    if full.get('generator_status') != 'completed-needs-review' or full.get('human_steps') != 0: raise SystemExit('Completed full automatic run required')
    home = json.loads((run / 'home.json').read_text()); hid = home['id']
    listed = json.loads((ROOT / 'viewer/public/homes/index.json').read_text())
    if any(h['id'] == hid for h in (listed.get('homes') if isinstance(listed, dict) else listed)): raise SystemExit('The automatic home must stay out of the catalogue')
    wv = json.loads((run / 'window-view/report.json').read_text())
    plan = {'home': f'viewer/public/homes/{hid}.json', 'photo': None, 'exterior_entry': None, 'replay': f'viewer/public/replay/{hid}.json'}
    entry = None
    if wv.get('outcome') == 'photo':
        photo = wv['photo']; asset = ROOT / photo['asset']
        entry = exterior_entry(photo)
        plan.update(photo=f"viewer/public/visual/outside/{asset.name}", exterior_entry=hid)
    print(json.dumps({'outcome': wv.get('outcome'), 'reason': wv.get('reason'), 'plan': plan}, ensure_ascii=False))
    if a.check: return 0
    out_home = ROOT / plan['home']
    if out_home.exists(): raise SystemExit('Refusing to overwrite ' + plan['home'])
    shutil.copyfile(run / 'home.json', out_home)
    if entry:
        shutil.copyfile(ROOT / wv['photo']['asset'], ROOT / plan['photo'])
        cfg_path = ROOT / 'configs/visual/exterior-published.json'; cfg = json.loads(cfg_path.read_text())
        homes = cfg['homes'] if 'homes' in cfg else cfg
        if hid in homes: raise SystemExit('Exterior entry already exists for ' + hid)
        homes[hid] = entry; cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')
    subprocess.run([sys.executable, 'scripts/build_replay_log.py', '--run', str(run), '--published', str(out_home), '--plan', str(a.plan),
                    '--output-json', str(ROOT / plan['replay']), '--output-image', str(ROOT / f'viewer/public/replay/{hid}-plan.webp')], cwd=ROOT, check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
