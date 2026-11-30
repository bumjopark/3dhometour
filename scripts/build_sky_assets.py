#!/usr/bin/env python3
"""Shared sky stage for existing and automatically generated exteriors."""
import argparse,datetime,json,shutil
from pathlib import Path
from build_layered_exterior import execute_input
from sky_masks import sha,dump
ROOT=Path(__file__).resolve().parents[1]

def specs_from(value):
    if isinstance(value,dict):
        if value.get('url','').startswith('/visual/outside/') and 'colour' not in value['url']:yield value
        for v in value.values():yield from specs_from(v)
    elif isinstance(value,list):
        for v in value:yield from specs_from(v)

def build(configs,settings,output,gpu=0,asset_root=None,registrations=None):
    output.mkdir(parents=True,exist_ok=False);inp=output/'input';(inp/'tools').mkdir(parents=True);(inp/'sources').mkdir()
    cfg=json.loads(settings.read_text());jobid='sky-'+datetime.datetime.now(datetime.timezone.utc).strftime('%m%d-%H%M%S')
    job={'id':jobid,'kind':'sky','gpu':gpu,'settings':cfg,'settings_path':str(settings),'settings_sha256':sha(settings),'assets':[]}
    registered=json.loads(registrations.read_text())['assets'] if registrations else {}
    urls=sorted({s['url'] for p in configs for s in specs_from(json.loads(p.read_text()))})
    for url in urls:
        p=(asset_root/Path(url).name) if asset_root else ROOT/'viewer/public'/url.lstrip('/');dest=inp/'sources'/p.name;shutil.copyfile(p,dest)
        row={'url':url,'file':str(dest.relative_to(inp)),'sha256':sha(p)}
        # New generator candidates already carry the source camera registration.
        # Consume that evidence directly; never look up a known/manual home.
        analysis_path=asset_root.parent/'result/analysis/report.json' if asset_root else None
        if analysis_path and analysis_path.exists():
            analysis=json.loads(analysis_path.read_text())
            found=next((x for x in analysis.get('facades',[]) if x.get('sha256')==row['sha256']),None)
            if found and found.get('registration'):
                fit=found['registration'];row.update(registration={k:fit[k] for k in ['phi_bounds','vertical_bounds','focal_pixels_assumed']},registered_sources=[],registration_source_sha256=sha(analysis_path))
                for index,matrix in fit['transforms_to_reference'].items():
                    source=found['sources'][int(index)];src={'rotation':matrix,'seconds':source['seconds']}
                    for key,old in [('frame','frame'),('mask','clean_mask')]:
                        path=analysis_path.parent/source[old];digest=sha(path);target=inp/'sources'/(digest[:12]+'-'+path.name)
                        if not target.exists():shutil.copyfile(path,target)
                        src.update({key:str(target.relative_to(inp)),key+'_sha256':digest})
                    row['registered_sources'].append(src)
        if url in registered:
            entry=registered[url];source_job=ROOT/entry['input_job'];source=json.loads(source_job.read_text())
            assert source['source_asset_sha256']==entry['expected_source_asset_sha256']
            row.update(registration=source['registration'],registered_sources=[],registration_source_sha256=sha(source_job))
            for original in source['sources']:
                src=dict(original)
                for key in ['frame','mask']:
                    path=source_job.parent/src[key];assert sha(path)==src[key+'_sha256']
                    target=inp/'sources'/(src[key+'_sha256'][:12]+'-'+path.name)
                    if not target.exists():shutil.copyfile(path,target)
                    src[key]=str(target.relative_to(inp))
                row['registered_sources'].append(src)
        job['assets'].append(row)
    for p in ['scripts/sky_masks.py','scripts/project_sky_labels.py','deploy/gpu/run-sky-job.py']:shutil.copyfile(ROOT/p,inp/'tools'/Path(p).name)
    dump(inp/'job.json',job)
    if not urls:
        analysis=output/'result/analysis';analysis.mkdir(parents=True)
        dump(analysis/'report.json',{'status':'completed','assets':[],'settings':cfg,'reason':'No observed exterior photos; procedural sky follows shared enabled_by_default setting','gpu_seconds':0})
        dump(output/'report.json',{'status':'completed','settings_sha256':sha(settings),'observed_assets':0,'default_enabled':cfg['enabled_by_default'],'rollback_query':'sky=original'})
        return analysis/'report.json'
    r=execute_input(inp,output,jobid,worker='run-sky-job.py');dump(output/'report.json',{'status':r['status'],'settings_sha256':sha(settings),'result':r,'default_enabled':cfg['enabled_by_default'],'rollback_query':'sky=original'})
    if r['status']!='completed':raise RuntimeError(r.get('error'))
    return output/'result/analysis/report.json'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,action='append',required=True);p.add_argument('--settings',type=Path,default=ROOT/'configs/visual/clear-sky-settings.json');p.add_argument('--output',type=Path,required=True);p.add_argument('--asset-root',type=Path);p.add_argument('--registrations',type=Path);p.add_argument('--gpu',type=int,choices=[0,1],default=0);a=p.parse_args();build(a.config,a.settings,a.output,a.gpu,a.asset_root,a.registrations)
