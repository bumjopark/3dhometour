#!/usr/bin/env python3
"""Capture two fixture versions at the same start and after real keyboard/mouse input.

An optional unpublished candidate is substituted through Playwright routes only;
the live server and its catalog remain untouched. Only the candidate home JSON
and its explicitly referenced public textures are routed from disk.
"""
import argparse
import json
import math
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run_route(page, config, output, report, save, check):
    """Execute data-defined UI actions; snapshots are read-only feedback."""
    move_timeout=config.get('move_timeout_ms',60000)
    if type(move_timeout) is not int or not 1000<=move_timeout<=180000:
        raise ValueError('Move timeout must be 1000–180000ms')
    report['route'] = []
    def snap():
        return page.evaluate('spatialLab.snapshot()')
    for number, action in enumerate(config['actions']):
        before = snap()
        row = {'action': action, 'before': before, 'status': 'running'}
        report['route'].append(row); save()
        kind = action['kind']
        if kind == 'face':
            target = action['yaw']
            for _ in range(12):
                delta = math.remainder(snap()['yaw'] - target, 2*math.pi)
                if abs(delta) < .015:
                    break
                box = page.locator('#viewport canvas').bounding_box()
                x, y = box['x']+box['width']/2, box['y']+box['height']/4
                page.mouse.move(x,y); page.mouse.down()
                page.mouse.move(x+max(-300,min(300,delta/.0025)),y,steps=3); page.mouse.up()
            check(abs(math.remainder(snap()['yaw']-target, 2*math.pi)) < .015, action['label'])
        elif kind in ('move', 'pressure'):
            page.locator('#viewport').focus(); page.keyboard.down(action['key'])
            try:
                if kind == 'move':
                    page.wait_for_function("a => {const s=spatialLab.snapshot(); if(!s.canOccupy) throw Error('invalid walk'); "
                                           "const v=s.position[a.axis]; return a.op==='lte'?v<=a.value:v>=a.value;}",
                                           arg=action, timeout=move_timeout)
                else:
                    # A collision assertion starts *at* the surface. An explicit,
                    # bounded settling phase lets a route approach it without
                    # relying on frame-rate-dependent final step quantisation.
                    settle = action.get('settle_frames', 0)
                    if settle:
                        if not isinstance(settle, int) or not 1 <= settle <= 30:
                            raise ValueError('settle_frames must be 1–30')
                        page.wait_for_function('n => {const s=spatialLab.snapshot(); return (s.simulationFrames ?? s.frames) >= n;}',
                                               arg=before.get('simulationFrames',before['frames'])+settle, timeout=30000)
                        settled = snap()
                        travel = math.hypot(settled['position']['x']-before['position']['x'],
                                            settled['position']['z']-before['position']['z'])
                        row['settle'] = {'frames':settle, 'distance_m_assumed_scale':travel, 'snapshot':settled}
                        save()
                        check(settled['canOccupy'] and travel <= action['max_settle_distance_m'],
                              action['label']+': bounded approach')
                        before = settled
                    page.wait_for_function('n => {const s=spatialLab.snapshot(); return (s.simulationFrames ?? s.frames) >= n+4;}',
                                           arg=before.get('simulationFrames',before['frames']), timeout=30000)
            finally:
                page.keyboard.up(action['key'])
            after = snap()
            distance = math.hypot(after['position']['x']-before['position']['x'], after['position']['z']-before['position']['z'])
            row['displacement_m_assumed_scale'] = distance
            check(after['canOccupy'] and (distance < .025 if kind == 'pressure' else distance > .01), action['label'])
        elif kind == 'room':
            page.locator('[data-room="'+action['room']+'"]').click()
            page.wait_for_function('r => spatialLab.snapshot().room===r && spatialLab.snapshot().canOccupy', arg=action['room'])
            check(True, action['label'])
        elif kind == 'click':
            page.locator('#'+action['id']).click()
            if action['id'] in ('walk','overview'):
                state = snap()
                check(state['mode']==action['id'] and state['ceilingVisible']==(action['id']=='walk'), action['label'])
        else:
            raise ValueError('Unknown route action: '+kind)
        if 'room' in action and kind != 'room':
            check(snap()['room'] == action['room'], action['label']+': room')
        # Photo rendering intentionally sleeps once settled. A face action that
        # is already at its target changes no camera state and needs no new draw.
        unchanged_face = kind == 'face' and abs(math.remainder(before['yaw']-action['yaw'], 2*math.pi)) < .015
        stable_collision = kind == 'pressure' and distance < .025
        if not (unchanged_face or stable_collision):
            page.wait_for_function('n => spatialLab.snapshot().frames > n', arg=before['frames'], timeout=30000)
        row['reused_stable_frame'] = unchanged_face or stable_collision
        row.update(after=snap(),status='passed'); save()
        if action.get('capture'):
            page.screenshot(path=str(output / f'route-{number:02d}.png'), full_page=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', required=True)
    parser.add_argument('--after', required=True)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--candidate-splat', type=Path,
                        help='Private PLY routed only to the candidate home splat URL; never published')
    parser.add_argument('--assets-dir', type=Path,
                        help='Private esbuild JS directory for pre-publication browser checks')
    parser.add_argument('--before-candidate', type=Path,
                        help='Retained before-home JSON, including when both revisions have the same home ID')
    parser.add_argument('--origin', default='http://127.0.0.1:4173/')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--route-config', type=Path, help='Optional keyboard walking route for the after version')
    parser.add_argument('--plan-factor', type=float, default=1.0,
                        help='after-version plan coordinates = before x factor (scripts/rescale_plan.py); the start is compared after scaling')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'running',
              'versions': [], 'errors': [], 'checks': [], 'candidate_routed': bool(args.candidate)}
    report['routed_inputs'] = {
        stage: {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        for stage, path in [('before', args.before_candidate), ('after', args.candidate)] if path}
    if args.assets_dir:
        report['private_assets'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in sorted(args.assets_dir.glob('*.js'))}
    if args.route_config:
        report.update(route_config=str(args.route_config),
                      route_config_sha256=hashlib.sha256(args.route_config.read_bytes()).hexdigest())

    def save():
        (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')

    def check(ok, name):
        report['checks'].append({'name': name, 'passed': bool(ok)})
        save()
        assert ok, name

    save()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        try:
            for index, home_id in enumerate([args.before, args.after]):
                page = browser.new_page(viewport={'width': 1440, 'height': 1000}, device_scale_factor=1)
                page.on('pageerror', lambda e: report['errors'].append(str(e)))
                page.on('requestfailed', lambda req: report['errors'].append(f'{req.url}: {req.failure}'))
                pending = set()
                page.on('request', lambda req: pending.add(req.url))
                page.on('requestfinished', lambda req: pending.discard(req.url))
                page.on('requestfailed', lambda req: pending.discard(req.url))
                if args.assets_dir:
                    def private_js(route):
                        filename = Path(urlparse(route.request.url).path).name
                        file = (args.assets_dir / filename).resolve()
                        if file.parent != args.assets_dir.resolve() or file.suffix != '.js' or not file.is_file():
                            return route.abort()
                        return route.fulfill(path=str(file), content_type='text/javascript')
                    page.route(urljoin(args.origin, 'assets/*'), private_js)
                candidate = args.before_candidate if index == 0 else args.candidate
                if candidate:
                    home = json.loads(candidate.read_text())
                    assert home['id'] == home_id
                    catalog = json.loads((ROOT / 'viewer/public/homes/index.json').read_text())
                    catalog = [x for x in catalog if x['id'] != home_id]
                    catalog.insert(0, {'id': home_id, 'label': home['title'], 'url': f'./homes/{home_id}.json'})
                    page.route(urljoin(args.origin, 'homes/index.json'),
                               lambda route: route.fulfill(json=catalog))
                    page.route(urljoin(args.origin, f'homes/{home_id}.json'),
                               lambda route: route.fulfill(json=home))
                    if index == 1 and args.candidate_splat:
                        file = args.candidate_splat.resolve()
                        if file.suffix != '.ply' or not file.is_file() or not home.get('splat'):
                            raise ValueError('Private splat requires a PLY and an explicit candidate splat')
                        page.route(urljoin(args.origin, home['splat']['url']),
                                   lambda route, request, file=file: route.fulfill(path=str(file), content_type='application/octet-stream'))
                        report['private_splat'] = {'path': str(args.candidate_splat),
                                                  'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}
                    for fixture in home['meshInterior']['fixtures']:
                        url = fixture.get('material', {}).get('textureUrl')
                        if not url:
                            continue
                        file = (ROOT / 'viewer/public' / url.removeprefix('./')).resolve()
                        assert (ROOT / 'viewer/public').resolve() in file.parents and file.suffix == '.png'
                        page.route(urljoin(args.origin, url),
                                   lambda route, request, file=file: route.fulfill(path=str(file)))
                # Large PLY decodes / Spark worker initialization need not make
                # the page network-idle before its explicit renderer-ready gate.
                page.goto(urljoin(args.origin, '?home=' + home_id),
                          wait_until='domcontentloaded' if args.candidate_splat else 'networkidle', timeout=60000)
                # Keep the render area identical despite different description lengths.
                page.add_style_tag(content='#viewport { height:720px; min-height:720px; max-height:720px; }')
                page.wait_for_function('id => spatialLab?.snapshot().home === id && spatialLab.snapshot().frames > 3',
                                       arg=home_id, timeout=90000)
                page.locator('#walk').click()
                page.wait_for_function("spatialLab.snapshot().mode === 'walk'", timeout=10000)
                page.wait_for_timeout(800)
                if index == 1 and args.candidate_splat:
                    page.wait_for_function('spatialLab.snapshot().splatLoaded', timeout=90000)
                    if page.evaluate('spatialLab.snapshot().coverage.covered'):
                        page.wait_for_function('spatialLab.snapshot().photoShown && spatialLab.snapshot().lastRenderedSplats > 0',timeout=90000)
                start = page.evaluate('spatialLab.snapshot()')
                check(start['canOccupy'] and bool(start['meshInterior']), home_id + ': valid walk start')
                check(start['meshInterior']['viewDependentGeometry'] is False, home_id + ': fixed geometry')
                page.screenshot(path=str(args.output / f'{index + 1}-start.png'), full_page=True)
                # An actual drag and a short forward step reveal projection artifacts.
                box = page.locator('#viewport canvas').bounding_box()
                x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
                page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 60, y, steps=5); page.mouse.up()
                page.locator('#viewport').focus()
                # Software rendering may need several seconds for input-bearing frames.
                page.keyboard.down('KeyW')
                try:
                    page.wait_for_function('s => Math.hypot(spatialLab.snapshot().position.x-s.x, '
                                           'spatialLab.snapshot().position.z-s.z) > .04',
                                           arg=start['position'], timeout=20000)
                finally:
                    page.keyboard.up('KeyW')
                page.wait_for_timeout(500)
                moved = page.evaluate('spatialLab.snapshot()')
                check(moved['canOccupy'] and abs(moved['yaw'] - start['yaw']) > .05, home_id + ': mouse turn')
                distance = math.hypot(moved['position']['x'] - start['position']['x'],
                                      moved['position']['z'] - start['position']['z'])
                check(distance > .01 and moved['canOccupy'], home_id + ': keyboard movement')
                page.screenshot(path=str(args.output / f'{index + 1}-moved.png'), full_page=True)
                report['versions'].append({'home': home_id, 'start': start, 'moved': moved,
                                           'viewport': page.locator('#viewport').bounding_box(),
                                           'distance_m_assumed_scale': distance})
                save()
                if index == 1 and args.route_config:
                    run_route(page, json.loads(args.route_config.read_text()), args.output, report, save, check)
                page.close()
            a, b = [v['start'] for v in report['versions']]
            same_position = all(abs(a['position'][axis] * args.plan_factor - b['position'][axis]) < 1e-6 for axis in ('x', 'z'))
            check(same_position and a['yaw'] == b['yaw'] and a['pitch'] == b['pitch']
                  and a['cameraFov'] == b['cameraFov'], 'same start camera for both versions (plan factor applied)')
            a_box, b_box = [v['viewport'] for v in report['versions']]
            check(a_box['width'] == b_box['width'] and a_box['height'] == b_box['height'],
                  'same render area for both versions (720 CSS pixels high)')
            check(not report['errors'], 'no browser errors')
            report['status'] = 'passed'
        except BaseException as error:
            report.update(status='failed', error=repr(error))
            try:
                report['failure_snapshot'] = page.evaluate('window.spatialLab?.snapshot() ?? null')
                report['pending_requests'] = sorted(pending)
                page.screenshot(path=str(args.output/'failure.png'), full_page=True, timeout=10000)
            except Exception as capture_error:
                report['failure_capture_error'] = str(capture_error)
            raise
        finally:
            report['finished_at'] = datetime.now(timezone.utc).isoformat()
            save()
            browser.close()
    print(json.dumps({'status': report['status'], 'checks': len(report['checks'])}))


if __name__ == '__main__':
    main()
