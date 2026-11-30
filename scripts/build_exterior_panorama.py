#!/usr/bin/env python3
"""One-home GPU exterior scan/stitch job with provenance and non-destructive staging.

The frozen visual gate is evaluated before promotion. A missing gate is reported
as needs_review; it never changes an existing public default.
"""
import argparse,datetime,hashlib,json,re,shlex,subprocess,time
from pathlib import Path

from roomtour_settings import ENV_FILE, read_settings

ROOT=Path(__file__).resolve().parents[1]
FIND_CACHED_VIDEO = '''import json,os,pathlib,sys
root=pathlib.Path(sys.argv[1]);digest=sys.argv[2];dest=pathlib.Path(sys.argv[3])
for area in ['outbox','running']:
 for p in (root/'jobs'/area).glob('wo36-*/job.json'):
  d=json.loads(p.read_text())
  for v in d.get('videos',[]):
   source=(p.parent/v.get('input','absent')).resolve()
   if v.get('sha256')==digest and source.is_relative_to(root/'jobs') and source.is_file():
    try:os.link(source,dest)
    except FileExistsError:pass
    print(p.parent.name);sys.exit(0)
sys.exit(1)
'''

def read(p):return json.loads(Path(p).read_text())
def dump(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def command(args,**kwargs):return subprocess.run(args,cwd=ROOT,check=True,text=True,**kwargs)
class ExteriorSSH:
    """Resolve the optional panorama worker connection when a transfer is needed."""

    def __init__(self):
        keys = ('ROOMTOUR_GPU_ROOT', 'ROOMTOUR_GPU_SSH_HOST', 'ROOMTOUR_GPU_SSH_CONFIG')
        settings = read_settings(keys=keys)
        for key in keys:
            if not settings.get(key):
                raise ValueError(f'Missing {key}')
        self.root = settings['ROOMTOUR_GPU_ROOT']
        self.host = settings['ROOMTOUR_GPU_SSH_HOST']
        if not Path(self.root).is_absolute():
            raise ValueError('ROOMTOUR_GPU_ROOT requires an absolute path')
        if self.host.startswith('-') or re.search(r'[\s/\x00]', self.host):
            raise ValueError('Invalid ROOMTOUR_GPU_SSH_HOST')
        config = ENV_FILE.parent / Path(settings['ROOMTOUR_GPU_SSH_CONFIG']).expanduser()
        if not config.is_file():
            raise ValueError('Invalid ROOMTOUR_GPU_SSH_CONFIG')
        self.ssh = ['ssh', '-F', str(config)]
        self.rsync = ['rsync', '-a', '--protect-args', '-e', shlex.join(self.ssh)]

    def run(self, args, *, check=True, **kwargs):
        return subprocess.run([*self.ssh, self.host, shlex.join(args)], cwd=ROOT,
                              text=True, check=check, **kwargs)


def stage(output,job):
    analysis=read(output/'result/analysis/report.json')
    if job.get('processing_mode')=='single-photo':
        from single_photo import stage as stage_photo
        return stage_photo(output,job,analysis)
    folder=output/'assets';folder.mkdir()
    data={'home':job['home_id'],'status':'needs_review','photos':{},'facades':{},'groundBelowFloor':job['groundBelowFloor'],
      **job['prior_window_configuration'],'windows':job['windows'],'automatic_scan':{'all_videos_scanned':analysis['all_videos_scanned'],'videos':len(analysis['videos'])},
      'manual_dependencies':job['prior_manual_dependencies'],'promotion':{'passed':False,'reason':'Frozen numeric/visual capture gates not yet evaluated'},'bytes':0}
    data['windowRooms']={w['id']:w['room'] for w in job['windows'] if w['room']}
    def colour(rgb,fallback):return '#'+''.join(f'{int(c):02x}' for c in rgb) if rgb else fallback
    # Completed registration is not evidence of unit identity. This also
    # protects manually configured jobs from selecting a secondary unit.
    candidates=[v for v in analysis['facades'] if v['status']=='completed' and v.get('sameUnit') is True]
    data['unit_exclusions']=[{'video':v['video'],'sameUnit':v.get('sameUnit'),'reason':'Same-unit identity not confirmed'} for v in analysis['facades'] if v['status']=='completed' and v.get('sameUnit') is not True]
    for face in sorted({w['facade'] for w in job['windows']}):
        pool=[v for v in candidates if v['facade']==face]
        if not pool:
            data['facades'][face]={'status':'unobserved','windows':[w['id'] for w in job['windows'] if w['facade']==face],'reason':'No independently verified same-unit source' if job.get('input_only') and not job['videos'] else 'No supported automatically masked multi-frame component'};continue
        primary=[v for v in pool if v['video']=='primary'];pool=primary or pool
        asset=max(pool,key=lambda v:len(v['registration']['selected_component'])*v['registration']['observed_fraction'])
        source=output/'result/analysis'/asset['file'];raw=source.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if digest!=asset['sha256']:raise ValueError('Result digest mismatch')
        dest=folder/(job['home_name']+'-'+face+'-'+digest[:12]+'.webp');dest.write_bytes(raw)
        wins=[w for w in job['windows'] if w['facade']==face];anchor=[sum(w['position'][i] for w in wins)/len(wins) for i in [0,2]]
        data['facades'][face]={'status':'candidate','url':'/visual/outside/'+dest.name,'sha256':digest,'bytes':len(raw),'anchor':anchor,'rotationY':wins[0].get('rotationY',0),'windows':[w['id'] for w in wins],
          'phiBounds':asset['registration']['phi_bounds'],'verticalBounds':asset['registration']['vertical_bounds'],'radius':55,'source':'https://www.youtube.com/watch?v='+asset['youtubeId'],
          'sameUnit':asset['sameUnit'],'sourceSeconds':[asset['sources'][i]['seconds'] for i in asset['registration']['selected_component']],
          'sourceFrames':[asset['sources'][i]['frame'] for i in asset['registration']['selected_component']],
          'skyColor':colour(asset.get('sky_rgb'),'#d8e0e0'),'groundColor':colour(asset.get('ground_rgb'),'#a4aa9c'),'buildingColor':colour(asset.get('building_rgb'),'#c3c7c4'),
          'angularSpanDegrees':asset['registration']['angular_span_degrees'],'horizonStatus':asset['horizon_status'],'measuredLayout':False,'supportedAngularSpan':asset['supported_angular_span']}
        data['bytes']+=len(raw)
        context=asset.get('illustrative_context')
        if context and context.get('buildings'):
            data['facades'][face]['illustrativeContext']=context
        if asset.get('colour_field') and not (context and context.get('buildings')):
            background=asset['colour_field'];src=output/'result/analysis'/background['file'];blob=src.read_bytes()
            if hashlib.sha256(blob).hexdigest()!=background['sha256']:raise ValueError('Colour field digest mismatch')
            dst=folder/(job['home_name']+'-'+face+'-colours-'+background['sha256'][:12]+'.webp');dst.write_bytes(blob)
            data['facades'][face].update(colourFieldUrl='/visual/outside/'+dst.name,colourFieldSha256=background['sha256'],colourFieldBytes=len(blob),colourFieldDescription=background['description'])
            data['bytes']+=len(blob)
    data['budget_pass']=data['bytes']<=job['policy']['budgets']['per_home_exterior_bytes_max']
    observed=[v for v in data['facades'].values() if v['status']=='candidate']
    if observed:data.update(skyTop=observed[0]['skyColor'],skyHorizon=observed[0]['skyColor'],groundColor=observed[0]['groundColor'])
    heights=[v['illustrativeContext']['groundBelowEye'] for v in observed if v.get('illustrativeContext',{}).get('groundBelowEye') is not None]
    if heights:
        data['groundBelowFloor']=max(heights)-job['eyeHeight']
        data['groundEstimateNote']='Illustrative ground level inferred from road pixels at an assumed exterior distance; independent metric floor height remains unmeasured.'
    for face in observed:
        for building in face.get('illustrativeContext',{}).get('buildings',[]):
            original=building['bottomAboveEye'];bottom=min(original,-data['groundBelowFloor']-job['eyeHeight'])
            building['observedBottomAboveEye']=original;building['bottomAboveEye']=bottom
            building['windowRows']=min(60,max(2,round(building['windowRows']*(building['topAboveEye']-bottom)/max(.1,building['topAboveEye']-original))))
    dump(output/'candidate.json',data)
    return data

def run(args):
    output=args.output.resolve()
    if not output.is_relative_to(ROOT/'data/experiments') or output.exists():raise ValueError('Use a new private experiment directory')
    if not re.fullmatch('[a-z0-9_-]+',args.home):raise ValueError('Invalid home ID')
    output.mkdir(parents=True);jobid=('wo36-'+args.home+'-'+datetime.datetime.now(datetime.timezone.utc).strftime('%m%d-%H%M%S'))
    report={'status':'running','home':args.home,'job_id':jobid,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'config':str(args.config),'config_sha256':sha(args.config),
      'local_script_sha256':sha(Path(__file__)), 'preparation_script_sha256':sha(ROOT/'scripts/prepare_exterior_job.mjs'),'stages':[]}
    started=time.monotonic()
    def save():dump(output/'report.json',report)
    def phase(name):report['stages'].append({'name':name,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat()});save();print(name,jobid,flush=True)
    try:
        phase('prepare');command([str(ROOT/'scripts/with-node.sh'),'node','scripts/prepare_exterior_job.mjs',str(args.config),args.home,str(output/'input'),jobid,str(args.gpu)]+([str(args.settings)] if args.settings else []))
        job=read(output/'input/job.json')
        report['settings_override']=job.get('settings_override');save()
        if job.get('input_only') and not job['videos']:
            # Still a generation stage and an immutable candidate verdict, but
            # no GPU job or video transfer is useful without eligible pixels.
            phase('unit-eligibility');analysis=output/'result/analysis';analysis.mkdir(parents=True)
            dump(analysis/'report.json',{'status':'input-unverified-unit','videos':[],'facades':[],
                 'all_videos_scanned':False,'excluded_video_sources':job.get('excluded_video_sources',[]),
                 'gpu_job_submitted':False,'gpu_kernel_seconds':None})
            candidate=stage(output,job)
            report.update(status='no-supported-panorama',candidate_facades=0,new_pixel_annotations=0,
                          public_default_changed=False,gpu_job_submitted=False,
                          reason='No independently verified same-unit source; no image synthesis or cross-unit fallback')
            return
        gpu = ExteriorSSH()
        remote_dir = gpu.root+'/jobs/inbox/'+jobid
        phase('transfer');gpu.run(['test','!','-e',remote_dir]);gpu.run(['mkdir','-p',remote_dir+'/videos',gpu.root+'/datasets/exterior-video-sha256'])
        command([*gpu.rsync,'--exclude=videos/',str(output/'input')+'/', gpu.host+':'+remote_dir+'/'])
        report['video_transfer']=[];save()
        for video in job['videos']:
            cache=gpu.root+'/datasets/exterior-video-sha256/'+video['sha256']+'.mp4';dest=remote_dir+'/'+video['input']
            cached=gpu.run(['test','-f',cache],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
            if not cached:
                cached=gpu.run(['python3','-c',FIND_CACHED_VIDEO,gpu.root,video['sha256'],cache],check=False,stdout=subprocess.DEVNULL).returncode==0
            if cached:gpu.run(['ln',cache,dest])
            else:
                command([*gpu.rsync,str(output/'input'/video['input']),gpu.host+':'+dest])
                # A content-addressed hard link saves repeated video transfers.
                # Every GPU worker verifies the content hash before decoding.
                gpu.run(['ln',dest,cache])
            report['video_transfer'].append({'video':video['id'],'sha256':video['sha256'],'cache_reused':cached});save()
        uid=gpu.run(['id','-u'],capture_output=True).stdout.strip()
        if not uid.isdigit():raise ValueError('Unexpected remote user ID')
        runtime=job.get('single_photo_policy',{}).get('runtime',{}).get('maximum_worker_seconds',14400)
        phase('gpu-processing');gpu.run(['env','XDG_RUNTIME_DIR=/run/user/'+uid,'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/'+uid+'/bus','systemd-run','--user','--unit=3d-'+jobid,'--property=CPUQuota=200%','--property=MemoryMax=12G','--property=MemorySwapMax=0','--property=TasksMax=128','--property=RuntimeMaxSec='+str(runtime),'--property=Nice=10',gpu.root+'/venv-exterior-v01/bin/python',remote_dir+'/tools/run-exterior-job.py','--root',gpu.root,jobid])
        deadline=time.monotonic()+runtime+100
        while time.monotonic()<deadline:
            check=gpu.run(['test','-f',gpu.root+'/jobs/outbox/'+jobid+'/result.json'],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if check.returncode==0:break
            time.sleep(20)
        else:raise TimeoutError('Worker result deadline reached; remote state retained')
        phase('retrieve');command([*gpu.rsync,'--exclude=videos/',gpu.host+':'+gpu.root+'/jobs/outbox/'+jobid+'/',str(output/'result')+'/'])
        result=read(output/'result/result.json');report['gpu_result']=result
        if result['status']!='completed':raise RuntimeError('GPU job '+result['status']+': '+result.get('error',''))
        phase('stage');candidate=stage(output,job);report.update(status='needs_review',candidate_facades=sum(v['status']=='candidate' for v in candidate['facades'].values()),new_pixel_annotations=0,public_default_changed=False,
          remaining=['Numeric seam and actual window-walk captures','Visual verification required by frozen policy; no default promotion without it'])
        if args.evaluate:
            import sys
            phase('evaluate');command([str(ROOT/'scripts/with-node.sh'),sys.executable,'scripts/evaluate_exterior_panorama.py','--experiment',str(output),'--output',str(output/'evaluation')])
            report['evaluation']=read(output/'evaluation/report.json');report['status']=report['evaluation']['status']
    except BaseException as e:report.update(status='failed',error=repr(e));raise
    finally:report['wall_seconds']=time.monotonic()-started;report['finished_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();save()
    print(json.dumps({'status':report['status'],'candidate_facades':report['candidate_facades'],'output':str(output)}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,default=ROOT/'configs/visual/exterior-panorama-inputs.json');p.add_argument('--home',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--gpu',type=int,choices=[0,1],required=True);p.add_argument('--settings',type=Path,help='Named processing settings override; frozen quality gates cannot be overridden');p.add_argument('--evaluate',action='store_true',help='Run private real-walk seam gates after GPU processing; never promote missing visual evidence');run(p.parse_args())
