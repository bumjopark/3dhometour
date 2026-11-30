#!/usr/bin/env python3
"""Observed rapid transitions for temporal proposals; no learned/3D computation."""
import argparse,json,re,subprocess,time
from pathlib import Path
import imageio_ffmpeg
from auto_plan import dump,sha
ROOT=Path(__file__).resolve().parents[1]
def run(manifest,output,threshold=.35):
 output.mkdir(parents=True,exist_ok=False);meta=json.loads(manifest.read_text());rows=[]
 for video in meta['videos']:
  begin=time.monotonic();log=output/(video['id']+'.log');cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-threads','2','-i',str(ROOT/video['path']),'-an','-vf',f"fps=4,scale=160:-2,select='gt(scene,{threshold})',showinfo",'-filter_threads','2','-threads','2','-f','null','-']
  with log.open('w') as f:result=subprocess.run(cmd,stdout=f,stderr=f,timeout=1200)
  text=log.read_text();cuts=[float(x) for x in re.findall(r'pts_time:([0-9.]+)',text)]
  rows.append({'id':video['id'],'youtubeId':video['youtubeId'],'source_sha256':sha(ROOT/video['path']),'cut_seconds':cuts,'status':'completed' if result.returncode==0 else 'failed','wall_seconds':time.monotonic()-begin})
  dump(output/'progress.json',{'sources':rows});print(json.dumps({'video':video['id'],'cuts':len(cuts),'status':rows[-1]['status']}),flush=True)
 dump(output/'report.json',{'status':'completed','sources':rows,'threshold':threshold,'sample_fps':4,'scope':'Histogram/brightness scene score on quarter-second scaled frames; rapid camera movement can still be flagged. Not a verified editorial cut detector.'})
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--threshold',type=float,default=.35);a=p.parse_args();run(a.manifest,a.output,a.threshold)
