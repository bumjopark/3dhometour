"""Measure actual rendered panorama/fallback discontinuities, retaining samples."""
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image

def linear_srgb(x):return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)

def unobserved():
    return {'boundary_samples':None,'rgb_difference_p95':None,
      'luminance_difference_p95':None,'gradient_difference_p95':None,
      'photo_core_pixels':None,'numeric_pass':False,'status':'unmeasured',
      'measurement_note':'No photographic facade assigned to this window. Diagnostic renders were omitted; no measured zero or pass is claimed.'}

def measure(full_path,alpha_path,fallback_path,policy,output):
    paths=[Path(p) for p in [full_path,alpha_path,fallback_path]]
    full,diagnostic,fallback=[np.asarray(Image.open(p).convert('RGB'),np.float32)/255 for p in paths]
    if full.shape!=diagnostic.shape or full.shape!=fallback.shape:raise ValueError('Capture sizes differ')
    # The shader emits magenta with its green channel encoding linear alpha.
    # Ordinary scene pixels are excluded; alpha0 and alpha1 are outside the band.
    marker=(diagnostic[:,:,0]>.995)&(diagnostic[:,:,2]>.995)
    alpha=linear_srgb(diagnostic[:,:,1]);low,high=policy['boundary_alpha_interval']
    boundary=marker&(alpha>=low)&(alpha<=high)
    lum=np.array([.2126,.7152,.0722]);full_y=full@lum;fallback_y=fallback@lum
    colour=np.max(np.abs(full-fallback),axis=2);brightness=np.abs(full_y-fallback_y)
    fy,fx=np.gradient(full_y);by,bx=np.gradient(fallback_y);grad=np.hypot(fx-bx,fy-by)
    yy,xx=np.where(boundary);count=len(xx)
    values={'boundary_samples':count,'rgb_difference_p95':float(np.quantile(colour[boundary],.95)) if count else None,
      'luminance_difference_p95':float(np.quantile(brightness[boundary],.95)) if count else None,
      'gradient_difference_p95':float(np.quantile(grad[boundary],.95)) if count else None,
      'photo_core_pixels':int(np.count_nonzero(marker&(alpha>.95))),
      'measurement_note':'Rendered source-versus-fallback difference inside the projected feather band; not a geometry-accuracy score.'}
    values['numeric_pass']=count>=policy['minimum_boundary_samples'] and all(values[key]<=policy[gate] for key,gate in [
      ('rgb_difference_p95','rgb_difference_p95_max'),('luminance_difference_p95','luminance_difference_p95_max'),('gradient_difference_p95','gradient_difference_p95_max')])
    np.savez_compressed(output,x=xx.astype(np.uint16),y=yy.astype(np.uint16),rgb_difference=colour[boundary],luminance_difference=brightness[boundary],gradient_difference=grad[boundary])
    values['samples']={'path':str(output),'sha256':hashlib.sha256(Path(output).read_bytes()).hexdigest()}
    values['input_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    return values
