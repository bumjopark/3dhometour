"""Dispatch an immutable worker job locally or over SSH; replay a saved OCR input from the CLI."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid

from roomtour_settings import load_gpu, nonnegative_gpu


@dataclass(frozen=True)
class Limits:
    runtime: int
    wait: int
    poll: int
    memory: str = '12G'
    limit_swap_and_tasks: bool = True


OCR_LIMITS = Limits(1800, 1900, 10)
CROP_LIMITS = Limits(600, 650, 5)
SCAN_LIMITS = Limits(7200, 7300, 20, limit_swap_and_tasks=False)


def _run(argv, *, timeout=None, check=True):
    result = subprocess.run(argv, capture_output=True, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f'GPU job command failed ({Path(argv[0]).name}, exit {result.returncode})')
    return result


def worker_command(cfg, inbox, name):
    # Libraries that write user caches or transient modules share the workspace lifetime.
    return ['env', '-C', cfg.root, 'HOME='+cfg.root, 'XDG_CACHE_HOME='+cfg.root+'/.cache',
            'TMPDIR='+cfg.root+'/jobs/running', 'CUDA_CACHE_DISABLE=1', 'PYTHONDONTWRITEBYTECODE=1',
            cfg.python, str(inbox/'worker.py'), '--root', cfg.root, name]


def _ssh_commands(cfg, name, limits, uid):
    shell = ['ssh']
    if cfg.ssh_config:
        shell += ['-F', str(cfg.ssh_config)]
    ssh = [*shell, cfg.host]
    inbox = Path(cfg.root)/'jobs/inbox'/name
    command = ['env', 'XDG_RUNTIME_DIR=/run/user/'+uid, 'systemd-run', '--user', '--unit='+name,
               '--property=Nice=10', '--property=CPUQuota=200%', '--property=MemoryMax='+limits.memory]
    if limits.limit_swap_and_tasks:
        command += ['--property=MemorySwapMax=0', '--property=TasksMax=128']
    command += ['--property=RuntimeMaxSec='+str(limits.runtime), *worker_command(cfg, inbox, name)]
    return ssh, ['rsync','-a','--protect-args','-e',shlex.join(shell)], [*ssh, shlex.join(command)]


def submit_job(stage, name, destination, limits, *, gpu=None, exclude_dirs=(), on_stage=None):
    """Return a complete local result directory. The caller owns the new staging directory."""
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', name):
        raise ValueError('Invalid job ID')
    stage, destination = Path(stage), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('GPU result destination already exists')
    if stage.is_symlink() or any(p.is_symlink() for p in stage.rglob('*')):
        raise ValueError('Job inputs must be regular files and directories')
    manifest = stage/'job.json'
    job = json.loads(manifest.read_text())
    if job['id'] != name or not (stage/'worker.py').is_file():
        raise ValueError('Job metadata and worker must match the submission')
    cfg = load_gpu()
    job['gpu'] = cfg.devices[0] if gpu is None else nonnegative_gpu(gpu)
    manifest.write_text(json.dumps(job,ensure_ascii=False,indent=2)+'\n')
    jobs = Path(cfg.root)/'jobs'
    inbox, running, outbox = (jobs/area/name for area in ('inbox','running','outbox'))

    @contextmanager
    def step(phase):
        start = time.monotonic()
        try:
            yield
        except Exception:
            if on_stage:
                on_stage(phase, time.monotonic()-start, False)
            raise
        if on_stage:
            on_stage(phase, time.monotonic()-start, True)

    if cfg.mode == 'local':
        with step('upload'):
            for folder in (inbox.parent,running.parent,outbox.parent,Path(cfg.root)/'locks'):
                folder.mkdir(parents=True, exist_ok=True)
            inbox.mkdir()  # Reserve before testing the other states; never reuse a completed job.
            if running.exists() or outbox.exists():
                inbox.rmdir()
                raise FileExistsError('Existing GPU job')
            shutil.copytree(stage, inbox, dirs_exist_ok=True)
        with step('submit'):
            result = _run(worker_command(cfg, inbox, name),
                          timeout=limits.runtime,check=False)
        with step('wait'):
            if not (outbox/'result.json').is_file():
                raise RuntimeError(f'Local worker produced no result (exit {result.returncode})')
    else:
        # Reserve a new inbox and check both later states before allowing an upload.
        shell = ['ssh', *(['-F',str(cfg.ssh_config)] if cfg.ssh_config else []), cfg.host]
        with step('upload'):
            uid = _run([*shell, 'id -u']).stdout.decode().strip()
            if not uid.isdecimal():
                raise RuntimeError('Invalid GPU user runtime directory')
            ssh, rsync, start_command = _ssh_commands(cfg,name,limits,uid)
            reserve = (f'mkdir -- {shlex.quote(str(inbox))} && '
                       f'{{ test ! -e {shlex.quote(str(running))} && test ! -e {shlex.quote(str(outbox))} '
                       f'|| {{ rmdir -- {shlex.quote(str(inbox))}; exit 1; }}; }}')
            _run([*ssh,reserve])
            _run([*rsync,str(stage)+'/',f'{cfg.host}:{inbox}/'])
        with step('submit'):
            _run(start_command)
        with step('wait'):
            deadline = time.monotonic()+limits.wait
            while _run([*ssh,shlex.join(['test','-f',str(outbox/'result.json')])],check=False).returncode:
                if time.monotonic() >= deadline:
                    raise TimeoutError('GPU job timed out; retained job '+name)
                time.sleep(limits.poll)

    with step('download'):
        destination.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
            payload = Path(temp)/'result'
            if cfg.mode == 'local':
                shutil.copytree(outbox,payload,ignore=lambda directory,names:
                                [n for n in names if n in exclude_dirs and (Path(directory)/n).is_dir()])
            else:
                payload.mkdir()
                excludes = [arg for folder in exclude_dirs for arg in ('--exclude',folder+'/')]
                _run([*rsync,*excludes,f'{cfg.host}:{outbox}/',str(payload)+'/'])
            if json.loads((payload/'result.json').read_text()).get('id') != name:
                raise ValueError('GPU result has a different job ID')
            payload.rename(destination)
    return destination


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ocr-input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--gpu',type=nonnegative_gpu)
    args=parser.parse_args()
    job=json.loads((args.ocr_input/'job.json').read_text())
    if job.get('kind')!='plan-ocr':
        parser.error('Expected a saved OCR input')
    name='replay-ocr-'+uuid.uuid4().hex
    args.output.mkdir(parents=True,exist_ok=False)
    stage=args.output/'input';stage.mkdir()
    for filename in ('worker.py','plan.jpg'):
        shutil.copyfile(args.ocr_input/filename,stage/filename)
    (stage/'job.json').write_text(json.dumps({**job,'id':name},ensure_ascii=False))
    result=submit_job(stage,name,args.output/'result',OCR_LIMITS,gpu=args.gpu)
    status=json.loads((result/'result.json').read_text())['status']
    print(json.dumps(dict(job=name,status=status)))
    return 0 if status=='completed' else 1


if __name__=='__main__':
    raise SystemExit(main())
