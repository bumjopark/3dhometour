#!/usr/bin/env python3
"""Rescale the plan (x/z) coordinates of a traced home or a fixture spec.

A traced plan whose metre scale was a placeholder (e.g. an assumed 12 m outer
width) puts every wall, room, opening and plan-derived fixture at the wrong size.
Once the plan scale is known (scripts/plan_scale.py and the registration), this
tool writes a new home or spec with every plan coordinate multiplied by the
factor about the plan origin. Heights are left alone: they come from standard
dimensions, not from the plan. Wall thickness is a metric assumption and is kept.

A fixture spec may also move one named group of faces vertically (for example
the counter-height group of a fixture_fit config) when the registration implies
a different counter height. The output records the factor, the shift and their
sources; existing files are never overwritten.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Top-level fields without plan coordinates; anything not here or handled below is refused.
NON_PLAN = {'schemaVersion', 'id', 'kind', 'title', 'description', 'units', 'eyeHeight', 'sources', 'alignment',
            'scaleEstimation', 'splat', 'metrics', 'uncertainties', 'traceProvenance', 'base', 'meshDescription',
            'evidenceUrl', 'roomIds', 'surfaces', 'contactOcclusion', 'sourceVideo', 'initialMode', 'migration',
            'variantProvenance', 'planRescale'}
PLAN = {'floor', 'start', 'rooms', 'walls', 'openings', 'exclusions', 'obstacles', 'fixtures', 'meshInterior'}


def fixture_box(f: dict) -> list:
    """World box of a cardinal fixture, without rounding fitted dimensions."""
    if 'box' in f:
        return list(f['box'])
    turns = f.get('rotationY', 0) / (math.pi / 2)
    if not math.isclose(turns, round(turns), abs_tol=1e-6):
        raise ValueError('Fixture policies require cardinal rotations')
    w, h, d = f['size']
    size = [d, h, w] if round(turns) % 2 else [w, h, d]
    return [f['position'][i] - size[i] / 2 for i in range(3)] + [
        f['position'][i] + size[i] / 2 for i in range(3)]


def set_fixture_box(f: dict, box: list) -> None:
    if any(box[i + 3] <= box[i] for i in range(3)):
        raise ValueError(f"Fixture {f.get('id')} collapsed after rescaling")
    if 'box' in f:
        f['box'] = box
        return
    size = [box[i + 3] - box[i] for i in range(3)]
    f['position'] = [(box[i + 3] + box[i]) / 2 for i in range(3)]
    f['size'] = [size[2], size[1], size[0]] if round(f.get('rotationY', 0) / (math.pi / 2)) % 2 else size


def import_fixture_geometry(spec: dict, home: dict) -> dict:
    """Import fitted geometry into its original box spec; keep evidence/materials."""
    out = copy.deepcopy(spec)
    source = {f['id']: f for f in home['meshInterior']['fixtures'] if f['type'] != 'photo-panel'}
    if set(source) != {f['id'] for f in out['fixtures']}:
        raise ValueError('Fitted home and spec must have identical physical fixture IDs')
    for f in out['fixtures']:
        f['box'] = fixture_box(source[f['id']])
    return out


def scale_xz(home: dict, k: float, policies: dict | None = None) -> dict:
    """Multiply every plan coordinate by k. Unknown top-level fields are refused, not skipped."""
    unknown = set(home) - NON_PLAN - PLAN
    if unknown:
        raise ValueError(f'Unknown fields may hold plan coordinates: {sorted(unknown)}')
    out = copy.deepcopy(home)
    pt = lambda p: [p[0] * k, p[1] * k]
    rect = lambda b: [v * k for v in b]
    if 'floor' in out:
        f = out['floor']
        for key in ('minX', 'maxX', 'minZ', 'maxZ'):
            if key in f:
                f[key] *= k
        if 'footprint' in f:
            f['footprint'] = [pt(p) for p in f['footprint']]
    if 'start' in out:
        out['start'].update(x=out['start']['x'] * k, z=out['start']['z'] * k)
    for room in out.get('rooms', []):
        room['bounds'] = rect(room['bounds'])
        if 'spawn' in room:
            room['spawn'] = pt(room['spawn'])
    for item in out.get('walls', []) + out.get('openings', []):
        item['from'], item['to'] = pt(item['from']), pt(item['to'])
    for item in out.get('exclusions', []) + out.get('obstacles', []):
        item['bounds'] = rect(item['bounds'])
    fixtures = out.get('fixtures', []) + out.get('meshInterior', {}).get('fixtures', [])
    rules = policies['fixtures'] if policies is not None else None
    if rules is not None and set(rules) != {f['id'] for f in fixtures}:
        raise ValueError('Policies must explicitly cover every fixture, with no unknown IDs')
    for f in fixtures:
        if rules is not None:
            rule = rules[f['id']]
            old = fixture_box(f)
            box = old.copy()
            mode = rule['mode']
            if mode == 'scale':
                if rule.get('scale_faces'):
                    raise ValueError('scale_faces only applies to anchor mode')
                for i in (0, 2, 3, 5):
                    box[i] *= k
            elif mode == 'anchor':
                anchor = rule.get('anchor', policies.get('anchor'))
                if not isinstance(anchor, list) or len(anchor) != 2 or not all(math.isfinite(v) for v in anchor):
                    raise ValueError('Anchor mode requires finite [x, z] coordinates')
                for axis, value in zip((0, 2), anchor):
                    for i in (axis, axis + 3):
                        box[i] += value * (k - 1)
                for axis, side in rule.get('scale_faces', []):
                    if axis not in ('x', 'z') or side not in ('min', 'max'):
                        raise ValueError('scale_faces requires plan axis x/z and side min/max')
                    i = {'x': 0, 'z': 2}[axis] + (3 if side == 'max' else 0)
                    box[i] = old[i] * k
            else:
                raise ValueError(f'Unknown fixture policy: {mode}')
            set_fixture_box(f, box)
            if 'evidence_note' in rule:
                f['evidence'] = f.get('evidence', '') + ' ' + rule['evidence_note']
        elif 'box' in f:
            x0, y0, z0, x1, y1, z1 = f['box']
            f['box'] = [x0 * k, y0, z0 * k, x1 * k, y1, z1 * k]
        elif 'position' in f:
            # Uniform x/z scaling commutes with quarter-turn rotations, so local width and depth both scale.
            f['position'] = [f['position'][0] * k, f['position'][1], f['position'][2] * k]
            f['size'] = [f['size'][0] * k, f['size'][1], f['size'][2] * k]
        else:
            raise ValueError(f"Fixture {f.get('id')} has no box or position")
    if rules is not None:
        by_id = {f['id']: f for f in fixtures}
        # Fixture collision volumes follow the resulting geometry, not a second
        # global scaling. Non-fixture obstacles above retain ordinary plan scaling.
        for obstacle in out.get('obstacles', []):
            if 'fixtureId' in obstacle:
                b = fixture_box(by_id[obstacle['fixtureId']])
                obstacle['bounds'] = [b[0], b[2], b[3], b[5]]
    if out.get('splat') or out.get('bakedMesh'):
        raise ValueError('Splat or baked assets carry their own coordinates; rescale them separately')
    return out


def shift_faces(spec: dict, faces, delta: float) -> dict:
    """Move box faces along y, e.g. a fixture_fit 'counter-height' group: [fixture, 'y', min|max|both]."""
    out = copy.deepcopy(spec)
    boxes = {f['id']: f for f in out['fixtures']}
    for fid, axis, side in faces:
        if axis != 'y':
            raise ValueError('Only vertical face groups are shifted; plan axes follow the scale factor')
        box = boxes[fid]['box']
        if side in ('min', 'both'):
            box[1] += delta
        if side in ('max', 'both'):
            box[4] += delta
        if box[4] <= box[1]:
            raise ValueError(f'{fid} collapsed by the shift')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='traced home JSON or fixture spec (box format)')
    parser.add_argument('--factor', type=float, required=True)
    parser.add_argument('--factor-source', required=True, help='file that justifies the factor (recorded with its hash)')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--id', help='new id (required)')
    parser.add_argument('--base', help='for a spec: the rescaled traced home it builds on')
    parser.add_argument('--fixture-policies', type=Path, help='explicit per-fixture scale/anchor/scale_faces JSON')
    parser.add_argument('--fixture-home', type=Path, help='import fitted physical geometry into the input spec first')
    parser.add_argument('--scale-note', help='evidence/limitations for the plan scale, without assuming video validation')
    parser.add_argument('--face-group', nargs=3, metavar=('FIT_CONFIG', 'PARAM_ID', 'DELTA_M'),
                        help='shift one vertical face group of a fixture_fit config')
    parser.add_argument('--set', nargs=2, action='append', default=[], metavar=('KEY', 'JSON'),
                        help='replace a top-level field (e.g. title) with a JSON value')
    args = parser.parse_args()
    if not 0.5 < args.factor < 2:
        raise SystemExit('Refusing an implausible plan factor')
    if args.output.exists():
        raise SystemExit(f'Refusing to overwrite {args.output}')
    data = json.loads(args.input.read_text())
    if args.fixture_home:
        data = import_fixture_geometry(data, json.loads(args.fixture_home.read_text()))
    policies = json.loads(args.fixture_policies.read_text()) if args.fixture_policies else None
    out = scale_xz(data, args.factor, policies)
    provenance = {'tool': 'scripts/rescale_plan.py', 'script_sha256': sha(Path(__file__)),
                  'input': str(args.input), 'input_sha256': sha(args.input), 'plan_factor': args.factor,
                  'factor_source': args.factor_source, 'factor_source_sha256': sha(ROOT / args.factor_source)}
    for name in ('fixture_policies', 'fixture_home'):
        path = getattr(args, name)
        if path:
            provenance[name] = str(path)
            provenance[name + '_sha256'] = sha(path)
    if args.face_group:
        cfg_path, param, delta = args.face_group
        params = {p['id']: p for p in json.loads((ROOT / cfg_path).read_text())['params']}
        out = shift_faces(out, params[param]['faces'], float(delta))
        provenance['vertical_face_shift'] = {'config': cfg_path, 'param': param, 'delta_m': float(delta),
                                             'config_sha256': sha(ROOT / cfg_path)}
    if 'scaleEstimation' in out:
        se = out['scaleEstimation']
        old = se.get('metersPerPixel')
        # Still an estimate (standard sizes, not a survey); the placeholder assumption is replaced, not kept.
        note = args.scale_note or f'Plan factor {args.factor:.4f} from {args.factor_source} (plan-internal door/bathtub sizes and the registration).'
        out['scaleEstimation'] = {**se, 'status': 'estimated', 'confidence': 'low',
                                  'metersPerPixel': old * args.factor if old else None,
                                  'referenceLengthMeters': se.get('referenceLengthMeters', 0) * args.factor or None,
                                  'evidence': note + ' Previous basis: ' + se.get('evidence', ''),
                                  'assumptions': [note] + [a for a in se.get('assumptions', []) if '12m' not in a.replace(' ', '')]}
    if args.id:
        out['id'] = args.id
    if args.base:
        out['base'] = args.base
    for key, value in args.set:
        out[key] = json.loads(value)
    out['planRescale'] = provenance
    args.output.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'output': str(args.output), **provenance}, indent=1))


if __name__ == '__main__':
    main()
