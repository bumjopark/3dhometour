"""GPU-only relative-depth layers. Every RGB sample comes from masked video pixels.

Depth is used for ordinal grouping, not metric surveying. Transparent missing
background stays missing; no inpainting, mirrored edges or duplicated foreground.
"""
import json, math, time, warnings
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from exterior_panorama import Detector, dump, sha

def ordinal_groups(depth,labels,valid,names,cutoff):
    sky=np.isin(labels,[k for k,v in names.items() if v=='sky'])
    trees=np.isin(labels,[k for k,v in names.items() if v in {'tree','grass','plant','palm'}])
    buildings=np.isin(labels,[k for k,v in names.items() if v in {'building','house','skyscraper','wall'}])&valid
    groups=np.where(sky|(depth<cutoff),0,1)
    # A tower must not change layers halfway up its facade merely because
    # monocular inverse depth varies along its height. Use whole components.
    count,components,stats,_=cv2.connectedComponentsWithStats(buildings.astype('uint8'),8)
    records=[]
    for i in range(1,count):
        if stats[i,cv2.CC_STAT_AREA]<100:continue
        m=components==i;median=float(np.median(depth[m]));layer=0 if median<cutoff else 1;groups[m]=layer
        records.append({'area_pixels':int(m.sum()),'median_relative_inverse_depth':median,'layer':layer})
    groups[trees]=2
    return groups,records


def window_coverage(alphas, radii, poses, spec):
    """Observed-mask coverage on each window plane; not a screenshot metric.

    The reference is the same observed union at the approved single-surface
    radius. Both original outer-edge loss and internal layer gaps count.
    """
    result=[];angle=spec['rotationY'];normal=np.array([math.sin(angle),0,math.cos(angle)]);tangent=np.array([math.cos(angle),0,-math.sin(angle)])
    anchor=np.array(spec['anchor3']);h,w=alphas[0].shape
    flat=np.maximum.reduce(alphas)
    def sample(camera,rays,alpha,radius):
        offset=camera-anchor;dot=rays@offset;t=-dot+np.sqrt(np.maximum(0,dot*dot+radius*radius-offset@offset))
        p=offset+rays*t[:,:,None];a=np.arctan2(p@tangent,-p@normal);e=-p[:,:,1]/np.linalg.norm(p[:,:,[0,2]],axis=-1)
        mx=(a-spec['phiBounds'][0])/(spec['phiBounds'][1]-spec['phiBounds'][0])*(w-1)
        my=(e-spec['verticalBounds'][0])/(spec['verticalBounds'][1]-spec['verticalBounds'][0])*(h-1)
        return cv2.remap(alpha,mx.astype('float32'),my.astype('float32'),cv2.INTER_LINEAR)
    for pose in poses:
        win=pose['window'];camera=np.array(pose['cameraPosition'])
        x=np.linspace(-win['size'][0]/2,win['size'][0]/2,512);y=np.linspace(-win['size'][1]/2,win['size'][1]/2,320)
        target=np.array(win['position'])+x[None,:,None]*tangent+y[:,None,None]*np.array([0,1,0]);rays=target-camera;rays/=np.linalg.norm(rays,axis=-1,keepdims=True)
        previous=sample(camera,rays,flat,spec['baselineRadius']);combined=np.zeros_like(previous)
        for alpha,radius in zip(alphas,radii):
            a=sample(camera,rays,alpha,radius);combined=a+(1-a)*combined
        lost=(previous>.5)&(combined<.5)
        result.append({'id':pose['id'],'cameraPosition':pose['cameraPosition'],'newly_revealed_window_plane_fraction':float(lost.mean()),
          'newly_revealed_previous_observation_fraction':float(lost.sum()/max(1,(previous>.5).sum())),
          'previous_observed_window_plane_fraction':float((previous>.5).mean()),'layered_observed_window_plane_fraction':float((combined>.5).mean())})
    return result


def measure_job(folder,root,job):
    import torch
    cv2.setNumThreads(2);out=folder/'analysis';out.mkdir()
    alphas=[]
    for layer in job['layers']:
        p=folder/layer['input']
        if sha(p)!=layer['sha256']:raise ValueError('Layer hash mismatch')
        alphas.append(np.array(Image.open(p).convert('RGBA'))[:,:,3].astype('float32')/255)
    rows=window_coverage(alphas,[l['radius'] for l in job['layers']],job['poses'],job['projection'])
    result={'status':'completed','source_walk_status':job['walk_status'],'source_walk_sha256':job['walk_report_sha256'],'metric':'window plane area on 512x320 uniform grid; all original photo edges included; NOT screen area','poses':rows,
       'maximum_newly_revealed_window_plane_fraction':max(r['newly_revealed_window_plane_fraction'] for r in rows),
       'maximum_newly_revealed_previous_observation_fraction':max(r['newly_revealed_previous_observation_fraction'] for r in rows),
       'gpu_name':torch.cuda.get_device_name(),'vram_peak_allocated_bytes':0,'computation':'CPU geometry on GPU server; no learned inference or generated pixels'}
    dump(out/'report.json',result);return result


def shifted_union(alphas, radii, offsets, phi, vertical):
    """Exact ray/sphere intersection in the facade's local frame.

    Measures newly exposed pixels relative to the zero-baseline observed union.
    Camera is translated laterally, aimed at the same distant angular rays.
    This is a full panorama-domain bound, separate from browser-window metrics.
    """
    h,w=alphas[0].shape
    p=np.linspace(*phi,w,dtype=np.float32)[None,:]
    e=np.linspace(*vertical,h,dtype=np.float32)[:,None]
    dirs=np.stack(np.broadcast_arrays(np.sin(p),e,np.cos(p)),axis=-1)
    dirs/=np.linalg.norm(dirs,axis=-1,keepdims=True)
    baseline=np.maximum.reduce(alphas)>.5
    rows=[]
    for offset in offsets:
        combined=np.zeros((h,w),np.float32)
        for a,r in zip(alphas,radii):
            dot=dirs[:,:,0]*offset
            t=-dot+np.sqrt(dot*dot+r*r-offset*offset)
            point=dirs*t[:,:,None];point[:,:,0]+=offset
            angle=np.arctan2(point[:,:,0],point[:,:,2]);elev=point[:,:,1]/np.linalg.norm(point[:,:,[0,2]],axis=-1)
            mx=(angle-phi[0])/(phi[1]-phi[0])*(w-1)
            my=(elev-vertical[0])/(vertical[1]-vertical[0])*(h-1)
            sample=cv2.remap(a,mx.astype('float32'),my.astype('float32'),cv2.INTER_LINEAR)
            combined=sample+(1-sample)*combined
        # Ignore the original outer observation edge: its movement is measured
        # separately, not described as foreground disocclusion.
        interior=cv2.erode(baseline.astype('uint8'),np.ones((35,35),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0)>0
        holes=interior&(combined<.5)
        rows.append({'lateral_m':offset,'new_hole_pixels':int(holes.sum()),'observed_interior_pixels':int(interior.sum()),
                     'new_hole_fraction':float(holes.sum()/max(1,interior.sum())),
                     'including_outer_boundary_fraction':float((baseline&(combined<.5)).sum()/max(1,baseline.sum()))})
    return rows


def run_job(folder,root,job):
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    cv2.setNumThreads(2);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
    started=time.monotonic();out=folder/'analysis';out.mkdir();cfg=job['layer_settings'];fit=job['registration']
    detector=Detector(root,job['settings'])
    processor=AutoImageProcessor.from_pretrained(cfg['depth_model'],revision=cfg['depth_revision'],cache_dir=str(root/'models/depth-layers'))
    depth_model=AutoModelForDepthEstimation.from_pretrained(cfg['depth_model'],revision=cfg['depth_revision'],cache_dir=str(root/'models/depth-layers'),use_safetensors=True).cuda().eval()
    width,height=job['panorama_pixels'];scale=min(1,cfg['maximum_dimension']/max(width,height));width=round(width*scale);height=round(height*scale)
    phi=np.linspace(*fit['phi_bounds'],width,dtype=np.float32)
    elevation=np.linspace(*fit['vertical_bounds'],height,dtype=np.float32)
    rays=np.stack([np.broadcast_to(np.sin(phi),(height,width)),np.broadcast_to(elevation[:,None],(height,width)),np.broadcast_to(np.cos(phi),(height,width))])
    records=[];warped=[];valids=[];depths=[];classes=[]
    for src in job['sources']:
        im=cv2.imread(str(folder/src['frame']));mask=cv2.imread(str(folder/src['mask']),0)
        if sha(folder/src['frame'])!=src['frame_sha256'] or sha(folder/src['mask'])!=src['mask_sha256']:raise ValueError('Source hash mismatch')
        h,w=im.shape[:2];f=fit['focal_pixels_assumed'];q=np.einsum('ij,jhw->ihw',np.array(src['rotation']).T,rays)
        mx=(w/2+f*q[0]/q[2]).astype('float32');my=(h/2+f*q[1]/q[2]).astype('float32');mx[q[2]<=0]=-100;my[q[2]<=0]=-100
        rgb=cv2.cvtColor(im,cv2.COLOR_BGR2RGB)
        with torch.inference_mode():
            inputs=processor(images=Image.fromarray(rgb),return_tensors='pt').to('cuda')
            raw=depth_model(**inputs).predicted_depth
            depth=torch.nn.functional.interpolate(raw[:,None],size=(h,w),mode='bicubic',align_corners=False)[0,0].cpu().numpy()
        labels,_=detector.semantic(im)
        valid=cv2.remap(mask,mx,my,cv2.INTER_NEAREST)>220
        d=cv2.remap(depth,mx,my,cv2.INTER_LINEAR)
        # Robust per-frame normalization: inverse depth scale is otherwise arbitrary.
        lo,hi=np.quantile(depth[mask>220],[.05,.95]);d=np.clip((d-lo)/max(.001,hi-lo),0,1)
        c=cv2.remap(labels.astype('uint8'),mx,my,cv2.INTER_NEAREST)
        image=cv2.remap(rgb,mx,my,cv2.INTER_LINEAR)
        gain=np.array(src['rgb_gain']);image=np.clip(image*gain,0,255).astype('uint8')
        warped.append(image);valids.append(valid);depths.append(d);classes.append(c)
        records.append({k:src[k] for k in ['seconds','frame_sha256','mask_sha256']})
    stack=np.stack(warped).astype('float32');valid=np.stack(valids);depth=np.stack(depths);labels=np.stack(classes)
    # Sharper, well-exposed observed donors get more weight. This never predicts RGB.
    weights=[]
    for im,m in zip(warped,valids):
        gray=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY).astype('float32')
        detail=cv2.GaussianBlur(np.abs(cv2.Laplacian(gray,cv2.CV_32F)),(0,0),2)
        weights.append(m*(1+np.minimum(detail,40))*(.4+.6*np.minimum(gray/80,1)))
    weights=np.stack(weights).astype('float32')
    d=np.where(valid,depth,np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',RuntimeWarning);median_depth=np.nan_to_num(np.nanmedian(d,axis=0))
    union=valid.any(axis=0);count=valid.sum(axis=0)
    names=detector.labels
    sky_ids=[k for k,v in names.items() if v=='sky'];trees=[k for k,v in names.items() if v in {'tree','grass','plant','palm'}]
    sky=((np.isin(labels,sky_ids)&valid).sum(axis=0)>count/2)
    vegetation=((np.isin(labels,trees)&valid).sum(axis=0)>count/2)
    # Three ordinal layers: distant sky/buildings, foreground buildings, vegetation.
    building_cut=cfg['distant_inverse_depth_cutoff']
    grouped=[ordinal_groups(d,c,v,names,building_cut) for d,c,v in zip(depth,labels,valid)]
    source_group=np.stack([g for g,_ in grouped])
    votes=np.stack([((source_group==i)&valid).sum(axis=0) for i in range(3)])
    group=votes.argmax(axis=0)
    # Source-level alternatives may reveal background behind a foreground edge.
    # Only pixels whose own semantic/depth evidence agrees can fill that layer.
    # Feather the outer photograph boundary without turning thin privacy/mask
    # holes into a wide grey veil around every building silhouette.
    filled=np.zeros_like(union,dtype='uint8');contours,_=cv2.findContours(union.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);cv2.drawContours(filled,contours,-1,1,-1)
    distance=cv2.distanceTransform(cv2.copyMakeBorder(filled,1,1,1,1,cv2.BORDER_CONSTANT,value=0),cv2.DIST_L2,3)[1:-1,1:-1]
    outer=np.clip(distance/cfg['outer_feather_pixels'],0,1);outer=outer*outer*(3-2*outer)
    alphas=[];layer_images=[];layer_rows=[]
    for layer in range(3):
        donor=valid&(source_group==layer)
        weight=weights*donor;total=weight.sum(axis=0)
        rgb=np.divide((stack*weight[:,:,:,None]).sum(axis=0),np.maximum(total[:,:,None],1e-6))
        present=(total>0)&((group==layer)|((source_group==layer)&valid).any(axis=0))
        alpha=outer*present
        rgba=np.dstack([np.clip(rgb,0,255).astype('uint8'),(alpha*255).astype('uint8')]);layer_images.append(rgba);alphas.append(alpha.astype('float32'))
        layer_rows.append({'layer':layer,'observed_pixels':int(present.sum()),'additional_observed_pixels':int((present&(group!=layer)).sum())})
    trials=[];chosen=None
    for radii in cfg['radii_candidates']:
        rows=shifted_union(alphas,radii,cfg['lateral_metres'],fit['phi_bounds'],fit['vertical_bounds'])
        worst=max(r['new_hole_fraction'] for r in rows);trials.append({'radii':radii,'samples':rows,'maximum_new_hole_fraction':worst})
        if worst<=cfg['maximum_new_hole_fraction']:chosen=trials[-1];break
    if chosen is None:chosen=trials[-1]
    for i,(rgba,record) in enumerate(zip(layer_images,layer_rows)):
        path=out/f'layer-{i}.webp';Image.fromarray(rgba).save(path,'WEBP',quality=cfg['webp_quality'],method=6)
        record.update(file=path.name,sha256=sha(path),bytes=path.stat().st_size,radius=chosen['radii'][i])
    composite=np.zeros((height,width,4),np.float32)
    for rgba in layer_images:
        a=rgba[:,:,3:4]/255.;composite[:,:,:3]=rgba[:,:,:3]*a+composite[:,:,:3]*(1-a);composite[:,:,3:4]=a+(1-a)*composite[:,:,3:4]
    composite[:,:,3]*=255;Image.fromarray(composite.astype('uint8')).save(out/'composite.png')
    Image.fromarray((median_depth*255).astype('uint8')).save(out/'relative-depth.png')
    Image.fromarray(np.uint8(np.array([[105,160,230],[225,156,80],[73,154,95]])[group])).save(out/'layer-classes.png')
    report={'status':'completed','method':'masked observed-pixel sharpness-weighted fusion + three relative-depth layers','sources':records,'layers':layer_rows,
      'model':cfg['depth_model'],'model_revision_resolved':getattr(depth_model.config,'_commit_hash',None),'model_license':cfg['model_license'],
      'settings':cfg,'registration':fit,'parallax_trials':trials,'selected_parallax':chosen,
      'building_components':[records for _,records in grouped],
      'hole_limit_pass':chosen['maximum_new_hole_fraction']<=cfg['maximum_new_hole_fraction'],
      'observed_fraction':float(union.mean()),'repeated_observation_fraction':float((count[union]>=2).mean()),
      'metric_depth_verified':False,'rgb_generation':False,'promotion_allowed':False,
      'wall_seconds':time.monotonic()-started,'gpu_name':torch.cuda.get_device_name(),'vram_peak_allocated_bytes':torch.cuda.max_memory_allocated(),
      'limitations':['Relative depth and layer radii are illustrative, not surveyed building distances.','Hidden background with no observed donor remains transparent.','Hole measurement excludes original outer boundary, separately reported.']}
    dump(out/'report.json',report);return report
