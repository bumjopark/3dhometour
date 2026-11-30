#!/usr/bin/env python3
"""One Chromium instance: deep target-home checks, other-home smoke, review and cost UI.

Navigation uses real mouse/key input at a small raster size, then restores the
requested full sizes for layout captures. No camera/physics state is mutated.
"""
import argparse,hashlib,json,math,time,random,base64,struct
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright
from browser_fixture_comparison import run_route
from check_home_comparison_browser import check_comparison
from browser_furnishing_review import capture_review
ROOT=Path(__file__).resolve().parents[1]
CHROME = None  # Imported by capture tools. Playwright selects its installed browser.
SMALL='#viewport{width:426px!important;height:240px!important;min-height:240px!important;max-height:240px!important}'

# A radius-only arrival can turn early and cut a doorway corner (WO23 replay03).
# Wait until crossing the waypoint plane; the .115m cap bounds one 0.105m step.
WAYPOINT_ARRIVAL = 'a=>{const s=spatialLab.snapshot();if(!s.canOccupy)throw Error("walk penetrated solid");const p=s.position,t=a.target,o=a.start,d=Math.hypot(p.x-t.x,p.z-t.z),past=(p.x-t.x)*(t.x-o.x)+(p.z-t.z)*(t.z-o.z)>=0;return d<.115&&(past||d<.012)}'

def run(config, navigation, output):
    output.mkdir(parents=True,exist_ok=False)
    cfg=json.loads(config.read_text());origin=cfg.get('local_origin','http://127.0.0.1:4173').rstrip('/')
    home=json.loads((ROOT/cfg['home_source']).read_text());plan=json.loads(navigation.read_text())
    report={'status':'running','browser_launches':0,'home':home['id'],'checks':[],'errors':[],'stages':[],
            'walks':[],'video_segments':[],'video_playback':[],'playback_verified':False,'iframe_responses':[],'network_failures':[],
            'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'config_sha256':hashlib.sha256(config.read_bytes()).hexdigest(),'home_sha256':hashlib.sha256((ROOT/cfg['home_source']).read_bytes()).hexdigest(),
            'walk_render_css':[426,240],'layout_render_css':'unmodified full-size review iframe'}
    def save():(output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    def check(ok,name):
        report['checks'].append({'name':name,'passed':bool(ok)});save()
        if not ok:raise AssertionError(name)
    def stage(name):
        now=time.monotonic()
        if report['stages']:report['stages'][-1]['seconds']=now-report['stages'][-1].pop('started')
        report['stages'].append({'name':name,'started':now});save()
    def state(page):return page.evaluate('spatialLab.snapshot()')
    def ready(page,id):
        page.wait_for_function('id=>{const s=window.spatialLab?.snapshot();if(s?.errors?.length)throw Error(s.errors.join());return s?.home===id&&s.lastRenderedHome===id&&s.frames>0}',arg=id,timeout=90000)
    def frame_after(page,n):page.wait_for_function('n=>spatialLab.snapshot().frames>n',arg=n,timeout=30000)
    def pose(s):return {k:s[k] for k in ['position','yaw','pitch','cameraFov','mode']}
    def face(page,yaw):
        for _ in range(12):
            delta=math.remainder(state(page)['yaw']-yaw,2*math.pi)
            if abs(delta)<.004:return
            box=page.locator('#viewport').bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/4
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+max(-300,min(300,delta/.0025)),y);page.mouse.up()
        raise AssertionError('Mouse did not reach requested yaw')
    started=time.monotonic();page=None
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=CHROME,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        report['browser_launches']+=1
        context=browser.new_context(viewport={'width':1280,'height':800})
        page=context.new_page();page.on('pageerror',lambda e:report['errors'].append(str(e)))
        page.on('response',lambda r:report['iframe_responses'].append({'url':r.url,'status':r.status}) if 'youtube-nocookie.com/embed/' in r.url else None)
        page.on('requestfailed',lambda r:report['network_failures'].append({'url':r.url,'failure':r.failure}) if 'youtube' in r.url else None)
        # Readiness is state-based; the style is installed before first rendering.
        page.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent="+json.dumps(SMALL)+";document.head.append(s)},{once:true})")
        try:
            stage('target-navigation')
            page.goto(origin+'/?home='+home['id'],wait_until='domcontentloaded');ready(page,home['id'])
            page.locator('#walk').click();check(state(page)['canOccupy'],'valid target start')
            check(plan['passed'] and len(plan['rooms'])==len(home['rooms']),'all room swept paths proven')
            # Traverse the whole route without clicking room teleports.
            for walk in plan['walks']:
                row={'room':walk['room'],'status':'running','positions':[]};report['walks'].append(row);save()
                for target in walk['path']:
                    s=state(page);a=s['position'];distance=math.hypot(a['x']-target['x'],a['z']-target['z'])
                    if distance<.08:continue
                    face(page,math.atan2(a['x']-target['x'],a['z']-target['z']))
                    row['target']=target;row['segment_start']=a;save()
                    # Movement is capped at .105m per rendered simulation frame.
                    # A long valid corridor can exceed20s under SwiftShader;
                    # scale only the wait budget, never the arrival/collision test.
                    segment_timeout=max(20000,min(60000,math.ceil(distance/.105)*500+5000))
                    row['segment_timeout_ms']=segment_timeout;save()
                    page.locator('#viewport').focus();page.keyboard.down('KeyW')
                    try:
                        page.wait_for_function(WAYPOINT_ARRIVAL,arg={'target':target,'start':a},timeout=segment_timeout)
                    finally:page.keyboard.up('KeyW')
                    s=state(page);row['positions'].append(s['position']);save()
                s=state(page);check(s['canOccupy'] and s['room']==walk['room'],'walk reached '+walk['room'])
                check(page.locator('#room-video').get_attribute('data-video-room')==s['room'],'walking video button follows '+walk['room'])
                row.update(status='passed',position=s['position']);save()
            # Existing configured collision route remains part of the new suite.
            run_route(page,json.loads((ROOT/cfg['browser_route']).read_text()),output,report,save,check)
            report['collision_route']=report.pop('route');save()
            stage('target-video-and-furniture')
            page.locator('#overview').click();initial=pose(state(page))
            intervals=list(dict.fromkeys((s['video'],s['startSeconds'],s['endSeconds']) for s in home.get('roomVideo',[])))
            playback_samples=set(random.Random('WO23:'+home['id']).sample(intervals,min(5,len(intervals))))
            for room in home['rooms']:
                page.locator('[data-room="'+room['id']+'"]').click();segments=[s for s in home.get('roomVideo',[]) if s['room']==room['id']]
                check(page.locator('#room-video').is_enabled()==bool(segments),'video availability '+room['id'])
                check(pose(state(page))==initial,'overview selection preserves camera '+room['id'])
                if not segments:continue
                page.locator('#room-video').click()
                for i,segment in enumerate(segments):
                    if len(segments)>1:page.locator('#room-video-segments').select_option(str(i))
                    iframe=page.locator('#room-video-player iframe')
                    url=iframe.get_attribute('src');parsed=urlparse(url);qs=parse_qs(parsed.query);video=next(v for v in home['videos'] if v['id']==segment['video'])
                    check(parsed.netloc=='www.youtube-nocookie.com' and parsed.path=='/embed/'+video['youtubeId'] and qs['start']==[str(segment['startSeconds'])] and qs['end']==[str(segment['endSeconds'])],'video segment '+room['id']+'/'+str(i))
                    check(page.locator('#room-video-warning').is_visible()==(video['sameUnit'] is not True),'unit warning '+room['id']+'/'+str(i))
                    report['video_segments'].append({'room':room['id'],'index':i,'url':url})
                    interval=(segment['video'],segment['startSeconds'],segment['endSeconds'])
                    if interval in playback_samples:
                        playback_samples.remove(interval);probe={'room':room['id'],'index':i,'url':url}
                        try:
                            f=iframe.element_handle().content_frame()
                            f.wait_for_function("()=>document.querySelector('video')?.readyState>=2 || document.querySelector('.ytp-error-content-wrap')?.innerText?.trim() || location.href.startsWith('chrome-error:')",timeout=15000)
                            probe['state']=f.evaluate("()=>{const v=document.querySelector('video');return {url:location.href,video:v?{currentTime:v.currentTime,readyState:v.readyState,paused:v.paused}:null,message:document.body?.innerText?.slice(0,500)}}")
                        except Exception as e:probe['probe_error']=str(e)[:300]
                        report['video_playback'].append(probe);save()
                        page.screenshot(path=str(output/f'video-{len(report["video_playback"])}.png'),timeout=30000)
                before=pose(state(page));page.keyboard.press('KeyW');page.keyboard.press('ArrowUp')
                check(pose(state(page))==before,'modal ignores movement '+room['id'])
                page.keyboard.press('Escape');page.wait_for_function('!spatialLab.snapshot().roomVideoOpen');page.locator('#room-video-player iframe').wait_for(state='detached')
                check(pose(state(page))==before,'modal returns exact pose '+room['id'])
            # Pointer lock and held-key clearing are exercised separately in walk mode.
            with_video=next((r for r in home['rooms'] if any(s['room']==r['id'] for s in home.get('roomVideo',[]))),None)
            if with_video:
                page.locator('#walk').click();page.locator('[data-room="'+with_video['id']+'"]').click();page.locator('#enter-walk').click();page.wait_for_function('!!document.pointerLockElement')
                page.keyboard.down('KeyW');page.locator('#room-video').evaluate('b=>b.click()');s=state(page);page.keyboard.up('KeyW')
                check(page.evaluate('!document.pointerLockElement'),'modal releases pointer lock')
                page.locator('#close-room-video').click();page.wait_for_function('n=>spatialLab.snapshot().simulationFrames>n+2',arg=s['simulationFrames'])
                check(pose(state(page))==pose(s),'modal clears held key and preserves walk pose')
            if home.get('furnishings'):
                page.locator('#walk').click()
                for room in home['rooms']:
                    page.locator('[data-room="'+room['id']+'"]').click();s=state(page)
                    check(s['furnishings']['count']==len(home['furnishings']) and s['furnishings']['visible'] and s['canOccupy'],'furnished room '+room['id'])
                    page.locator('#furnishings-toggle').uncheck();check(not state(page)['furnishings']['visible'] and pose(state(page))==pose(s),'hide examples '+room['id'])
                    page.locator('#furnishings-toggle').check();check(state(page)['furnishings']['visible'] and state(page)['canOccupy'],'show examples '+room['id'])
                qa_path=cfg.get('browser',{}).get('furnishings_qa')
                if qa_path:
                    qa=json.loads((ROOT/qa_path).read_text())
                    for phase in ['route','toggle_route','toggle_recovery_route']:
                        run_route(page,json.loads((ROOT/qa[phase]).read_text()),output,report,save,check)
                        report.setdefault('furnishing_routes',{})[phase]=report.pop('route')
                        if phase=='toggle_route':check(not state(page)['furnishings']['visible'],'reject enable inside hidden solid')
                        if phase=='toggle_recovery_route':check(state(page)['furnishings']['visible'] and state(page)['canOccupy'],'enable after stepping into clear space')
            if cfg.get('browser',{}).get('review'):
                stage('furniture-source-and-viewpoints')
                capture_review(page,home,cfg['browser']['review'],output,report,save,check)
            # Retain the positive same-unit branch even when all real sources
            # are labelled different/unknown units. This metadata is routed only.
            if home.get('roomVideo'):
                fixture=json.loads(json.dumps(home));first=fixture['roomVideo'][0]
                source=next(v for v in fixture['videos'] if v['id']==first['video']);source['sameUnit']=True
                fixture['videos'].append({**source,'id':'qa-other-unit','sameUnit':False})
                fixture['roomVideo'].append({**first,'video':'qa-other-unit'})
                pattern='**/homes/'+home['id']+'.json';page.route(pattern,lambda r:r.fulfill(json=fixture))
                page.goto(origin+'/?home='+home['id'],wait_until='domcontentloaded');ready(page,home['id'])
                page.locator('#overview').click();page.locator('[data-room="'+first['room']+'"]').click();page.locator('#room-video').click()
                check(not page.locator('#room-video-warning').is_visible(),'private fixture same-unit warning hidden')
                page.locator('#room-video-segments').select_option(str(len([s for s in fixture['roomVideo'] if s['room']==first['room']])-1))
                check(page.locator('#room-video-warning').is_visible(),'private fixture other-unit warning visible')
                page.locator('#close-room-video').click();page.unroute(pattern)
            stage('other-homes-open')
            expected=json.loads((ROOT/'viewer/public/comparison/data.json').read_text())
            for other in expected['homes']:
                if other['home_id']==home['id']:continue
                page.goto(origin+'/?home='+other['home_id'],wait_until='domcontentloaded');ready(page,other['home_id'])
                check(state(page)['canOccupy'] and not state(page)['errors'],'other home opens '+other['home_id'])
            stage('review-layouts')
            page.goto('about:blank')  # Stop the previous home's active renderer.
            ctx=browser.new_context(viewport={'width':1920,'height':1080},device_scale_factor=1)
            q=ctx.new_page();q.set_default_timeout(90000)
            q.on('pageerror',lambda e:report['errors'].append(str(e)))
            q.goto(origin+'/review.html?house='+cfg['review_entry']['id'],wait_until='domcontentloaded')
            q.wait_for_selector('#version-select option[value="'+home['id']+'"]',state='attached')
            preferred=parse_qs(urlparse(cfg['review_entry'].get('walkUrl','')).query).get('home',[None])[0]
            if preferred==home['id']:
                check(q.locator('#version-select').input_value()==home['id'],'review opens published walkUrl by default')
            cdp=ctx.new_cdp_session(q)
            for width,height,dpr in [(1920,1080,1),(2735,977,1.25)]:
                if width!=1920:
                    cdp.send('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':dpr,'mobile':False})
                    # The renderer reads DPR at construction. Reopen the child
                    # only; retain the source page and its 35-home metadata cache.
                    q.select_option('#version-select',home['id'])
                elif q.locator('#version-select').input_value()!=home['id']:
                    q.select_option('#version-select',home['id'])
                q.wait_for_function('a=>{const s=document.querySelector("#experience-frame").contentWindow.spatialLab?.snapshot();return s?.home===a.id&&s.frames>0&&s.rendering.basePixelRatio===a.dpr}',arg={'id':home['id'],'dpr':dpr},timeout=90000)
                check(q.evaluate('a=>innerWidth===a.width&&innerHeight===a.height&&devicePixelRatio===a.dpr',{'width':width,'height':height,'dpr':dpr}),'native viewport and DPR '+str(width))
                q.wait_for_function('()=>document.querySelector("#frame-loading").hidden',timeout=60000)
                q.wait_for_function('()=>document.querySelector("#plan-image").complete&&document.querySelector("#plan-image").naturalWidth>0')
                frame=q.frame_locator('#experience-frame');boxes=q.evaluate('()=>{const d=document.querySelector("#experience-frame").contentDocument;return {toggle:d.querySelector("#furnishings-control").getBoundingClientRect().toJSON(),video:d.querySelector("#room-video").getBoundingClientRect().toJSON(),viewport:d.querySelector("#viewport").getBoundingClientRect().toJSON(),overflow:document.documentElement.scrollWidth>innerWidth}}')
                check(not boxes['overflow'] and boxes['video']['bottom']<=boxes['viewport']['top']+1,'review layout '+str(width))
                check(q.locator('#open-viewer').get_attribute('href')=='./?home='+home['id'],'review walk link '+str(width))
                check(cfg['review_entry']['title']==q.locator('#source-title').inner_text(),'review source title '+str(width))
                check(q.locator('#youtube-link').get_attribute('href')==cfg['review_entry']['video'],'review source video '+str(width))
                if home.get('furnishings'):
                    check(boxes['toggle']['bottom']<=boxes['viewport']['top']+1 and frame.locator('#furnishings-toggle').is_checked(),'examples outside 3D '+str(width))
                    # Native-size curved rendering on two CPU cores can delay
                    # Playwright's consecutive animation-frame stability checks.
                    # Keep real clicks and the same state assertions; allow the
                    # same 90-second budget already used for renderer readiness.
                    report['native_toggle_action_timeout_ms']=90000
                    frame.locator('#furnishings-toggle').uncheck(timeout=90000)
                    check(frame.locator('#disclosure').inner_text().startswith('예시 가구 숨김'),'embedded toggle off '+str(width))
                    frame.locator('#furnishings-toggle').check(timeout=90000)
                metrics=cdp.send('Page.getLayoutMetrics')['cssContentSize']
                shot=cdp.send('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':{**metrics,'scale':1}})
                raw=base64.b64decode(shot['data']);(output/f'review-{width}.png').write_bytes(raw)
                pixels=struct.unpack('>II',raw[16:24]);report.setdefault('layout_captures',[]).append({'css':[width,height],'dpr':dpr,'pixels':pixels})
                check(pixels[0]==round(width*dpr),'capture preserves device pixels '+str(width))
            ctx.close()
            stage('comparison')
            page.set_viewport_size({'width':1440,'height':1000})
            check_comparison(page,origin,output,expected,lambda name,ok:check(ok,name),report['errors'])
            check(not report['errors'],'no application JavaScript errors')
            report['playback_verified']=bool(report['video_playback']) and all(((p.get('state') or {}).get('video') or {}).get('readyState',0)>=2 for p in report['video_playback'])
            report['status']='passed'
        except BaseException as error:
            report.update(status='failed',error=repr(error))
            if page:
                try:report['failure_snapshot']=state(page);page.screenshot(path=str(output/'failure.png'),timeout=10000)
                except Exception:pass
            raise
        finally:
            if report['stages'] and 'started' in report['stages'][-1]:report['stages'][-1]['seconds']=time.monotonic()-report['stages'][-1].pop('started')
            report['seconds']=time.monotonic()-started;save();browser.close()
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--navigation',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    r=run(a.config,a.navigation,a.output);print(json.dumps({'status':r['status'],'seconds':r['seconds'],'checks':len(r['checks'])}))
