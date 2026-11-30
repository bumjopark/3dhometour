#!/usr/bin/env python3
"""Join only observed, explicitly masked exterior pixels into transparent panoramas.

No generative filling. Every source, mask and fitted transform is recorded.
The viewer supplies the illustrative backdrop where observations are absent.
"""
import argparse,hashlib,json,time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def run(config,output):
    cfg=json.loads(config.read_text());output.mkdir(parents=True,exist_ok=False);cv2.setNumThreads(2);cv2.setRNGSeed(30)
    r={'status':'running','config':str(config),'config_sha256':sha(config),'script_sha256':sha(Path(__file__)),'opencv':cv2.__version__,'assets':[]}
    (output/'input-config.json').write_bytes(config.read_bytes())
    def save():(output/'report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    try:
        for asset in cfg['assets']:
            t=time.monotonic();row={'id':asset['id'],'sources':[],'transforms':[]};r['assets'].append(row);save()
            images=[];masks=[];features=[];sift=cv2.SIFT_create(nfeatures=4000)
            for source in asset['sources']:
                p=Path(source['path']);im=cv2.imread(str(p));h,w=im.shape[:2];mask=np.zeros((h,w),np.uint8)
                for x0,y0,x1,y1 in source.get('blur_regions',[]):
                    region=im[y0:y1,x0:x1]
                    im[y0:y1,x0:x1]=cv2.GaussianBlur(region,(0,0),12)
                for poly in source['include']:cv2.fillPoly(mask,[np.array(poly,np.int32)],255)
                for poly in source.get('exclude',[]):cv2.fillPoly(mask,[np.array(poly,np.int32)],0)
                if np.count_nonzero(mask)<1000:raise ValueError('Insufficient exterior pixels: '+str(p))
                kp,desc=sift.detectAndCompute(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),mask)
                images.append(im);masks.append(mask);features.append((kp,desc))
                row['sources'].append({**source,'sha256':sha(p),'pixels':[w,h],'retained_fraction':float(np.mean(mask>0)),'features':len(kp)})
            ref=asset.get('reference',0);H=[];kp0,d0=features[ref]
            for i,(kp,desc) in enumerate(features):
                if i==ref:H.append(np.eye(3));row['transforms'].append({'source':i,'matrix':H[-1].tolist(),'reference':True});continue
                pairs=cv2.BFMatcher().knnMatch(desc,d0,k=2);good=[m for m,n in pairs if m.distance<.7*n.distance]
                if len(good)<20:raise ValueError(f'{asset["id"]}: only {len(good)} matches for source {i}')
                a=np.float32([kp[m.queryIdx].pt for m in good]);b=np.float32([kp0[m.trainIdx].pt for m in good]);matrix,inliers=cv2.findHomography(a,b,cv2.RANSAC,3.0,maxIters=3000,confidence=.999)
                if matrix is None or int(inliers.sum())<20:raise ValueError('No supported homography')
                error=np.linalg.norm(cv2.perspectiveTransform(a[:,None],matrix)[:,0]-b,axis=1)[inliers[:,0]>0]
                row['transforms'].append({'source':i,'matrix':matrix.tolist(),'matches':len(good),'inliers':int(inliers.sum()),'median_inlier_px':float(np.median(error)),'metric_note':'Neighbouring-frame fit, not independent reconstruction accuracy'})
                H.append(matrix)
            corners=[]
            for mask,matrix in zip(masks,H):
                y,x=np.where(mask>0);p=np.float32([[x.min(),y.min()],[x.max(),y.min()],[x.max(),y.max()],[x.min(),y.max()]])
                corners.append(cv2.perspectiveTransform(p[None],matrix)[0])
            corners=np.concatenate(corners);lo=np.floor(corners.min(axis=0)).astype(int);hi=np.ceil(corners.max(axis=0)).astype(int);w,h=(hi-lo).tolist()
            if min(w,h)<20 or max(w,h)>6000:raise ValueError('Unstable panorama bounds')
            shift=np.array([[1,0,-lo[0]],[0,1,-lo[1]],[0,0,1]],float);acc=np.zeros((h,w,3),np.float32);weight=np.zeros((h,w),np.float32)
            for im,mask,matrix in zip(images,masks,H):
                feather=np.minimum(cv2.distanceTransform(mask,cv2.DIST_L2,3)/cfg.get('mask_feather_px',24),1).astype(np.float32)
                alpha=cv2.warpPerspective(feather,shift@matrix,(w,h));pixels=cv2.warpPerspective(im.astype(np.float32)*feather[:,:,None],shift@matrix,(w,h));acc+=pixels;weight+=alpha
            rgb=acc/np.maximum(weight[:,:,None],1e-6);rgb=rgb[:,:,::-1]*np.array(asset.get('rgb_gain',[1,1,1]))
            alpha=np.minimum(weight,1);rgba=np.dstack([np.clip(rgb,0,255),alpha*255]).astype(np.uint8)
            im=Image.fromarray(rgba);im.thumbnail((cfg.get('max_dimension',1600),cfg.get('max_dimension',1600)),Image.Resampling.LANCZOS)
            dest=output/(asset['id']+'.webp');im.save(dest,'WEBP',quality=cfg.get('quality',80),method=6)
            row.update(file=dest.name,sha256=sha(dest),bytes=dest.stat().st_size,pixels=list(im.size),reference_crop=[*lo.tolist(),*hi.tolist()],seconds=time.monotonic()-t)
            save();print(asset['id'],im.size,dest.stat().st_size,flush=True)
        r.update(status='completed',total_bytes=sum(a['bytes'] for a in r['assets']))
        if r['total_bytes']>cfg.get('max_bytes',1000000):raise ValueError('Per-house photo budget exceeded')
    except BaseException as e:r.update(status='failed',error=str(e));raise
    finally:save()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();run(a.config,a.output)
