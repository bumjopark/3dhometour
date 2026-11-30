"""Read Roomtour deployment settings at dispatch time. No import-time I/O."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shlex

ENV_FILE = Path(__file__).resolve().parents[1] / '.env'


def read_settings(env_file=ENV_FILE, environ=None, *, keys=None):
    """Read KEY=VALUE at use time. A key filter also supports shell-quoted model files."""
    values = {}
    if env_file.is_file():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            key, separator, value = line.partition('=')
            key = key.strip()
            if keys is not None and (not separator or key not in keys):
                continue
            if not separator:
                raise ValueError('Invalid KEY=VALUE line in .env')
            value = value.strip()
            if keys is not None:
                value = ' '.join(shlex.split(value, comments=True))
            elif len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            values[key] = value
    environment = os.environ if environ is None else environ
    values.update(environment if keys is None else {k: environment[k] for k in keys if k in environment})
    return values


def usage_ledger(env_file=ENV_FILE, environ=None):
    settings = read_settings(env_file, environ, keys=('ROOMTOUR_WORK_DIR', 'ROOMTOUR_USAGE_LEDGER'))
    work = env_file.parent / Path(settings.get('ROOMTOUR_WORK_DIR') or 'work').expanduser()
    override = settings.get('ROOMTOUR_USAGE_LEDGER')
    return env_file.parent / Path(override).expanduser() if override else work / 'vlm-usage.jsonl'


def private_directory(path, setting):
    root = ENV_FILE.parent
    resolved = (root / Path(path).expanduser()).resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise ValueError(f'{setting} must be inside the repository')
    first = resolved.relative_to(root).parts[0]
    if first.startswith('.') or first in ('viewer', 'configs'):
        raise ValueError(f'{setting} must be a private work directory')
    return resolved


def work_directory():
    values = read_settings(keys=('ROOMTOUR_WORK_DIR',))
    return private_directory(values.get('ROOMTOUR_WORK_DIR') or 'work', 'ROOMTOUR_WORK_DIR')


def window_video_directory():
    values = read_settings(keys=('ROOMTOUR_WINDOW_VIDEO_DIR',))
    return private_directory(values.get('ROOMTOUR_WINDOW_VIDEO_DIR') or work_directory()/'window-videos',
                             'ROOMTOUR_WINDOW_VIDEO_DIR')


def nonnegative_gpu(value):
    if not re.fullmatch(r'[0-9]+', str(value)):
        raise ValueError('GPU index must be a nonnegative integer')
    return int(value)


def _devices(values):
    try:
        return tuple(nonnegative_gpu(v.strip()) for v in values.get('ROOMTOUR_GPU_DEVICES', '0').split(','))
    except ValueError:
        raise ValueError('Invalid ROOMTOUR_GPU_DEVICES') from None


@dataclass(frozen=True)
class GpuSettings:
    mode: str
    root: str
    python: str
    devices: tuple[int, ...]
    host: str
    ssh_config: Path | None


def load_gpu(env_file=ENV_FILE, environ=None, *, probe=False):
    v = read_settings(env_file, environ)
    mode = v.get('ROOMTOUR_GPU_MODE', '')
    required = ['ROOMTOUR_GPU_MODE', 'ROOMTOUR_GPU_ROOT', 'ROOMTOUR_GPU_PYTHON']
    if mode == 'ssh':
        required.append('ROOMTOUR_GPU_SSH_HOST')
    if probe:
        required = [key for key in required if key not in ('ROOMTOUR_GPU_ROOT', 'ROOMTOUR_GPU_PYTHON')]
    missing = [key for key in required if not v.get(key)]
    if missing:
        raise ValueError('Missing ' + ', '.join(missing))
    if mode not in ('local', 'ssh'):
        raise ValueError('Invalid ROOMTOUR_GPU_MODE')
    root = v.get('ROOMTOUR_GPU_ROOT', '')
    if not probe and not Path(root).is_absolute():
        raise ValueError('ROOMTOUR_GPU_ROOT requires an absolute path')
    host = v.get('ROOMTOUR_GPU_SSH_HOST', '')
    if mode == 'ssh' and (host.startswith('-') or re.search(r'[\s/\x00]', host)):
        raise ValueError('Invalid ROOMTOUR_GPU_SSH_HOST')
    config = v.get('ROOMTOUR_GPU_SSH_CONFIG')
    try:
        devices = _devices(v)
    except ValueError:
        if not probe:
            raise
        devices = ()  # The ordered probe reports this after checking imports.
    return GpuSettings(mode, root, v.get('ROOMTOUR_GPU_PYTHON', ''), devices, host,
                       env_file.parent / Path(config).expanduser() if config else None)


def batch_options(lane, env_file=ENV_FILE, environ=None):
    """Read scheduling options when launching a batch child; transport is validated by the sender."""
    values = read_settings(env_file, environ)
    cpus = values.get('ROOMTOUR_CPUS', '')
    nice = values.get('ROOMTOUR_NICE', '')
    prefix = []
    if cpus:
        if not re.fullmatch(r'\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*', cpus):
            raise ValueError('Invalid ROOMTOUR_CPUS')
        prefix.extend(['taskset', '-c', cpus])
    if nice:
        if not re.fullmatch(r'-?\d+', nice) or not -20 <= int(nice) <= 19:
            raise ValueError('Invalid ROOMTOUR_NICE')
        prefix.extend(['nice', '-n', nice])
    devices = _devices(values)
    return prefix, devices[lane % len(devices)]
