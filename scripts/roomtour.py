#!/usr/bin/env python3
"""Check the build environment, or build a private Roomtour home from a plan and YouTube videos."""
import argparse
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

from roomtour_settings import (ENV_FILE, batch_options, read_settings, private_directory, usage_ledger,
                               window_video_directory, work_directory)
from gpu_setup import FIX, GPUFault, gpu_environment
import local_video
from youtube_input import VIDEO_ID, YTDLP, download_command, youtube_id

ROOT = ENV_FILE.parent
HOME_ID = re.compile(r'[a-z0-9][a-z0-9-]{1,63}')


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def probe(argv, label, *, expected=None, timeout=60):
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=timeout)
    if result.returncode or expected is not None and result.stdout.decode().strip() != expected:
        raise ValueError(label)


def preflight(model_config):
    from vlm_stages import POLICY
    from vlm_usage import PRICING

    def check_api():
        from vlm_review import load_config
        load_config(model_config)

    def check_ffmpeg():
        import imageio_ffmpeg
        probe([imageio_ffmpeg.get_ffmpeg_exe(), '-version'], 'ffmpeg')

    def check_models():
        names = read_json(PRICING)['models']
        stages = read_json(POLICY)['stages']
        if not stages or any(stage['model'] not in names for stage in stages.values()):
            raise ValueError('vlm-stages.json / vlm-pricing.json')

    def check_work():
        work_directory()
        window_video_directory()
        batch_options(0)
        ledger = usage_ledger().resolve()
        private_directory(ledger, 'ROOMTOUR_USAGE_LEDGER')

    tools = [
        ('API', check_api),
        ('model pricing', check_models),
        ('work directory and CPU settings', check_work),
        ('GPU', gpu_environment),
        ('yt-dlp', lambda: probe([*YTDLP, '--version'], 'yt-dlp')),
        ('ffmpeg', check_ffmpeg),
        ('Node', lambda: probe(['scripts/with-node.sh', 'node', '--version'], '.nvmrc',
                               expected='v' + (ROOT/'.nvmrc').read_text().strip())),
    ]
    issues = []
    help_lines = []
    for label, check in tools:
        try:
            check()
        except GPUFault as error:
            issues.append('GPU: ' + str(error))
            if error.install:
                help_lines.append(FIX)
        except ImportError as error:
            issues.append(label + (': ' + error.name if error.name else ''))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
            # Surface only known configuration names, never an exception containing a path or credential.
            names = re.findall(r'\b(?:ROOMTOUR_[A-Z_]+|OPENAI_API_KEY|VLM_[A-Z_]+|torch|easyocr)\b', str(error))
            issues.append(label + (': ' + ', '.join(dict.fromkeys(names)) if names else ''))
    return {'passed': not issues, 'checks': [label for label, _ in tools], 'issues': issues, **({'help': help_lines} if help_lines else {})}


def build_command(manifest, run, model_config):
    prefix, gpu = batch_options(0)
    return [*prefix, 'scripts/with-node.sh', sys.executable, 'scripts/build_home_full.py',
            '--manifest', str(manifest), '--output', str(run), '--model-config', model_config, '--gpu', str(gpu)]


def prepare(args, inputs, videos):
    from PIL import Image

    rules = read_json(ROOT/'configs/automation/input-raster.json')
    ext = args.plan.suffix.lower()
    if not args.plan.is_file() or ext not in rules['accepted_suffixes']:
        raise ValueError('Expected a supported plan image file')
    with Image.open(args.plan) as pic:
        if pic.format not in rules['accepted_formats'] or getattr(pic, 'n_frames', 1) != 1:
            raise ValueError('Expected one plan image')
        pic.verify()
    inputs.mkdir(parents=True, exist_ok=False)  # Also reserves this build ID across processes.
    reservation = inputs.stat()
    try:
        return populate_inputs(args, inputs, videos, ext)
    except BaseException:
        if inputs.exists() and os.path.samestat(reservation, inputs.lstat()):
            shutil.rmtree(inputs)
        raise


def populate_inputs(args, inputs, videos, ext):
    from generate_home import validate_manifest
    plan = inputs/('plan' + ext)
    shutil.copyfile(args.plan, plan)
    meta = {'id': inputs.name, 'title': args.title, 'plan': str(plan.relative_to(ROOT)), 'videos': []}
    if args.plan_url is not None:
        meta['plan_url'] = args.plan_url
    local,total,size = local_video.prepare_sources(videos, inputs)
    def progress(phase, number, percent=None):
        record = dict(phase=phase, number=number, total=len(videos))
        if percent is not None:
            record['percent'] = percent
        tmp = inputs/'prepare.json.tmp'
        write_json(tmp, record)
        tmp.replace(inputs/'prepare.json')

    # Validate downloaded durations too before spending time transcoding any files.
    for number, video in enumerate(videos, 1):
        if number in local:
            continue
        dest = inputs/f'video{number}.mp4'
        progress('download', number)
        with (inputs/f'video{number}-download.log').open('xb') as log:
            result = subprocess.run(download_command(video, 720, dest), cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode or not dest.is_file() or not dest.stat().st_size:
            lines = Path(log.name).read_bytes().splitlines()
            last = lines[-1].decode(errors='replace').strip() if lines else 'empty downloader log'
            last = re.sub(r'https?://\S+|(?:^|\s)/\S+|(?i:(?:key|token|authorization|cookie)\s*[:=]\s*\S+)', '[redacted]', last)
            raise ValueError(f'Video {number} download failed: {last[:400]}')
        total += local_video.duration(dest)
        if total > local_video.MAX_SECONDS:
            raise ValueError('video-duration')
        size += dest.stat().st_size
    local_video.check_space(inputs, size)
    for number, video in enumerate(videos, 1):
        dest = inputs/f'video{number}.mp4'
        if number in local:
            progress('convert', number, 0)
            local_video.transcode(video, dest, seconds=local[number][1],
                                  progress=lambda value: progress('convert', number, value))
            video = local[number][0]
        meta['videos'].append(dict(id=f'video{number}', path=str(dest.relative_to(ROOT)),
                                   youtubeId=video, title=f'원본 영상{number}', sameUnit='unknown'))
    if local:
        write_json(inputs/'local-videos.json', {'videos':[{'number':n, 'seconds':float(sec)} for n,(_,sec) in local.items()]})
    validate_manifest(meta)
    manifest = inputs/'manifest.json'
    write_json(manifest, meta)
    return manifest, plan


def collect_home(run, plan, destination):
    from build_replay_log import export
    from publish_full_auto_home import exterior_entry

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError('Home output exists')
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        package = Path(temp)/'home'
        package.mkdir()
        home = package/'home.json'
        shutil.copyfile(run/'home.json', home)
        replay, crop = export(run, home, plan, private=True)
        asset_base = f'./my/{destination.name}/'
        ids = {}
        local = plan.parent/'local-videos.json'
        if local.is_file():
            info = read_json(home)
            by_id = {v['id']:v for v in info['videos']}
            for entry in read_json(local)['videos']:
                number = entry['number']
                if type(number) is not int or not 1 <= number <= 5:
                    raise ValueError('Invalid local video number')
                v = by_id[f'video{number}']
                token = v.pop('youtubeId')
                if not re.fullmatch(r'local-[a-f0-9]{5}', token):
                    raise ValueError('Invalid local video reference')
                ids[token] = v['id']
                v['file'] = asset_base + f'video/{number}'
            for v in info['videos']:
                if v.get('unitReference') in ids:
                    v['unitReference'] = ids[v['unitReference']]
            write_json(home, local_video.strip_local_links(info, ids))
        replay['plan']['image'] = asset_base + 'plan.webp'
        crop.save(package/'plan.webp', 'WEBP', quality=82, method=6)
        window = read_json(run/'window-view/report.json')
        if window['outcome'] == 'photo':
            photo = window['photo']
            source = (ROOT/photo['asset']).resolve()
            if not source.is_relative_to((run/'window-view').resolve()) or not source.is_file():
                raise ValueError('Window photo missing from run')
            asset = 'outside.webp'
            shutil.copyfile(source, package/asset)
            url = asset_base + asset
            entry = exterior_entry(photo, url)
            write_json(package/'exterior.json', local_video.strip_local_links(entry,ids) if ids else entry)
            replay['exterior']['photo']['url'] = url
        write_json(package/'replay.json', local_video.strip_local_links(replay,ids) if ids else replay)
        package.rename(destination)


def outcome(report, exit_code):
    status = report.get('status')
    if status == 'completed-needs-review' and exit_code == 0:
        return '완성', None
    reason = report.get('error')
    triage = report.get('input_triage') or {}
    if triage.get('accepted') is False or status in ('input-held', 'held-input'):
        return '입력 보류', reason or '; '.join(triage.get('reasons', [])) or status
    return '실패', reason or status or 'No generator report'


def run_cost(run_id):
    from vlm_usage import locked
    with locked(usage_ledger()) as ledger:
        if not ledger.exists():
            return 0
        with ledger.open() as stream:
            costs = [row['estimated_cost_usd'] for row in map(json.loads, stream) if row.get('run_id') == run_id]
    return None if None in costs else float(sum((Decimal(str(x)) for x in costs), Decimal(0)))


def build(args):
    started = time.monotonic()
    hid = args.id if args.id is not None else datetime.now().strftime('home-%Y%m%d-%H%M%S')
    if not HOME_ID.fullmatch(hid) or not args.title.strip():
        raise ValueError('Invalid --id or --title')
    if args.plan_url is not None and not args.plan_url.startswith('https://'):
        raise ValueError('--plan-url requires an HTTPS URL')
    work = work_directory()
    inputs, run, home = (work/group/hid for group in ('inputs', 'runs', 'homes'))
    for path in (inputs, run, home):
        if path.resolve() != path or not private_directory(path, 'ROOMTOUR_WORK_DIR').is_relative_to(work):
            raise ValueError('Expected private, non-linked build directories')
        if path.exists() or path.is_symlink():
            raise FileExistsError('Build ID already exists')
    if not args.prepare_only:
        print(f'Build log: {(inputs / "build.log").relative_to(ROOT)}', file=sys.stderr, flush=True)
    manifest, plan = prepare(args, inputs, args.video)
    if args.prepare_only:
        return {'outcome': '준비 완료', 'manifest': str(manifest.relative_to(ROOT))}, 0
    requested_run_id = os.environ.get('ROOMTOUR_USAGE_RUN_ID', '')
    run_id = requested_run_id if re.fullmatch('[0-9a-f]{32}', requested_run_id) else uuid.uuid4().hex
    report = {}
    try:
        with (inputs/'build.log').open('xb') as log:
            result = subprocess.run(build_command(manifest, run, args.model_config), cwd=ROOT, stdout=log,
                                    stderr=subprocess.STDOUT, env={**os.environ, 'ROOMTOUR_USAGE_RUN_ID': run_id})
        report = read_json(run/'report.json') if (run/'report.json').is_file() else {}
        state, reason = outcome(report, result.returncode)
        if state == '완성':
            full = read_json(run/'full-report.json')
            if not full.get('steps') or any(step['exit'] for step in full['steps']):
                raise ValueError('Full build step failed')
            collect_home(run, plan, home)
    except (OSError, KeyError, TypeError, ValueError, SystemExit, subprocess.SubprocessError) as error:
        state, reason = '실패', str(error)
    summary = dict(id=hid, outcome=state, generator_status=report.get('status'), reason=reason,
                   wall_seconds=round(time.monotonic()-started, 2), estimated_cost_usd=run_cost(run_id),
                   usage_run_id=run_id, result_dir=str((home if state=='완성' else run if run.exists() else inputs).relative_to(ROOT)))
    write_json(inputs/'summary.json', summary)
    return summary, 0 if state == '완성' else 1


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    live = sub.add_parser('live', help='Read the available build stages')
    live.add_argument('--id', required=True)
    setup = sub.add_parser('gpu-setup', help='Prepare the GPU workspace and verify model weights')
    setup.add_argument('--base-python', default='python3')
    check = sub.add_parser('check', help='Check settings and tools without a model request')
    make = sub.add_parser('build', help='Prepare the source files and build a private home')
    app = sub.add_parser('app', help='Start the local build queue and home library')
    app.add_argument('--port', type=int)
    for command in (check, make, app):
        command.add_argument('--model-config', default=str(ENV_FILE))
    make.add_argument('--plan', type=Path, required=True)
    make.add_argument('--video', action='extend', nargs='+', required=True)
    make.add_argument('--title', required=True)
    make.add_argument('--id')
    make.add_argument('--plan-url')
    make.add_argument('--prepare-only', action='store_true')
    # argparse treats a bare leading dash as an option before invoking type=.
    tokens = []
    reading_videos = False
    for token in argv:
        if reading_videos and token.startswith('-') and Path(token).suffix.lower() in local_video.EXTENSIONS:
            tokens.append('./'+token)
            continue
        if reading_videos and VIDEO_ID.fullmatch(token) and token.startswith('-') and token not in make._option_string_actions:
            tokens.append('https://www.youtube.com/watch?v=' + token)
            continue
        if token.startswith('-'):
            reading_videos = token == '--video'
        tokens.append(token)
    args = parser.parse_args(tokens)
    if args.action == 'build':
        args.video = [local_video.source(v) for v in args.video]
    return args


def main(argv=None):
    started = time.monotonic()
    try:
        args = arguments(sys.argv[1:] if argv is None else argv)
        if args.action == 'build':
            if not 1 <= len(args.video) <= 5:
                raise ValueError('video-count')
            urls = [v for v in args.video if isinstance(v, str)]
            if len(set(urls)) != len(urls):
                raise ValueError('duplicate-video')
    except ValueError as error:
        print(json.dumps({'outcome':'실패','reason':str(error)}, ensure_ascii=False))
        return 1
    if args.action == 'live':
        from live_build import live_job
        try:
            print(json.dumps(live_job(work_directory(), args.id), ensure_ascii=False))
            return 0
        except (OSError, ValueError, KeyError):
            return 1  # The server retains the last complete snapshot during a rewrite.
    if args.action == 'gpu-setup':
        try:
            print(json.dumps(gpu_environment(args.base_python)))
            return 0
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(json.dumps({'issue': str(error) if isinstance(error, GPUFault) else type(error).__name__}))
            return 1
    if not Path(args.model_config).is_absolute() and Path.cwd() != ROOT:
        args.model_config = str(Path(args.model_config).resolve())
    if args.action == 'app':
        port = args.port if args.port is not None else read_settings(keys=('ROOMTOUR_PORT',)).get('ROOMTOUR_PORT') or 4180
        if not str(port).isdecimal() or not 0 <= int(port) <= 65535:
            raise SystemExit('Invalid ROOMTOUR_PORT')
        command = [str(ROOT/'scripts/with-node.sh'), 'node', str(ROOT/'viewer/app-server.mjs'),
                   str(port), sys.executable, args.model_config, str(work_directory()), str(usage_ledger()), json.dumps(batch_options(0)[0])]
        os.execv(command[0], command)
    checked = preflight(args.model_config)
    if args.action == 'check' or not checked['passed']:
        print(json.dumps(checked, ensure_ascii=False))
        return 0 if checked['passed'] else 1
    try:
        summary, code = build(args)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        summary, code = {'outcome': '실패', 'reason': str(error), 'result_dir': None,
                         'wall_seconds': round(time.monotonic() - started, 2), 'estimated_cost_usd': None}, 1
    print(json.dumps(summary, ensure_ascii=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
