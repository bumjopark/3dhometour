"""Warp semantic evidence from uncut source frames with the frozen camera fit."""
import cv2,numpy as np
from PIL import Image
from pathlib import Path

def projected_labels(folder,asset,size,infer,cache,names):
    w,h=size;fit=asset['registration'];phi=np.linspace(*fit['phi_bounds'],w,dtype='float32');vertical=np.linspace(*fit['vertical_bounds'],h,dtype='float32')
    rays=np.stack([np.broadcast_to(np.sin(phi),(h,w)),np.broadcast_to(vertical[:,None],(h,w)),np.broadcast_to(np.cos(phi),(h,w))])
    sky_ids=[k for k,v in names.items() if v=='sky'];sky_id=sky_ids[0];non_sky=next(k for k,v in names.items() if v=='building')
    count=np.zeros((h,w),np.uint8);votes=np.zeros_like(count)
    for src in asset['registered_sources']:
        key=src['frame_sha256']
        if key not in cache:
            rgb=np.array(Image.open(folder/src['frame']).convert('RGB'));cache[key]=(rgb.shape,infer(rgb))
        shape,labels=cache[key];ih,iw=shape[:2];q=np.einsum('ij,jhw->ihw',np.array(src['rotation']).T,rays)
        mx=(iw/2+fit['focal_pixels_assumed']*q[0]/q[2]).astype('float32');my=(ih/2+fit['focal_pixels_assumed']*q[1]/q[2]).astype('float32');mx[q[2]<=0]=-100;my[q[2]<=0]=-100
        allowed=np.array(Image.open(folder/src['mask']).convert('L'));valid=cv2.remap(allowed,mx,my,cv2.INTER_NEAREST)>8
        lab=cv2.remap(labels.astype('uint8'),mx,my,cv2.INTER_NEAREST)
        votes+=(np.isin(lab,sky_ids)&valid).astype('uint8');count+=valid.astype('uint8')
    # A strict majority of available source labels is required. No inferred RGB.
    return np.where((votes>count*.5)&(count>0),sky_id,non_sky).astype('uint8')
