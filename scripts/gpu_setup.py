"""Run the same GPU environment checks locally or over the configured SSH transport."""
import json
import os
import threading
import sys
from pathlib import Path
import shlex
import subprocess

from roomtour_settings import ENV_FILE, load_gpu

ROOT = ENV_FILE.parent
FIX = 'python scripts/roomtour.py gpu-setup'


class GPUFault(ValueError):
    def __init__(self, item, install=False):
        super().__init__(item)
        self.install = install


def forward_progress(reader):
    labels = {'setup:existing': 'Using the existing Python environment',
              'setup:venv': 'Preparing the Python virtual environment',
              'setup:packages': 'Installing the GPU packages'}
    with reader:
        for line in reader:
            if line.strip() in labels:
                print(labels[line.strip()], file=sys.stderr, flush=True)


def remote(cfg, argv, *, stdin=None, timeout=60, progress=False):
    if cfg.mode == 'ssh':
        ssh = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10']
        if cfg.ssh_config:
            if not cfg.ssh_config.is_file():
                raise GPUFault('ROOMTOUR_GPU_SSH_CONFIG')
            ssh += ['-F', str(cfg.ssh_config)]
        argv = [*ssh, cfg.host, shlex.join(argv)]
    try:
        if progress:
            rd, wr = os.pipe()
            thread = threading.Thread(target=forward_progress, args=(os.fdopen(rd, errors='replace'),))
            thread.start()
            try:
                with os.fdopen(wr, 'w') as stderr:
                    result = subprocess.run(argv, input=stdin, text=True, cwd=ROOT, stdout=subprocess.PIPE,
                                            stderr=stderr, timeout=timeout)
            finally:
                thread.join()
        else:
            result = subprocess.run(argv, input=stdin, text=True, cwd=ROOT, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise GPUFault('ROOMTOUR_GPU_SSH_HOST' if cfg.mode == 'ssh' else 'ROOMTOUR_GPU_PYTHON',
                       cfg.mode == 'local') from None
    if cfg.mode == 'ssh' and result.returncode == 255:
        raise GPUFault('ROOMTOUR_GPU_SSH_HOST')
    return result


def gpu_environment(base=None):
    try:
        cfg = load_gpu(probe=base is None)
    except ValueError as error:
        names = str(error).replace(',', '').split()
        for key in ('ROOMTOUR_GPU_MODE', 'ROOMTOUR_GPU_SSH_CONFIG', 'ROOMTOUR_GPU_SSH_HOST',
                    'ROOMTOUR_GPU_PYTHON', 'ROOMTOUR_GPU_ROOT', 'ROOMTOUR_GPU_DEVICES'):
            if key in names:
                raise GPUFault(key) from None
        raise
    if cfg.mode == 'ssh' and cfg.ssh_config:
        parsed = subprocess.run(['ssh', '-G', '-F', str(cfg.ssh_config), cfg.host],
                                capture_output=True, timeout=10)
        if parsed.returncode:
            raise GPUFault('ROOMTOUR_GPU_SSH_CONFIG')
    if not cfg.python:
        if cfg.mode == 'ssh':
            remote(cfg, ['true'])
        raise GPUFault('ROOMTOUR_GPU_PYTHON', True)
    rules = json.loads((ROOT/'configs/automation/exterior-rules.json').read_text())['processing']
    config = dict(root=cfg.root, python=cfg.python, devices=cfg.devices, model=rules['segmentation_model'],
                  revision=rules['segmentation_revision'])
    source = (ROOT/'deploy/gpu/environment.py').read_text()

    def invoke(action, interpreter, timeout):
        result = remote(cfg, [interpreter, '-B', '-', action, json.dumps(config)], stdin=source, timeout=timeout, progress=action == 'provision')
        try:
            reply = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            raise GPUFault('ROOMTOUR_GPU_PYTHON', True) from None
        if result.returncode or not reply['ok']:
            item = reply['detail']
            raise GPUFault(item, item.startswith('ROOMTOUR_GPU_ROOT') or item.endswith(' weights')
                           or item in ('ROOMTOUR_GPU_PYTHON', 'GPU installation incomplete'))
        return reply['detail']

    result = {}
    if base is not None:
        config.update(base=base, requirements=(ROOT/'requirements-gpu.txt').read_text())
        print('Preparing GPU directories, Python environment and packages…', file=sys.stderr, flush=True)
        result['environment'] = invoke('provision', 'python3', 7200)
        print('Checking model weights and fetching missing files…', file=sys.stderr, flush=True)
        result['models'] = invoke('prefetch', cfg.python, 3600)
    else:
        invoke('check', cfg.python, 120)
    if cfg.mode == 'ssh':
        uid = remote(cfg, ['id', '-u']).stdout.strip()
        if not uid.isdecimal():
            raise GPUFault('ROOMTOUR_GPU_SSH_HOST')
        command = ['env', 'XDG_RUNTIME_DIR=/run/user/'+uid, 'systemd-run', '--user', '--wait', '--quiet',
                   '--collect', '--pipe', 'true']
        if remote(cfg, command).returncode:
            raise GPUFault('systemd-run --user')
    return result
