"""Read a running build without changing any generator outputs."""
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from PIL import Image

from build_replay_log import build_stages, plan_crop, read, read_ocr, r3, window_view_stages


def optional(path):
    try:
        return read(path)
    except FileNotFoundError:
        return {}


def cache_image(target, source, box=None):
    stat = source.stat()
    version = json.dumps([stat.st_ino, stat.st_mtime_ns, stat.st_size, box])
    marker = target.with_suffix('.stamp')
    if target.is_file() and marker.is_file() and marker.read_text() == version:
        return
    if box:
        image = plan_crop(source, box)
    else:
        with Image.open(source) as photo:
            image = photo.convert('RGB')
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        try:
            image.save(temp, 'WEBP', quality=82, method=6)
            temp.flush()
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    marker.write_text(version)


def progress(run):
    sequence = optional(run/'video-classification/progress.json')
    coarse = optional(run/'video-fusion/coarse/progress.json')
    frames = []
    rows = coarse.get('rows', [])
    for index, row in enumerate(rows[-6:], start=max(0, len(rows)-6)):
        frames.append({'index': index, 'seconds': row.get('seconds'),
                       'room': (row.get('classification') or {}).get('room_type') or 'unknown'})
    video = None
    if coarse:
        video = {'phase': 'coarse', 'completed': coarse.get('completed'), 'total': coarse.get('total'), 'frames': frames}
    elif sequence:
        directory = run/'video-classification'
        total = sum(1 for p in directory.glob('video*/*.jpg') if re.fullmatch(r'\d+\.\d+\.jpg', p.name))
        video = {'phase':'classification','completed':sequence.get('completed_samples',0),'total':total or None,'frames':[]}
    exterior = optional(run/'window-view/report.json')
    window = None
    if (run/'window-view').is_dir():
        window = {'outcome': exterior.get('outcome'), 'steps': [], 'current': None, 'submitted': None}
        names = ['search','download','scan','frames','neighbors','room','view','photo']
        done = {r['stage'] for r in exterior.get('stages', [])}
        if not window['outcome']:
            window['current'] = next((name for name in names if name not in done), None)
            batch = {'scan': 'scan', 'neighbors': 'neighbor-scan'}.get(window['current'])
            if batch:
                job = optional(run/'window-view'/batch/'input/job.json')
                if isinstance(job.get('videos'),list):
                    window['submitted'] = len(job['videos'])
        for row in exterior.get('stages', []):
            counts = {k: v for k,v in row.items() if type(v) is int}
            for k in ('chosen','downloaded','times'):
                if isinstance(row.get(k), list):
                    counts[k] = len(row[k])
            window['steps'].append({'id': row['stage'], 'counts': counts})
    return {'video': video, 'window': window}


def snapshot(run, plan, *, assets=None, endpoint='', report=None):
    report = optional(run/'report.json') if report is None else report
    result = {'epoch': [run.stat().st_ino if run.is_dir() else None, report.get('started_at')],
              'stages': [], 'floor': None, 'plan': None, 'preview': None, 'progress': progress(run)}
    if not plan or not plan.is_file():
        return result
    if assets:
        assets.mkdir(parents=True, exist_ok=True)
        if assets.resolve() != assets:
            raise ValueError('Invalid live asset directory')
        cache_image(assets/'sheet.webp', plan)
    with Image.open(plan) as sheet:
        size = list(sheet.size)
    words = []
    try:
        ocr = read_ocr(run, report)
    except (FileNotFoundError, KeyError):
        ocr = {}
    for word in ocr.get('words', []):
        xs, ys = zip(*word['polygon'])
        words.append({'text':word['text'],'box':[min(xs), min(ys), max(xs), max(ys)]})
    result['preview'] = {'image':endpoint+'sheet.webp','size':size,'words':words}
    stages, geometry = build_stages(run, report, plan, complete=False)
    result['stages'] = stages
    if geometry:
        floor, world, box = geometry
        if assets:
            cache_image(assets/'plan.webp', plan, box)
        result['floor'] = {k:r3(floor[k]) for k in ('minX','minZ','maxX','maxZ','y')}
        result['plan'] = {'image':endpoint+'plan.webp','world':world(*box[:2])+world(*box[2:])}
    if stages and stages[-1]['id'] == 'check':
        result['exterior'] = window_view_stages(run, stages, partial=True)
        if (result.get('exterior') or {}).get('photo'):
            # The private window photo becomes available through collection after completion.
            result['exterior']['photo']['url'] = '/my/'+run.name+'/outside.webp'
            if assets and not (run.parent.parent/'homes'/run.name/'outside.webp').is_file():
                result['exterior']['photo'].pop('url')
    return result


def live_job(work, hid):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,63}',hid):
        raise ValueError('Invalid build id')
    run = work/'runs'/hid
    inputs = work/'inputs'/hid
    plan = next((p for p in sorted(inputs.glob('plan.*')) if p.is_file() and p.resolve()==p), None)
    if plan is None:
        job = optional(work/'app/jobs'/(hid+'.json'))
        name = job.get('upload','')
        if re.fullmatch(r'[0-9a-f-]{36}\.[a-z]{2,5}',name):
            path = work/'app/uploads'/name
            if path.resolve()==path:
                plan = path
    return snapshot(run,plan,assets=work/'app/live'/hid,endpoint='/api/jobs/'+hid+'/live/')
