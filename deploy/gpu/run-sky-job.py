#!/usr/bin/env python3
"""Isolated sky mask worker; no system mutations, common GPU locks and job areas."""
import argparse,datetime,fcntl,hashlib,json,os,re,signal,sys,time,traceback
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('job');a=p.parse_args()
 if not re.fullmatch('[a-z0-9_-]{1,64}',a.job):raise ValueError('Invalid job')
 src=a.root/'jobs/inbox'/a.job;job=json.loads((src/'job.json').read_text());assert job['id']==a.job and job['gpu'] in (0,1) and job['kind']=='sky'
 assert not any(p.is_symlink() for p in src.rglob('*'))
 dst=a.root/'jobs/running'/a.job;end=a.root/'jobs/outbox'/a.job;assert not dst.exists() and not end.exists()
 with (a.root/'locks'/('job-'+a.job+'.lock')).open('a+') as jl, (a.root/'locks'/('gpu'+str(job['gpu'])+'.lock')).open('a+') as gl:
  fcntl.flock(jl,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(gl,fcntl.LOCK_EX);src.rename(dst);start=time.monotonic()
  result={'id':a.job,'gpu':job['gpu'],'settings':job['settings'],'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'failed'}
  def interrupted(*_):raise InterruptedError('Worker interrupted')
  signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted)
  try:
   os.environ.update(CUDA_VISIBLE_DEVICES=str(job['gpu']),OMP_NUM_THREADS='2',HF_HUB_DISABLE_TELEMETRY='1');sys.path.insert(0,str(dst/'tools'))
   from sky_masks import run
   r=run(dst,a.root,job);result.update({k:r[k] for k in ['status','gpu_name','vram_peak_allocated_bytes']})
  except Exception as e:result['error']=repr(e);(dst/'error.log').write_text(traceback.format_exc())
  finally:
   result.update(wall_seconds=time.monotonic()-start,ended_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),gpu_kernel_seconds=None,artifacts=[{'path':str(p.relative_to(dst)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in dst.rglob('*') if p.is_file()]);(dst/'result.json').write_text(json.dumps(result,indent=2)+'\n');dst.rename(end)
 print(json.dumps(result));return 0 if result['status']=='completed' else 1
if __name__=='__main__':raise SystemExit(main())
