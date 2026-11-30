#!/usr/bin/env python3
"""Convert preserved manual source-pixel traces into approximate floorplan assets."""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def plan_point(p, origin, scale, mirror_sum_px=None):
    """Keep annotations in source pixels, optionally reflect the world layout."""
    x = p[0] if mirror_sum_px is None else mirror_sum_px - p[0]
    return [round((x - origin[0]) * scale, 8), round((p[1] - origin[1]) * scale, 8)]


def build(house, output_dir=None, trace_path=None, report_dir=None):
    path = ROOT / (trace_path or f'data/research/{house}-manual-trace-v1.json')
    trace = json.loads(path.read_text())
    reference = trace['scaleReference']
    pixels = abs(reference['pixelTo'][0] - reference['pixelFrom'][0])
    scale = reference['approximateMeters'] / pixels
    mirror = trace.get('coordinateTransform', {}).get('mirrorXSumPixels')
    def point(p):
        return plan_point(p, trace['originPixel'], scale, mirror)
    def bounds(b):
        a, c = point(b[:2]), point(b[2:])
        return [min(a[0], c[0]), min(a[1], c[1]), max(a[0], c[0]), max(a[1], c[1])]
    footprint = [point(p) for p in trace['footprintPixels']]
    outer = trace['outerWallCenterlinePixels']
    wall_pixels = [{'id': f'outer-{i+1}', 'from': p, 'to': outer[(i+1) % len(outer)], 'outer': True}
                   for i, p in enumerate(outer)] + trace['walls']
    walls = [{'id': w['id'], 'from': point(w['from']), 'to': point(w['to']),
              'thickness': 0.22 if w.get('outer') else 0.16, 'height': 2.4} for w in wall_pixels]
    rooms = [{**r, 'bounds': bounds(r['bounds']), 'spawn': point(r['spawn'])} for r in trace['rooms']]
    if mirror is not None:
        for room in rooms:
            if 'yaw' in room:
                room['yaw'] = -room['yaw']
    start = point(trace['startPixel'])
    home = {'schemaVersion': 1, 'id': house + '-traced-v1', 'kind': 'floorplan', 'title': trace['title'],
            'description': trace['description'], 'units': 'meters',
            'floor': {'minX': min(p[0] for p in footprint), 'maxX': max(p[0] for p in footprint),
                      'minZ': min(p[1] for p in footprint), 'maxZ': max(p[1] for p in footprint), 'y': 0,
                      'footprint': footprint}, 'eyeHeight': 1.6,
            'start': {'x': start[0], 'z': start[1], 'yaw': 0}, 'rooms': rooms, 'walls': walls,
            'openings': [{**o, 'from': point(o['from']), 'to': point(o['to'])} for o in trace['openings']],
            'exclusions': [{**a, 'bounds': bounds(a['bounds'])} for a in trace['exclusions']],
            'sources': {'video': trace['video'], 'floorplan': trace['sourcePage']},
            'alignment': {'status': 'unverified', 'notes': trace['alignmentNotes']},
            'scaleEstimation': {'status': 'estimated', 'confidence': 'low', 'metersPerPixel': scale,
                                'referenceLengthMeters': reference['approximateMeters'], 'referencePixels': pixels,
                                'evidence': reference['evidence'], 'assumptions': trace['assumptions']},
            'splat': None, 'metrics': {'gpuSeconds': None, 'manualMinutes': None, 'costAmount': None, 'currency': None},
            'uncertainties': trace['uncertainties'],
            'traceProvenance': {'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                'sourcePlanSha256': hashlib.sha256((ROOT / trace['sourcePlan']).read_bytes()).hexdigest(),
                                'method': trace['method']}}
    if mirror is not None:
        home['traceProvenance']['coordinateTransform'] = trace['coordinateTransform']
    target = (output_dir or ROOT / 'viewer/public/homes') / f'{house}-traced-v1.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(home, ensure_ascii=False, indent=2) + '\n')
    report = report_dir or ROOT / f'data/reports/{house}-structure-v1'
    report.mkdir(parents=True, exist_ok=report_dir is None)
    width, height = trace['sourceImageSize']
    mime = 'image/png' if Path(trace['sourcePlan']).suffix == '.png' else 'image/jpeg'
    encoded = base64.b64encode((ROOT / trace['sourcePlan']).read_bytes()).decode()
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           f'<image width="{width}" height="{height}" opacity="0.65" href="data:{mime};base64,{encoded}"/>']
    for area in trace['exclusions']:
        x, z, right, bottom = area['bounds']
        svg.append(f'<rect x="{x}" y="{z}" width="{right-x}" height="{bottom-z}" fill="#df9d25" opacity="0.35"><title>{html.escape(area["reason"])}</title></rect>')
    xy = ' '.join(f'{x},{z}' for x, z in trace['footprintPixels'])
    svg.append(f'<polygon points="{xy}" fill="none" stroke="#08599c" stroke-width="2"/>')
    for wall in wall_pixels:
        a, b = wall['from'], wall['to']
        svg.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#9e245e" stroke-width="2"/>')
    for opening in trace['openings']:
        a, b = opening['from'], opening['to']
        svg.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#008553" stroke-width="4"><title>{html.escape(opening["evidence"])}</title></line>')
    svg.append('</svg>')
    (report / 'trace-overlay.svg').write_text('\n'.join(svg) + '\n')
    print(json.dumps({'home': home['id'], 'rooms': len(rooms), 'walls': len(walls), 'scale': scale,
                      'alignment': 'unverified'}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('houses', nargs='*', default=['pyeongchon84b', 'suwon84a'])
    parser.add_argument('--output-dir', type=Path, help='Private candidate directory before publication')
    parser.add_argument('--trace', type=Path, help='Explicit reviewed navigation trace for one house')
    parser.add_argument('--report-dir', type=Path, help='New private source-overlay directory')
    args = parser.parse_args()
    if args.trace and len(args.houses) != 1:
        parser.error('--trace requires exactly one house')
    for house in args.houses:
        if not house or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in house):
            parser.error('House ID must contain only lowercase letters, digits and hyphens')
        if not (ROOT / (args.trace or f'data/research/{house}-manual-trace-v1.json')).is_file():
            parser.error(f'Missing source trace for {house}')
        build(house, args.output_dir, args.trace, args.report_dir)
