#!/usr/bin/env python3
"""Approach windows with production collisions, capture identical poses at two sizes."""
import argparse,base64,hashlib,html,json,math,os
from pathlib import Path
from urllib.parse import urlencode,urlparse
from playwright.sync_api import sync_playwright
from PIL import Image,ImageStat
from check_publication_suite import CHROME,SMALL,WAYPOINT_ARRIVAL
from exterior_seam_metrics import measure as measure_seam, unobserved as unobserved_seam
ROOT=Path(__file__).resolve().parents[1]
def run(plan_path,output,home_filter=None):
    plan=json.loads(plan_path.read_text());output.mkdir(parents=True,exist_ok=False)
    (output/'plan.json').write_bytes(plan_path.read_bytes())
    cfg=json.loads((ROOT/plan.get('photo_config','configs/visual/exterior-photos.json')).read_text())
    seam_policy=json.loads((ROOT/plan['seam_policy']).read_text())['seam'] if plan.get('seam_policy') else None
    origin=plan.get('local_origin','http://127.0.0.1:4173')
    if urlparse(origin).hostname!='127.0.0.1' or urlparse(origin).scheme!='http':raise ValueError('Loopback only')
    sizes=plan.get('sizes',[[1920,1080,1],[2735,977,1.25]])
    r={'status':'running','plan':str(plan_path),'plan_sha256':hashlib.sha256(plan_path.read_bytes()).hexdigest(),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cases':[],'checks':[],'errors':[]}
    def save():(output/'report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    def check(ok,name):
        r['checks'].append({'name':name,'passed':bool(ok)});save()
        if not ok:raise AssertionError(name)
    def state(p):return p.evaluate('spatialLab.snapshot()')
    def aim(p,yaw,pitch=0):
        for _ in range(18):
            s=state(p);dx=math.remainder(s['yaw']-yaw,2*math.pi);dy=s['pitch']-pitch
            if abs(dx)<.0025 and abs(dy)<.0025:return
            b=p.locator('#viewport').bounding_box();x=b['x']+b['width']/2;y=b['y']+b['height']/3
            p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+max(-200,min(200,dx/.0025)),y+max(-70,min(70,dy/.0025)));p.mouse.up()
        raise AssertionError('Mouse aiming failed')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=CHROME,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        page=browser.new_page(viewport={'width':1280,'height':800});page.set_default_timeout(90000)
        cdp=page.context.new_cdp_session(page)
        page.on('pageerror',lambda e:r['errors'].append(str(e)))
        page.on('console',lambda m:r['errors'].append(m.text) if m.type=='error' and ('Shader Error' in m.text or 'VALIDATE_STATUS' in m.text) else None)
        def small():
            page.set_viewport_size({'width':1280,'height':800});cdp.send('Emulation.setDeviceMetricsOverride',{'width':1280,'height':800,'deviceScaleFactor':1,'mobile':False})
            return page.add_style_tag(content=SMALL)
        try:
            for house in plan['homes']:
                if home_filter and house['id']!=home_filter:continue
                page.goto(origin+'/?'+urlencode({'home':house['id'],**plan.get('params',{})}),wait_until='domcontentloaded')
                page.wait_for_function('id=>window.spatialLab?.snapshot().lastRenderedHome===id && !spatialLab.snapshot().visualOptions.pending',arg=house['id'],timeout=90000)
                page.locator('#walk').click();style=small()
                for window in house['windows']:
                    photo_boundary=any(face.get('status')=='candidate' and window['id'] in face.get('windows',[]) for face in cfg['homes'][house['id']].get('facades',{}).values())
                    measure_boundary=not plan.get('skip_unobserved_diagnostics') or photo_boundary
                    check(window['continuousCoverage']['allFloorCornersInsideSphere'],'continuous support '+house['id']+'/'+window['id'])
                    for view in window['views']:
                        name=house['id']+'-'+window['id']+'-'+view['name'];row={'name':name,'home':house['id'],'window':window['id'],'room':window['room'],'view':view,'captures':[]};r['cases'].append(row);save()
                        if not view['reachable']:
                            row.update(status='unreachable',reason='No collision-safe path to requested window view');save();continue
                        check(view['reachable'],'planned accessible '+name)
                        page.locator('[data-room="'+window['room']+'"]').click();before=state(page)
                        for target in view['path']:
                            p=state(page)['position']
                            if math.hypot(target['x']-p['x'],target['z']-p['z'])<.05:continue
                            aim(page,math.atan2(p['x']-target['x'],p['z']-target['z']))
                            row['moving_to']=target;save();page.locator('#viewport').focus();page.keyboard.down('KeyW')
                            timeout=max(30000,min(60000,math.ceil(math.hypot(target['x']-p['x'],target['z']-p['z'])/.105)*500+5000))
                            try:page.wait_for_function(WAYPOINT_ARRIVAL,arg={'target':target,'start':p},timeout=timeout)
                            finally:page.keyboard.up('KeyW')
                        p=state(page)['position'];aim(page,math.atan2(p['x']-window['position'][0],p['z']-window['position'][2]));pose=state(page)
                        style.evaluate('(e)=>e.remove()')
                        for size in sizes:
                            page.set_viewport_size({'width':size[0],'height':size[1]});cdp.send('Emulation.setDeviceMetricsOverride',{'width':size[0],'height':size[1],'deviceScaleFactor':size[2],'mobile':False})
                            n=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n+2',arg=n,timeout=90000)
                            canvas=page.locator('#viewport canvas').first;box=canvas.bounding_box();image=name+'-'+str(size[0])+'.png';path=output/image
                            clip={'x':math.floor(box['x']+.001),'y':math.floor(box['y']+.001),'width':math.ceil(box['x']+box['width']-.001)-math.floor(box['x']+.001),'height':math.ceil(box['y']+box['height']-.001)-math.floor(box['y']+.001),'scale':1}
                            path.write_bytes(base64.b64decode(cdp.send('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':clip})['data']))
                            pixels=Image.open(path).convert('RGB');deviation=ImageStat.Stat(pixels).stddev
                            if max(deviation)<8:
                                path.rename(path.with_name(path.stem+'-empty.png'));canvas.screenshot(path=str(path),timeout=90000);pixels=Image.open(path).convert('RGB');deviation=ImageStat.Stat(pixels).stddev
                            after=state(page);exterior=after['visualOptions']['outsideState'];a=window['rotationY'];normal=(math.sin(a),math.cos(a));distance=(p['x']-window['position'][0])*normal[0]+(p['z']-window['position'][2])*normal[1]
                            sample={'size':size,'image':image,'pixels':list(pixels.size),'pixel_stddev':deviation,'snapshot':after,'actual_dpr':page.evaluate('devicePixelRatio')};row['captures'].append(sample)
                            if seam_policy and measure_boundary:
                                diagnostics={}
                                for diagnostic in ['alpha','fallback']:
                                    page.evaluate('m=>spatialLab.setExteriorDiagnostic(m)',diagnostic)
                                    frame=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n+2',arg=frame,timeout=90000)
                                    diagnostic_path=output/(path.stem+'-'+diagnostic+'.png')
                                    diagnostic_path.write_bytes(base64.b64decode(cdp.send('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':clip})['data']))
                                    diagnostics[diagnostic]=diagnostic_path
                                sample['seam']=measure_seam(path,diagnostics['alpha'],diagnostics['fallback'],seam_policy,output/(path.stem+'-boundary-samples.npz'))
                                page.evaluate('spatialLab.setExteriorDiagnostic("full")')
                                check(state(page)['position']==pose['position'] and state(page)['yaw']==pose['yaw'] and state(page)['pitch']==pose['pitch'],'diagnostic preserves pose '+image)
                            elif seam_policy:
                                sample['seam']=unobserved_seam()
                            if plan.get('compare_published') and (view['name']=='one-metre' or plan.get('compare_all_views')):
                                page.evaluate('v=>spatialLab.setExteriorVariant(v)',plan.get('baseline_variant','published'))
                                page.wait_for_function('!spatialLab.snapshot().visualOptions.pending',timeout=90000)
                                frame=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n+2',arg=frame,timeout=90000)
                                previous=state(page);previous_path=output/(path.stem+'-published.png');previous_path.write_bytes(base64.b64decode(cdp.send('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':clip})['data']))
                                sample['published_comparison']={'image':previous_path.name,'position':previous['position'],'yaw':previous['yaw'],'pitch':previous['pitch']}
                                check(previous['position']==pose['position'] and previous['yaw']==pose['yaw'] and previous['pitch']==pose['pitch'],'published comparison same pose '+image)
                                if plan.get('comparison_baseline') and seam_policy and measure_boundary:
                                    control_diagnostics={}
                                    for diagnostic in ['alpha','fallback']:
                                        page.evaluate('m=>spatialLab.setExteriorDiagnostic(m)',diagnostic)
                                        frame=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n+2',arg=frame,timeout=90000)
                                        control_path=output/(path.stem+'-control-'+diagnostic+'.png')
                                        control_path.write_bytes(base64.b64decode(cdp.send('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':clip})['data']))
                                        control_diagnostics[diagnostic]=control_path
                                    sample['published_comparison']['seam']=measure_seam(previous_path,control_diagnostics['alpha'],control_diagnostics['fallback'],seam_policy,output/(path.stem+'-control-boundary-samples.npz'))
                                    page.evaluate('spatialLab.setExteriorDiagnostic("full")')
                                    check(state(page)['position']==pose['position'] and state(page)['yaw']==pose['yaw'] and state(page)['pitch']==pose['pitch'],'control diagnostics preserve pose '+image)
                                page.evaluate('v=>spatialLab.setExteriorVariant(v)',plan.get('params',{}).get('exterior','facade-panorama'))
                                page.wait_for_function('!spatialLab.snapshot().visualOptions.pending',timeout=90000)
                                frame=state(page)['frames'];page.wait_for_function('n=>spatialLab.snapshot().frames>n+2',arg=frame,timeout=90000)
                            check(max(deviation)>8,'nonempty image '+image)
                            check(after['position']==pose['position'] and after['yaw']==pose['yaw'] and after['pitch']==pose['pitch'],'same pose on resize '+image)
                            check(sample['actual_dpr']==size[2],'requested device scale '+image)
                            check(before['visualOptions']['outsideState']['worldPositions']==exterior['worldPositions'],'world background fixed '+image)
                            check(not after['errors'] and not exterior['errors'] and not r['errors'],'render errors absent '+image)
                        row.update(before=before,after=after,image=row['captures'][0]['image'],normal_distance_m=distance,source_photo=window['photo'],fallback_for_unobserved=True)
                        row['shared_source_fixture']=cfg['homes'][house['id']].get('photos',{}).get(window['id'],{}).get('sharedFrom')
                        check(after['canOccupy'] and math.hypot(p['x']-view['target']['x'],p['z']-view['target']['z'])<.18,'actual safe approach '+name)
                        if window['photo']:
                            dome=next((d for d in exterior['photoPlates'] if d['fixture']==window['id']),None)
                            check(dome is not None and dome['kind']=='closed-photo-dome','masked photo dome ready '+name)
                            check(math.dist(after['cameraPosition'],dome['position'])<dome['radius'],'camera inside closed support '+name)
                        if seam_policy or plan.get('facade_quality_policy'):
                            facades=[f for f in after['visualOptions']['outsideState'].get('facades',[]) if window['id'] in f['windows']]
                            row['facade_photos']=facades
                            row['requested_distance_pass']=abs(distance-view['requested_distance'])<=.20
                            if facades:check(all(math.dist(after['cameraPosition'],f['anchor'])<f['radius'] for f in facades),'camera inside facade support '+name)
                        row['status']='passed';save();print(name,round(distance,3),flush=True);style=small()
                        if plan.get('lateral_walk_window')==window['id'] and view['name']=='one-metre':
                            row['lateral_walk']=[]
                            if plan.get('lateral_gaze_normal'):aim(page,window['rotationY'])
                            start=state(page);startpos=start['position'];last=0
                            for offset in plan.get('lateral_offsets',[0,.25,.5,.75,1,.75,.5,.25,0,-.25,-.5,-.75,-1,-.75,-.5,-.25,0]):
                                if offset!=last:
                                    # Real strafing with fixed gaze. Stop at each capture;
                                    # the replay is a continuous path, not teleported poses.
                                    sign=1 if offset>last else -1;key='KeyD' if sign>0 else 'KeyA'
                                    page.locator('#viewport').focus();page.keyboard.down(key)
                                    try:page.wait_for_function('a=>{const p=spatialLab.snapshot().position;const d=(p.x-a.start.x)*Math.cos(a.yaw)-(p.z-a.start.z)*Math.sin(a.yaw);return a.sign*(d-a.offset)>=-.035}',arg={'start':startpos,'yaw':start['yaw'],'sign':sign,'offset':offset},timeout=30000)
                                    except Exception:
                                        row['lateral_failure']={'requested_offset':offset,'snapshot':state(page)};save();raise
                                    finally:page.keyboard.up(key)
                                last=offset;style.evaluate('(e)=>e.remove()');shot={'requested_lateral_m':offset,'captures':[]};row['lateral_walk'].append(shot)
                                for size in sizes:
                                    page.set_viewport_size({'width':size[0],'height':size[1]});cdp.send('Emulation.setDeviceMetricsOverride',{'width':size[0],'height':size[1],'deviceScaleFactor':size[2],'mobile':False})
                                    for variant in [plan.get('baseline_variant','auto'),plan['params']['exterior']]:
                                        page.evaluate('v=>spatialLab.setExteriorVariant(v)',variant);page.wait_for_function('!spatialLab.snapshot().visualOptions.pending')
                                        frame=state(page)['frames'];page.wait_for_function('f=>spatialLab.snapshot().frames>f+2',arg=frame)
                                        snapshot=state(page);filename=name+'-lateral-'+str(len(row['lateral_walk']))+'-'+str(size[0])+'-'+variant+'.png'
                                        page.locator('#viewport canvas').first.screenshot(path=str(output/filename),timeout=90000)
                                        shot['captures'].append({'size':size,'variant':variant,'image':filename,'position':snapshot['position'],'yaw':snapshot['yaw'],'pitch':snapshot['pitch'],'canOccupy':snapshot['canOccupy']})
                                check(all(c['position']==shot['captures'][0]['position'] and c['yaw']==start['yaw'] and c['pitch']==start['pitch'] and c['canOccupy'] for c in shot['captures']),'lateral fixed gaze and same pose '+str(offset))
                                save();style=small()
            r['status']='passed'
        except BaseException as e:r.update(status='failed',error=repr(e));raise
        finally:save();browser.close()
    cards=[]
    for c in r['cases']:
        if c.get('status')!='passed':continue
        home=cfg['homes'][c['home']];asset=home.get('photos',{}).get(c['window']);source=''
        if asset and home.get('sourceConfig'):
            input_cfg=json.loads((ROOT/home['sourceConfig']).read_text());row=next(a for a in input_cfg['assets'] if a['id']==asset['sourceAsset'])
            source='<img alt="원본 영상 프레임" src="'+html.escape(os.path.relpath(ROOT/row['sources'][0]['path'],output))+'">'
        if not source and home.get('auditSourceFrames',{}).get(c['window']):
            source='<img alt="원본 영상 프레임" src="'+html.escape(os.path.relpath(ROOT/home['auditSourceFrames'][c['window']],output))+'">'
        note=' · 다른 창 사진 공유' if c.get('shared_source_fixture') else ''
        captures=''.join('<img alt="체험 '+str(s['size'][0])+'" src="'+s['image']+'">' for s in c['captures'])
        cards.append('<article><h2>'+html.escape(c['name'])+'</h2><p>실제 접근 거리 '+str(round(c['normal_distance_m'],2))+'m · 원본 / 체험 두 크기 · 가려진 방향은 예시 풍경'+note+'</p><div>'+source+captures+'</div></article>')
    (output/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>창별 보행 대조</title><style>body{font:15px system-ui;background:#f3f3ec;color:#23382b;margin:24px}article{margin:0 0 32px}div{display:flex;gap:12px}img{width:32%;height:450px;object-fit:contain;background:white}h2{font-size:17px}</style>'+''.join(cards))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan','--config',dest='plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--home');a=p.parse_args();run(a.plan,a.output,a.home)
