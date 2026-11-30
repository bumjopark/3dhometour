"""Standalone GPU-side installer and probe, sent on stdin over the selected transport."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

FOLDERS = ('jobs/inbox', 'jobs/running', 'jobs/outbox', 'locks', 'models')
PACKAGES = ('torch', 'torchvision', 'transformers', 'easyocr', 'cv2')


class Fault(Exception):
    pass


def model_files(root, model, revision):
    exterior = root/'models/exterior'
    snapshot = exterior/'hf'/('models--'+model.replace('/', '--'))/'snapshots'/revision
    return {
        'easyocr weights': [exterior/'ocr'/name for name in ('craft_mlt_25k.pth', 'korean_g2.pth', 'english_g2.pth')],
        'segmentation weights': [snapshot/name for name in ('config.json', 'preprocessor_config.json', 'model.safetensors')],
        'person detection weights': [root/'models/torch/hub/checkpoints/ssdlite320_mobilenet_v3_large_coco-a79551df.pth'],
    }


def complete(files):
    return all(p.is_file() and p.stat().st_size for p in files)


def dependencies(root, devices):
    if not root.is_absolute():
        raise Fault('ROOMTOUR_GPU_ROOT')
    for directory in ('', *FOLDERS):
        path = root/directory
        if not path.is_dir() or not os.access(path, os.R_OK | os.W_OK | os.X_OK):
            raise Fault('ROOMTOUR_GPU_ROOT' + ('/'+directory if directory else ''))
    for package in PACKAGES:
        try:
            importlib.import_module(package)
        except Exception:
            raise Fault(package) from None
    import torch
    if not devices or not torch.cuda.is_available() or any(i >= torch.cuda.device_count() for i in devices):
        raise Fault('ROOMTOUR_GPU_DEVICES')


def install_marker(root, python):
    identity = hashlib.sha256(os.fsencode(python)).hexdigest()
    return root/('setup-' + identity + '.pending')


def provision(root, python, base, requirements):
    import fcntl
    for directory in FOLDERS:
        (root/directory).mkdir(parents=True, exist_ok=True)
    with (root/'locks/setup.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = install_marker(root, python)
        if not marker.exists() and python.is_file():
            print('setup:existing', file=sys.stderr, flush=True)
            return 'existing interpreter'
        if python.name != 'python' or python.parent.name != 'bin':
            raise Fault('ROOMTOUR_GPU_PYTHON')
        venv = python.parent.parent
        if not marker.exists():
            if venv.exists() or venv.is_symlink():
                raise Fault('ROOMTOUR_GPU_PYTHON')
            marker.touch(exist_ok=False)
        venv.mkdir(parents=True, exist_ok=True)
        os.chdir(root)
        log_path = root/'gpu-install.log'
        with log_path.open('a') as log:
            print('setup:venv', file=sys.stderr, flush=True)
            try:
                result = subprocess.run([base, '-B', '-m', 'venv', str(venv)], stdout=log, stderr=log)
            except OSError:
                raise Fault('base Python executable') from None
            if result.returncode:
                raise Fault('base Python venv/ensurepip')
            print('setup:packages', file=sys.stderr, flush=True)
            with tempfile.NamedTemporaryFile('w', dir=root, suffix='.txt') as req:
                req.write(requirements)
                req.flush()
                result = subprocess.run([str(python), '-B', '-m', 'pip', '--disable-pip-version-check',
                                         'install', '-r', req.name], stdout=log, stderr=log)
            if result.returncode:
                raise Fault('requirements-gpu.txt')
        marker.unlink()
        return 'installed'


def prefetch(root, model, revision, files, devices):
    if not complete(files['easyocr weights']):
        import easyocr
        for languages in (['ko', 'en'], ['en']):
            easyocr.Reader(languages, gpu='cuda:'+str(devices[0]),
                           model_storage_directory=str(files['easyocr weights'][0].parent), verbose=False)
    if not complete(files['segmentation weights']):
        from huggingface_hub import snapshot_download
        snapshot_download(model, revision=revision, cache_dir=str(root/'models/exterior/hf'),
                          allow_patterns=[p.name for p in files['segmentation weights']])
    if not complete(files['person detection weights']):
        from torchvision.models.detection import SSDLite320_MobileNet_V3_Large_Weights
        SSDLite320_MobileNet_V3_Large_Weights.COCO_V1.get_state_dict(progress=False, check_hash=True)


def main(action, config):
    root = Path(config['root'])
    python = Path(config['python'])
    model, revision = config['model'], config['revision']
    # Keep downloaded files, temp files and user caches in the selected GPU workspace.
    os.environ.update(HOME=str(root), XDG_CACHE_HOME=str(root/'.cache'), TORCH_HOME=str(root/'models/torch'),
                      TMPDIR=str(root/'jobs/running'), CUDA_CACHE_DISABLE='1', PYTHONDONTWRITEBYTECODE='1',
                      HF_HUB_DISABLE_TELEMETRY='1', HF_HUB_DISABLE_IMPLICIT_TOKEN='1')
    if action == 'provision':
        return provision(root, python, config['base'], config['requirements'])
    if install_marker(root, python).exists():
        raise Fault('GPU installation incomplete')
    dependencies(root, config['devices'])
    files = model_files(root, model, revision)
    if action == 'prefetch':
        os.chdir(root)
        try:
            prefetch(root, model, revision, files, config['devices'])
        except Exception as exc:
            import traceback
            (root/'gpu-model-error.log').write_text(traceback.format_exc())
            raise Fault(next((k for k, v in files.items() if not complete(v)), 'model loading')) from exc
    for label, paths in files.items():
        if not complete(paths):
            raise Fault(label)
    return 'ready'


if __name__ == '__main__':
    try:
        detail = main(sys.argv[1], json.loads(sys.argv[2]))
        print(json.dumps({'ok': True, 'detail': detail}))
    except (Fault, OSError) as error:
        print(json.dumps({'ok': False, 'detail': str(error) if isinstance(error, Fault) else type(error).__name__}))
        sys.exit(1)
