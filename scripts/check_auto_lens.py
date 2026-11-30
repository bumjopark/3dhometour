#!/usr/bin/env python3
"""Exercise real resize/UI paths for automatic lens selection and URL precedence."""
import argparse, hashlib, json
from pathlib import Path
from urllib.parse import urlencode, urlparse
from playwright.sync_api import sync_playwright
from check_visual_options import CHROME
ROOT=Path(__file__).resolve().parents[1]

def run(config,output):
    cfg=json.loads(config.read_text());origin=cfg['local_origin']
    assert urlparse(origin).hostname in ['localhost','127.0.0.1']
    output.mkdir(parents=True,exist_ok=False)
    report={'status':'running','config':str(config),'config_sha256':hashlib.sha256(config.read_bytes()).hexdigest(),'cases':[],'errors':[]}
    def save():(output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=CHROME,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        try:
            for w,h,dpr in cfg['sizes']:
                context=browser.new_context(viewport={'width':w,'height':h},device_scale_factor=dpr)
                page=context.new_page();page.set_default_timeout(90000)
                page.on('pageerror',lambda e:report['errors'].append(str(e)))
                def verify(label,explicit=None):
                    box=page.locator('#viewport').bounding_box();aspect=box['width']/box['height']
                    expected=explicit if explicit is not None else 'panini50' if aspect>cfg['threshold'] else 'wide70cap110'
                    page.wait_for_function('l=>window.spatialLab?.snapshot().visualOptions.lens===l',arg=expected)
                    n=page.evaluate('spatialLab.snapshot().frames')
                    page.wait_for_function('n=>spatialLab.snapshot().frames>n+1 && !spatialLab.snapshot().visualOptions.pending',arg=n)
                    s=page.evaluate('spatialLab.snapshot()')
                    assert s['canOccupy'] and not s['errors'] and not s['visualOptions']['lensUnavailable'],s
                    assert s['visualOptions']['look']==json.loads((ROOT/'configs/visual/defaults.json').read_text())['look']
                    report['cases'].append({'label':label,'size':[w,h,dpr],'viewport':box,'aspect':aspect,'expected':expected,'snapshot':s});save()
                for view in cfg['views']:
                    page.goto(origin+'/?'+urlencode({'home':view['home'],'view':'walk','room':view['room']}),wait_until='domcontentloaded')
                    page.wait_for_function('h=>window.spatialLab?.snapshot().lastRenderedHome===h',arg=view['home'])
                    verify(view['home'])
                # Resizing the existing page must recompute the lens, not just FOV.
                for width,height in [(1300,1000),(3000,900),(1300,1000)]:
                    page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(500);verify('resize-auto')
                for explicit in ['wide70cap110','panini50','default']:
                    page.goto(origin+'/?'+urlencode({'home':cfg['views'][0]['home'],'view':'walk','room':cfg['views'][0]['room'],'lens':explicit}),wait_until='domcontentloaded')
                    for width,height in [(1300,1000),(3000,900)]:
                        page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(500);verify('resize-explicit',explicit)
                context.close()
            assert not report['errors'];report['status']='passed'
        except BaseException as e:report.update(status='failed',error=str(e));raise
        finally:save();browser.close()
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();run(a.config,a.output)
