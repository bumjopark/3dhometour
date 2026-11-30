#!/usr/bin/env python3
"""WO-36 user-space worker, sharing existing GPU locks and immutable job areas."""
import argparse,datetime,fcntl,hashlib,json,os,re,signal,sys,time
from pathlib import Path

def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def interrupted(signum,frame):raise InterruptedError('Signal '+str(signum))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('job');a=p.parse_args()
    if not re.fullmatch('[a-z0-9_-]{1,64}',a.job):raise ValueError('Invalid job ID')
    source=a.root/'jobs/inbox'/a.job;job=json.loads((source/'job.json').read_text())
    if job['id']!=a.job or job['kind']!='exterior' or type(job['gpu']) is not int or job['gpu'] not in (0,1):raise ValueError('Invalid job metadata')
    if any(p.is_symlink() for p in source.rglob('*')):raise ValueError('Symlinks forbidden')
    for area in ['running','outbox']:
        if (a.root/'jobs'/area/a.job).exists():raise ValueError('Do not replace prior results')
    start=time.monotonic();worker_sha=sha(Path(__file__))
    with (a.root/'locks'/('job-'+a.job+'.lock')).open('a+') as jl:
      fcntl.flock(jl,fcntl.LOCK_EX|fcntl.LOCK_NB)
      with (a.root/'locks'/f"gpu{job['gpu']}.lock").open('a+') as gl:
        fcntl.flock(gl,fcntl.LOCK_EX);target=a.root/'jobs/running'/a.job;source.rename(target)
        result={'id':a.job,'kind':'exterior','started_at':utc(),'gpu':job['gpu'],'status':'failed','policy_sha256':job['policy_sha256'],'worker_sha256':worker_sha}
        signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted)
        try:
            os.environ['CUDA_VISIBLE_DEVICES']=str(job['gpu']);os.environ['OMP_NUM_THREADS']='2';os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
            sys.path.insert(0,str(target/'tools'));import exterior_panorama
            summary=exterior_panorama.run_job(target,a.root,job)
            result.update(status=summary['status'],gpu_name=summary['gpu_name'],vram_peak_allocated_bytes=summary['vram_peak_allocated_bytes'],gpu_kernel_seconds=None)
        except Exception as e:
            import traceback
            (target/'error.log').write_text(traceback.format_exc());result.update(status='interrupted' if isinstance(e,InterruptedError) else 'failed',error=repr(e))
        finally:
            result.update(ended_at=utc(),wall_seconds=time.monotonic()-start,artifacts=[{'path':str(p.relative_to(target)),'sha256':sha(p)} for p in target.rglob('*') if p.is_file() and p.suffix in {'.json','.webp','.py'}]);dump(target/'result.json',result);target.rename(a.root/'jobs/outbox'/a.job)
    print(json.dumps(result));return 0 if result['status']=='completed' else 1

if __name__=='__main__':raise SystemExit(main())
