"""Private source pairs and room/FOV captures in the publisher's existing browser."""
import base64
import hashlib
import html
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def capture_review(page, home, spec, output, report, save, check):
    def state(): return page.evaluate('spatialLab.snapshot()')
    def rendered(n): page.wait_for_function('n=>spatialLab.snapshot().frames>n', arg=n, timeout=60000)
    def shot(name):
        path=output/name
        page.locator('#viewport canvas').screenshot(path=str(path),timeout=60000)
        return {'path':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'snapshot':state()}
    def aim(yaw,pitch):
        for _ in range(18):
            s=state();dx=math.remainder(s['yaw']-yaw,2*math.pi)/.0025;dy=(s['pitch']-pitch)/.0025
            if abs(dx)<1 and abs(dy)<1:return
            b=page.locator('#viewport').bounding_box();x=b['x']+b['width']/2;y=b['y']+b['height']/4
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+max(-300,min(300,dx)),y+max(-120,min(120,dy)));page.mouse.up()
        raise AssertionError('source-pair viewpoint did not settle')
    def uri(path):
        p=Path(path);mime='image/png' if p.suffix=='.png' else 'image/jpeg'
        return 'data:'+mime+';base64,'+base64.b64encode(p.read_bytes()).decode()
    def pair(name,title,columns,note):
        q=page.context.new_page();q.set_viewport_size({'width':1800,'height':850})
        cols=''.join('<article><h3>'+html.escape(label)+'</h3><img src="'+uri(path)+'"></article>' for label,path in columns)
        q.set_content('<html lang="ko"><meta charset="utf-8"><style>body{font:17px sans-serif;background:#f7f8f4;color:#243831;margin:28px}section{display:grid;grid-template-columns:repeat('+str(len(columns))+',1fr);gap:20px}img{width:100%;height:620px;object-fit:contain;background:white}p{line-height:1.6}h3{font-size:17px}</style><h2>'+html.escape(title)+'</h2><p>'+html.escape(note)+'</p><section>'+cols+'</section></html>')
        q.screenshot(path=str(output/name),full_page=True);q.close()
    # Full-sized captures; only the walk portion of the suite uses small raster.
    page.set_viewport_size({'width':1600,'height':1000})
    style=page.add_style_tag(content='#viewport{width:1056px!important;height:594px!important;min-height:594px!important;max-height:594px!important}')
    page.locator('#walk').click();page.locator('#wide-view').uncheck()
    result={'rooms':[],'samples':[],'wide_comparisons':[],'selection':spec.get('sample_selection')}
    report['furnishing_review']=result;save()
    for id in spec['rooms']:
        n=state()['frames'];page.locator('[data-room="'+id+'"]').click();rendered(n)
        s=state();r=next(r for r in home['rooms'] if r['id']==id)
        check(s['canOccupy'] and abs(math.remainder(s['yaw']-r.get('yaw',0),2*math.pi))<1e-6,'configured room direction '+id)
        result['rooms'].append({'room':id,**shot('room-'+id+'.png')});save()
    for sample in spec['samples']:
        item=next(f for f in home['furnishings'] if f['id']==sample['id']);n=state()['frames']
        page.locator('[data-room="'+item['room']+'"]').click();s=state();p=s['position']
        dimensions=spec['dimensions'][item['kind']]
        yaw=math.atan2(p['x']-item['x'],p['z']-item['z'])
        pitch=math.atan2(dimensions.get('elevation',0)+dimensions['size'][1]/2+.04-home['eyeHeight'],math.hypot(p['x']-item['x'],p['z']-item['z']))
        aim(yaw,max(-1.3,min(1.3,pitch)));rendered(n)
        render=shot('sample-'+item['id']+'.png');ref=ROOT/sample['reference']
        pair('pair-'+item['id']+'.png',item['id']+' · '+item['source'],[('위치 근거 / 일반 배치는 방 구조만 참고',ref),('공용 예시 모형',output/render['path'])],item['evidence']['note'])
        result['samples'].append({'id':item['id'],'source':item['source'],'reference':sample['reference'],'reference_sha256':hashlib.sha256(ref.read_bytes()).hexdigest(),'render':render,'pair':'pair-'+item['id']+'.png'});save()
    for comparison in spec.get('wide',[]):
        id=comparison['room'];n=state()['frames'];page.locator('[data-room="'+id+'"]').click();rendered(n)
        default=shot('fov-'+id+'-default.png');n=state()['frames'];page.locator('#wide-view').check();rendered(n)
        wide=shot('fov-'+id+'-wide.png');a=default['snapshot'];b=wide['snapshot']
        check(a['position']==b['position'] and a['yaw']==b['yaw'] and a['pitch']==b['pitch'] and a['eyeY']==b['eyeY'] and b['cameraFov']==70,'wide view preserves pose '+id)
        pair('fov-'+id+'-comparison.png',id+' · 같은 시점의 시야 비교',[(f"기본 · 세로 {a['cameraFov']:.1f}°",output/default['path']),('넓게 보기 · 세로70°',output/wide['path']),('원본 영상',ROOT/comparison['reference'])],'모형의 두 화면은 위치·방향·눈높이가 같습니다. 원본 카메라 정합은 하지 않았습니다. 가구는 예시이며 어느 시야가 더 비슷한지는 사용자가 비교합니다.')
        result['wide_comparisons'].append({'room':id,'default':default,'wide':wide,'reference':comparison['reference'],'pair':'fov-'+id+'-comparison.png'});save()
        n=state()['frames'];page.locator('#wide-view').uncheck();rendered(n)
        check(state()['cameraFov']==a['cameraFov'],'default lens restored '+id)
    page.locator('#overview').click();rendered(state()['frames']);result['overview']=shot('overview-fit.png');save()
    style.evaluate('s=>s.remove()');page.set_viewport_size({'width':1280,'height':800})
