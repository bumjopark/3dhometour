"""Validate a source-backed occupied-home area input, never evaluation truth."""
import hashlib
import math
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def normalized(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(value))).casefold()


def validate(area, plan_identity, root=ROOT):
    if not isinstance(plan_identity, dict):
        raise ValueError('Public area requires separately declared plan identity')
    for key in ('complex', 'unit_type'):
        if not area.get(key) or normalized(area[key]) != normalized(plan_identity.get(key, '')):
            raise ValueError('Public area / plan identity mismatch: ' + key)
    value = area.get('area_m2')
    if type(value) not in (int, float) or not math.isfinite(value) or not 80 <= value <= 89.99:
        raise ValueError('Public exclusive area must be 80–89.99m²')
    if area.get('cohort') != 'L':
        raise ValueError('Public area fallback is restricted to occupied-home inputs')
    parsed = urlparse(area.get('url', ''))
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Public source HTTPS URL required')
    path = root / area['source_path']
    if path.is_symlink() or not path.resolve().is_relative_to((root/'data').resolve()) or not path.is_file():
        raise ValueError('Private source snapshot must be a project file')
    if path.suffix != '.txt' or path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError('Use a UTF-8 text snapshot of the original public page, at most10MB')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != area.get('source_sha256'):
        raise ValueError('Public area source hash mismatch')
    quote = area.get('evidence_quote', '')
    if not quote or quote not in path.read_text(encoding='utf-8'):
        raise ValueError('Public area quote is absent from source snapshot')
    if any(normalized(area[k]) not in normalized(quote) for k in ('complex', 'unit_type')):
        raise ValueError('Public area quote must establish the same complex and type')
    if not re.search(r'(?<![a-z0-9])'+re.escape(normalized(area['unit_type']))+r'(?![a-z0-9])', normalized(quote)):
        raise ValueError('Public area type must be an exact printed type, not a prefix')
    observed = {float(m) for m in re.findall(r'전용(?:면적)?[^\d]{0,30}(8\d\.\d{1,4})(?!\d)', quote)}
    if observed != {float(value)}:
        raise ValueError('Public quote needs one explicitly labeled exclusive area; supply area is not enough')
    return {'area_m2': float(value), 'method': 'source-backed-public-area-input',
            'complex': area['complex'], 'unit_type': area['unit_type'],
            'source_url': area['url'], 'path': area['source_path'], 'sha256': digest,
            'evidence_quote': quote, 'role': 'input-preparation-only-not-ground-truth',
            'operator_area_values': 1, 'operator_geometry_values': 0}
