#!/usr/bin/env python3
"""Opt-in visual comparisons via real UI input; immutable reports, no camera hooks."""
import argparse, base64, hashlib, json, math, statistics, time, shutil
from pathlib import Path
from urllib.parse import urlencode, urlparse
from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright
from browser_fixture_comparison import run_route
from check_publication_suite import SMALL

ROOT = Path(__file__).resolve().parents[1]
CHROME = None  # Imported by capture tools. Playwright selects its installed browser.

def verified_reuse_cases(report_path,config,reference):
    old=json.loads(report_path.read_text())
    if old['config_sha256']!=hashlib.sha256(config.read_bytes()).hexdigest():raise ValueError('Reused capture configuration changed')
    result={}
    for row in old['cases']:
        if row.get('pixel_equal') is not True:continue
        image=report_path.parent/row['image'];base=reference/row['image']
        a=Image.open(image).convert('RGB');b=Image.open(base).convert('RGB')
        if a.size!=b.size or ImageChops.difference(a,b).getbbox():raise ValueError('Reused comparison pixels do not match original reference')
        if row['name'] in result:raise ValueError('Duplicate reused case')
        result[row['name']]={**row,'reused_from':str(image),'reused_report_sha256':hashlib.sha256(report_path.read_bytes()).hexdigest()}
    return result

def run(config, output, reference=None, reuse_report=None):
    cfg = json.loads(config.read_text()); output.mkdir(parents=True, exist_ok=False)
    (output/'config.json').write_bytes(config.read_bytes())
    origin=cfg.get('local_origin','http://127.0.0.1:4173')
    if urlparse(origin).hostname not in ['127.0.0.1','localhost'] or urlparse(origin).scheme!='http':
        raise ValueError('Visual experiments require a loopback HTTP origin')
    report = {'config': str(config), 'config_sha256': hashlib.sha256(config.read_bytes()).hexdigest(),
              'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'status': 'running', 'cases': [], 'errors': []}
    reused=verified_reuse_cases(reuse_report,config,reference) if reuse_report else {}
    def save(): (output/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    def state(p): return p.evaluate('spatialLab.snapshot()')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME, args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        report['browser_version']=browser.version
        try:
            for size in cfg['sizes']:
                context=browser.new_context(viewport={'width':size[0],'height':size[1]},device_scale_factor=size[2])
                page=context.new_page();page.set_default_timeout(90000);page.on('pageerror',lambda e:report['errors'].append(str(e)))
                page.on('console',lambda m:report['errors'].append(m.text) if m.type=='error' and ('Shader Error' in m.text or 'VALIDATE_STATUS' in m.text) else None)
                cdp=context.new_cdp_session(page)
                def capture(canvas,path,jpeg=False):
                    if cfg.get('capture_method')=='locator' or (reference and cfg.get('capture_method')!='cdp'):
                        # Pixel preservation uses the identical locator method
                        # as the pre-edit baseline, including fractional-DPR clips.
                        canvas.screenshot(path=str(path),timeout=60000)
                        return
                    # Direct compositor capture avoids locator's extra stability
                    # frames on an already fixed camera (very slow in SwiftShader).
                    box=canvas.bounding_box();clip={'x':math.floor(box['x']+.001),'y':math.floor(box['y']+.001),
                        'width':math.ceil(box['x']+box['width']-.001)-math.floor(box['x']+.001),
                        'height':math.ceil(box['y']+box['height']-.001)-math.floor(box['y']+.001),'scale':size[2]}
                    args={'format':'jpeg' if jpeg else 'png','captureBeyondViewport':True,'clip':clip}
                    if jpeg:args['quality']=80
                    path.write_bytes(base64.b64decode(cdp.send('Page.captureScreenshot',args)['data']))
                    # Asynchronous compositor reads can observe a discarded
                    # drawing buffer. Keep every failed sample; investigations
                    # use zero retries, while older workflows allow locator sync.
                    retries=cfg.get('empty_capture_retries',2)
                    for attempt in range(retries+1):
                        im=Image.open(path).convert('RGB');w,h=im.size
                        spread=max(ImageStat.Stat(im.crop((w*.1,h*.12,w*.9,h*.70))).stddev)
                        report.setdefault('capture_quality',[]).append({'image':path.name,'attempt':attempt,'stddev':spread})
                        if spread>=2:return
                        if attempt==retries:raise AssertionError('Empty capture: '+path.name)
                        failed=path.with_name(path.stem+f'-empty-{attempt}'+path.suffix);path.rename(failed)
                        report.setdefault('capture_retries',[]).append({'image':path.name,'retained_empty':failed.name,'stddev':spread})
                        n=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n',arg=n,timeout=30000)
                        canvas.screenshot(path=str(path),timeout=60000)

                for view in cfg['views']:
                    if view.get('sizes') and size[0] not in view['sizes']:continue
                    baseline_fps=None
                    for option in cfg['options']:
                        name=f"{view['home']}-{view.get('id',view['room'])}-{size[0]}-{option['name']}"
                        if name in reused:
                            row=reused[name];shutil.copyfile(reuse_report.parent/row['image'],output/row['image']);report['cases'].append(row);save();continue
                        effective_params={**option.get('params',{}),**option.get('params_by_size',{}).get(str(size[0]),{})}
                        query={'home':view['home'],**effective_params}
                        page.goto(origin+'/?'+urlencode(query),wait_until='domcontentloaded')
                        page.wait_for_function('id=>window.spatialLab?.snapshot().lastRenderedHome===id',arg=view['home'],timeout=90000)
                        page.locator('#walk').click(); page.locator('[data-room="'+view['room']+'"]').click()
                        if view.get('actions'):
                            style=page.add_style_tag(content=SMALL)
                            def route_check(ok,label):
                                if not ok:raise AssertionError(label)
                            run_route(page,{'actions':view['actions'],'move_timeout_ms':45000},output,report,save,route_check)
                            report.setdefault('walk_routes',{})[name]=report.pop('route')
                            style.evaluate('(e)=>e.remove()')
                        if view.get('look_at'):
                            s=state(page);x,y,z=view['look_at'];p=s['position']
                            view={**view,'yaw':math.atan2(p['x']-x,p['z']-z),'pitch':math.atan2(y-s['eyeY'],math.hypot(p['x']-x,p['z']-z))}
                        if 'yaw' in view or 'pitch' in view:
                            target_yaw=view.get('yaw',state(page)['yaw']);target_pitch=view.get('pitch',state(page)['pitch'])
                            for _ in range(12):
                                s=state(page);dx=math.remainder(s['yaw']-target_yaw,2*math.pi);dy=s['pitch']-target_pitch
                                if abs(dx)<.003 and abs(dy)<.003:break
                                box=page.locator('#viewport').bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/3
                                page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+max(-250,min(250,dx/.0025)),y+max(-180,min(180,dy/.0025)));page.mouse.up()
                            s=state(page)
                            if abs(math.remainder(s['yaw']-target_yaw,2*math.pi))>.003 or abs(s['pitch']-target_pitch)>.003:raise AssertionError('Configured mouse orientation not reached')
                        # Full-size SwiftShader converges to the existing minimum. This is
                        # a readiness check, not a renderer override or a production hook.
                        page.wait_for_timeout(9000)
                        if state(page)['rendering']['scale']!=.5: page.wait_for_timeout(6000)
                        page.wait_for_function('!spatialLab.snapshot().visualOptions?.pending',timeout=45000)
                        a=state(page); t=time.monotonic(); page.wait_for_timeout(cfg.get('fps_seconds',3)*1000)
                        page.wait_for_function('n=>spatialLab.snapshot().frames>=n+4',arg=a['frames'],timeout=90000)
                        b=state(page)
                        for key,value in cfg.get('expected_appearance',{}).items():
                            if b['visualOptions'].get(key)!=value:raise AssertionError('Unexpected appearance '+key)
                        if 'expected_auto_lens_threshold' in cfg:
                            box=page.locator('#viewport').bounding_box()
                            expected=query.get('lens') or ('panini50' if box['width']/box['height']>cfg['expected_auto_lens_threshold'] else 'wide70cap110')
                            if b['visualOptions']['lens']!=expected or b['visualOptions']['lensUnavailable']:
                                raise AssertionError('Automatic lens did not match actual viewport aspect')
                        if cfg.get('require_requested_lens') and (b['visualOptions']['lens']!=query.get('lens') or b['visualOptions']['lensUnavailable']):
                            raise AssertionError('Requested lens was not actually rendered')
                        if cfg.get('assert_curved_buffer_policy') and b['rendering'].get('preserveDrawingBuffer')!=(query.get('lens')=='panini50'):
                            raise AssertionError('Drawing buffer retention must be limited to Panini50')
                        duration=time.monotonic()-t;fps=(b['frames']-a['frames'])/duration
                        fps_samples=[{'fps':fps,'seconds':duration,'start':a['frames'],'end':b['frames']}]
                        for _ in range(cfg.get('fps_samples',1)-1):
                            start_sample=state(page);sample_t=time.monotonic()
                            page.wait_for_timeout(cfg.get('fps_seconds',3)*1000)
                            page.wait_for_function('n=>spatialLab.snapshot().frames>=n+4',arg=start_sample['frames'],timeout=90000)
                            end_sample=state(page);sample_duration=time.monotonic()-sample_t
                            fps_samples.append({'fps':(end_sample['frames']-start_sample['frames'])/sample_duration,'seconds':sample_duration,'start':start_sample['frames'],'end':end_sample['frames']})
                        fps=statistics.median(s['fps'] for s in fps_samples)
                        if baseline_fps is None: baseline_fps=fps
                        row={'name':name,'view':view,'size':size,'option':{**option,'params':effective_params},'url':'/?'+urlencode(query),
                             'fps':fps,'fps_samples':fps_samples,'fps_ratio':fps/baseline_fps if baseline_fps else None,'snapshot':b,
                             'sample_start_rendering':a['rendering'],'frame_start':a['frames'],'frame_end':b['frames'],'sample_seconds':duration}
                        report['cases'].append(row);save()
                        canvas=page.locator('#viewport canvas').first
                        path=output/(name+'.png');capture(canvas,path)
                        row['image']=path.name
                        row['image_pixels']=list(Image.open(path).size)
                        if reference:
                            old=Image.open(reference/path.name).convert('RGB'); new=Image.open(path).convert('RGB')
                            diff=ImageChops.difference(old,new); row['pixel_equal']=old.size==new.size and diff.getbbox() is None
                            if not row['pixel_equal']: raise AssertionError('Default pixels changed: '+name)
                        if cfg.get('rotation') and (not cfg.get('rotation_views') or view in cfg['rotation_views']):
                            row['rotation']=[]
                            for step in range(6):
                                if step:
                                    box=canvas.bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
                                    for _ in range(4):
                                        delta=state(page)['yaw']-(b['yaw']+step*math.pi/12)
                                        if abs(delta)<.003:break
                                        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+delta/.0025,y);page.mouse.up()
                                    n=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n+1',arg=n,timeout=30000)
                                rp=output/f'{name}-turn-{step}.jpg';capture(canvas,rp,True)
                                row['rotation'].append({'image':rp.name,'yaw':state(page)['yaw']})
                                if abs(state(page)['yaw']-(b['yaw']+step*math.pi/12))>.003:raise AssertionError('Rotation input missed 15 degree target')
                        if b['errors'] or any((b.get('visualOptions',{}).get(k) or {}).get('errors') for k in ['outsideState','lookState','furnitureState']): raise AssertionError('Viewer errors: '+str(b))
                        save();print(name,round(fps,2),flush=True)
                context.close()
            if report['errors']: raise AssertionError(str(report['errors']))
            report['status']='passed'
        except BaseException as e:report.update(status='failed',error=str(e));raise
        finally:save();browser.close()
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--reference',type=Path);p.add_argument('--reuse-report',type=Path,help='Only after publisher proves identical full build');a=p.parse_args();run(a.config,a.output,a.reference,a.reuse_report)
