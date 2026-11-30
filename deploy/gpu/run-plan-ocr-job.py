#!/usr/bin/env python3
"""Immutable EasyOCR job using the project GPU lock and user model cache."""
import argparse, datetime, fcntl, hashlib, json, os, re, signal, time
from pathlib import Path

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(path, obj): path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
def interrupted(signum, frame): raise InterruptedError(str(signum))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('job');a=p.parse_args()
    if not re.fullmatch('[a-z0-9_-]{1,64}',a.job): raise ValueError('Invalid job ID')
    src=a.root/'jobs/inbox'/a.job; job=json.loads((src/'job.json').read_text())
    if job['id']!=a.job or job['kind']!='plan-ocr' or type(job['gpu']) is not int or job['gpu']<0: raise ValueError('Invalid job')
    if any(x.is_symlink() for x in src.rglob('*')): raise ValueError('Symlinks forbidden')
    if any((a.root/'jobs'/area/a.job).exists() for area in ('running','outbox')): raise ValueError('Existing result')
    worker_sha=sha(Path(__file__))
    with (a.root/'locks'/('job-'+a.job+'.lock')).open('a+') as jl:
      fcntl.flock(jl,fcntl.LOCK_EX|fcntl.LOCK_NB)
      with (a.root/'locks'/f"gpu{job['gpu']}.lock").open('a+') as gl:
        fcntl.flock(gl,fcntl.LOCK_EX); target=a.root/'jobs/running'/a.job; src.rename(target)
        start=time.monotonic();result={'status':'failed','id':a.job,'gpu':job['gpu'],'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'worker_sha256':worker_sha,'params':job['params'],'gpu_kernel_seconds':None}
        signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted)
        try:
            os.environ['CUDA_VISIBLE_DEVICES']=str(job['gpu']);os.environ['OMP_NUM_THREADS']='2'
            import easyocr, torch, numpy as np
            from PIL import Image
            torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
            image=target/'plan.jpg'
            if sha(image)!=job['plan_sha256']: raise ValueError('Plan hash mismatch')
            cache=a.root/'models/exterior/ocr'
            languages=job['params'].get('languages',['ko','en'])
            if languages not in (['ko','en'],['en']):raise ValueError('Unsupported OCR languages')
            reader=easyocr.Reader(languages,gpu=True,model_storage_directory=str(cache),verbose=False)
            scale=job['params']['image_scale'];original=Image.open(image).convert('RGB')
            tile=job['params'].get('tile_size');overlap=job['params'].get('tile_overlap',128)
            if tile is not None and (not 512<=tile<=2400 or not 0<=overlap<tile):raise ValueError('Invalid OCR tiling')
            boxes=[(0,0,original.width,original.height)] if tile is None else [(x,y,min(x+tile,original.width),min(y+tile,original.height)) for y in range(0,original.height,tile-overlap) for x in range(0,original.width,tile-overlap)]
            records=[]
            for x0,y0,x1,y1 in boxes:
                im=original.crop((x0,y0,x1,y1))
                if job['params'].get('normalize_contrast'):
                    from PIL import ImageOps
                    im=ImageOps.autocontrast(im.convert('L'))
                    if np.median(np.asarray(im))<128:im=ImageOps.invert(im)
                    im=im.convert('RGB')
                im=im.resize((round(im.width*scale),round(im.height*scale)))
                words=reader.readtext(np.array(im),paragraph=False,canvas_size=3200,mag_ratio=1,text_threshold=.5,low_text=.3)
                rotated=reader.readtext(np.array(im),rotation_info=[90,270],paragraph=False,canvas_size=3200,mag_ratio=1,text_threshold=.5,low_text=.3)
                # Keep upright labels and vertical numeric alternatives only.
                words += [(box,text,conf) for box,text,conf in rotated if re.fullmatch(r'\d{3,5}',text.replace(',','').replace(' ','')) and max(p[1] for p in box)-min(p[1] for p in box)>max(p[0] for p in box)-min(p[0] for p in box)]
                records += [{'polygon':[[float(x/scale+x0),float(y/scale+y0)] for x,y in box],'text':text,'confidence':float(conf)} for box,text,conf in words]
            dump(target/'ocr.json',{'plan_sha256':sha(image),'words':records,'languages':languages,'status':'needs_review','note':'OCR proposals; no geometry or unit identity confirmed.'})
            result.update(status='completed',gpu_name=torch.cuda.get_device_name(),vram_peak_allocated_bytes=torch.cuda.max_memory_allocated(),versions={'torch':torch.__version__,'easyocr':easyocr.__version__},weights=[{'name':x.name,'sha256':sha(x)} for x in cache.glob('*.pth')])
        except Exception as e:
            import traceback
            (target/'error.log').write_text(traceback.format_exc());result.update(error=repr(e),status='interrupted' if isinstance(e,InterruptedError) else 'failed')
        finally:
            result.update(wall_seconds=time.monotonic()-start,ended_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),artifacts=[{'path':str(x.relative_to(target)),'sha256':sha(x)} for x in target.rglob('*') if x.is_file()])
            dump(target/'result.json',result);target.rename(a.root/'jobs/outbox'/a.job)
    print(json.dumps(result));return 0 if result['status']=='completed' else 1

if __name__=='__main__':raise SystemExit(main())
