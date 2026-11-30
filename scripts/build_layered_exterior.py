#!/usr/bin/env python3
"""Submit a preserved source registration to the existing GPU exterior worker."""
import argparse,datetime,json,shutil,time,subprocess
from pathlib import Path
from build_exterior_panorama import ROOT,ExteriorSSH,command,read,dump,sha

def run(a):
    out=a.output.resolve()
    if out.exists() or not out.is_relative_to(ROOT/'data/experiments'):raise ValueError('New private output required')
    out.mkdir(parents=True);inp=out/'input';(inp/'tools').mkdir(parents=True);(inp/'sources').mkdir()
    base=read(a.source/'input/job.json');analysis=read(a.source/'result/analysis/report.json')
    asset=next(x for x in analysis['facades'] if x['sha256']==a.digest);fit=asset['registration']
    if asset.get('sameUnit') is not True:raise ValueError('Exterior depth layers require confirmed same-unit video')
    jobid='wo42-layers-'+datetime.datetime.now(datetime.timezone.utc).strftime('%m%d-%H%M%S')
    settings=read(a.settings);job={k:base[k] for k in ['kind','policy_sha256','settings','home_id']}
    job.update(id=jobid,gpu=a.gpu,processing_mode='depth-layers',layer_settings=settings,settings_path=str(a.settings),settings_sha256=sha(a.settings),sources=[],
      registration={k:fit[k] for k in ['phi_bounds','vertical_bounds','focal_pixels_assumed']},panorama_pixels=asset['pixels'],source_asset_sha256=a.digest)
    gains={str(g['source_index']):g['rgb_gain'] for g in fit['gains']}
    for i,matrix in fit['transforms_to_reference'].items():
        src=asset['sources'][int(i)];row={'seconds':src['seconds'],'rotation':matrix,'rgb_gain':gains[i]}
        for key,old in [('frame','frame'),('mask','clean_mask')]:
            p=a.source/'result/analysis'/src[old];dest=inp/'sources'/p.name;shutil.copyfile(p,dest)
            row.update({key:str(dest.relative_to(inp)),key+'_sha256':sha(dest)})
        job['sources'].append(row)
    for p in ['scripts/exterior_panorama.py','scripts/layered_exterior.py','deploy/gpu/run-exterior-job.py']:
        shutil.copyfile(ROOT/p,inp/'tools'/Path(p).name)
    dump(inp/'job.json',job);report={'status':'running','job':jobid,'settings_sha256':sha(a.settings),'source':str(a.source),'public_default_changed':False}
    dump(out/'report.json',report)
    result=execute_input(inp,out,jobid)
    report.update(status=result['status'],gpu_result=result);dump(out/'report.json',report)
    if result['status']!='completed':raise RuntimeError(result.get('error'))
    print(json.dumps({'status':report['status'],'output':str(out)}))

def execute_input(inp,out,jobid,worker="run-exterior-job.py"):
    gpu = ExteriorSSH()
    target=gpu.root+'/jobs/inbox/'+jobid;gpu.run(['test','!','-e',target]);gpu.run(['mkdir',target])
    command([*gpu.rsync,str(inp)+'/', gpu.host+':'+target+'/'])
    uid=gpu.run(['id','-u'],capture_output=True).stdout.strip()
    gpu.run(['env','XDG_RUNTIME_DIR=/run/user/'+uid,'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/'+uid+'/bus','systemd-run','--user','--unit=3d-'+jobid,'--property=CPUQuota=200%','--property=MemoryMax=12G','--property=MemorySwapMax=0','--property=TasksMax=128','--property=RuntimeMaxSec=3600','--property=Nice=10',gpu.root+'/venv-exterior-v01/bin/python',target+'/tools/'+worker,'--root',gpu.root,jobid])
    deadline=time.monotonic()+3700
    while time.monotonic()<deadline:
        if gpu.run(['test','-f',gpu.root+'/jobs/outbox/'+jobid+'/result.json'],check=False,stdout=subprocess.DEVNULL).returncode==0:break
        time.sleep(15)
    else:raise TimeoutError('Preserved remote job exceeded wait deadline')
    command([*gpu.rsync,gpu.host+':'+gpu.root+'/jobs/outbox/'+jobid+'/',str(out/'result')+'/'])
    return read(out/'result/result.json')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--digest',required=True);p.add_argument('--settings',type=Path,default=ROOT/'configs/visual/exterior-layers-settings.json');p.add_argument('--output',type=Path,required=True);p.add_argument('--gpu',type=int,choices=[0,1],default=0);run(p.parse_args())
