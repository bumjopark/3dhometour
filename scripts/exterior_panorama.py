#!/usr/bin/env python3
"""GPU semantic screening and observed-pixel cylindrical panoramas.

No supplied pixel coordinates, generative filling, cross-unit matching, or
silent alignment of disconnected views. Run through the isolated GPU worker.
"""
import hashlib, json, math, time, warnings, subprocess, tempfile
from pathlib import Path
import cv2
import numpy as np
from PIL import Image


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


class VideoReader:
    """Keep OpenCV timing; use bundled libdav1d when OpenCV cannot read AV1."""
    def __init__(self,path,backend='auto'):
        if backend not in {'auto','ffmpeg'}:raise ValueError('Unsupported decoding backend')
        self.path=Path(path);self.cap=cv2.VideoCapture(str(path));self.fps=self.cap.get(cv2.CAP_PROP_FPS)
        count=self.cap.get(cv2.CAP_PROP_FRAME_COUNT);self.duration=count/self.fps if self.fps else 0
        fourcc=int(self.cap.get(cv2.CAP_PROP_FOURCC));codec=''.join(chr((fourcc>>(8*i))&255) for i in range(4)).lower().strip('\x00 ')
        if backend=='ffmpeg' or codec in {'av01','av1'}:ok=False
        else:ok,_=self.cap.read();self.cap.set(cv2.CAP_PROP_POS_FRAMES,0)
        self.backend='opencv' if ok else 'ffmpeg'
        self.metadata={}
        if not ok:
            import imageio_ffmpeg
            width=int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH));height=int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            if self.duration>0 and width>0 and height>0:
                self.metadata={'duration':self.duration,'fps':self.fps,'source_size':[width,height],'codec':codec,'ffmpeg_version':imageio_ffmpeg.get_ffmpeg_version()}
            else:
                reader=imageio_ffmpeg.read_frames(str(path),input_params=['-threads','2']);self.metadata=next(reader);reader.close()
            self.duration=self.metadata['duration'];self.fps=self.metadata['fps']
        if self.duration<=0:raise ValueError('Video duration unavailable')

    def scan(self,interval,maximum):
        if self.backend=='opencv':
            for number,sec in enumerate(np.arange(0,self.duration,interval)):
                self.cap.set(cv2.CAP_PROP_POS_MSEC,float(sec)*1000);ok,bgr=self.cap.read()
                if not ok:yield number,float(sec),None;continue
                scale=min(1,maximum/max(bgr.shape[:2]));yield number,float(sec),cv2.resize(bgr,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
        else:
            import imageio_ffmpeg
            sw,sh=self.metadata['source_size'];scale=min(1,maximum/max(sw,sh));w=max(2,int(sw*scale)//2*2);h=max(2,int(sh*scale)//2*2)
            command=[imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-v','error','-threads','2','-i',str(self.path),'-an','-vf',f'fps={1/interval}:start_time=0:round=down,scale={w}:{h}','-filter_threads','2','-threads','2','-pix_fmt','bgr24','-f','rawvideo','pipe:1']
            with tempfile.TemporaryFile() as errors,subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=errors) as process:
                try:
                    number=0
                    while True:
                        raw=process.stdout.read(h*w*3)
                        if not raw:break
                        if len(raw)!=h*w*3:raise ValueError('Truncated FFmpeg frame')
                        yield number,float(number*interval),np.frombuffer(raw,np.uint8).reshape(h,w,3).copy();number+=1
                    code=process.wait(timeout=30);errors.seek(0);message=errors.read().decode(errors='replace')
                    if code:raise ValueError('FFmpeg decode failed: '+message[-2000:])
                    if message:self.metadata['warnings']=message[-2000:]
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:process.wait(timeout=5)
                        except subprocess.TimeoutExpired:process.kill();process.wait()

    def frame(self,seconds):
        if self.backend=='opencv':
            self.cap.set(cv2.CAP_PROP_POS_MSEC,seconds*1000);ok,image=self.cap.read()
            return image if ok else None
        import imageio_ffmpeg
        command=[imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-v','error','-threads','2','-ss',str(seconds),'-i',str(self.path),'-frames:v','1','-threads','2','-f','image2pipe','-vcodec','png','pipe:1']
        raw=subprocess.run(command,capture_output=True,check=True,timeout=60).stdout
        return cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)

    def close(self):self.cap.release()


def facade_for_time(seconds, video, segments, windows):
    rooms=sorted({s['room'] for s in segments if s['video']==video and s['startSeconds']<=seconds<=s['endSeconds']})
    faces=sorted({w['facade'] for w in windows if w['room'] in rooms})
    # A shared timestamp at a room boundary is not independent direction evidence.
    return (faces[0] if len(faces)==1 else None), rooms


def choose_frames(rows, limit):
    """Sample all room/time bins before giving additional capacity to sharp frames."""
    if len(rows)<=limit:return sorted(rows,key=lambda x:x['seconds'])
    rooms=sorted({tuple(r['rooms']) for r in rows});chosen=[]
    for room in rooms:
        group=sorted([r for r in rows if tuple(r['rooms'])==room],key=lambda r:r['seconds'])
        for chunk in np.array_split(np.arange(len(group)),max(1,limit//len(rooms))):
            if len(chunk):chosen.append(max((group[int(i)] for i in chunk),key=lambda r:r['quality']))
    chosen=sorted(chosen,key=lambda r:r['quality'],reverse=True)[:limit]
    return sorted(chosen,key=lambda r:r['seconds'])


def propagate_directions(rows, folder, overlay, settings, gate):
    """Extend labelled directions only along matching neighbouring observations.

    Existing room clips cover selected intervals, not the complete recording.
    Never bridge a visual cut, competing facade labels, or different videos.
    """
    seeds=[r for r in rows if r.get('facade') and r.get('frame')]
    limit=settings.get('direction_seed_distance_seconds',20)
    eligible=[r for r in rows if r.get('frame') and
      (r.get('facade') or not r.get('rooms')) and
      any(abs(r['seconds']-s['seconds'])<=limit for s in seeds)]
    eligible.sort(key=lambda r:r['seconds'])
    sift=cv2.SIFT_create(nfeatures=1600);matcher=cv2.BFMatcher();features=[];edges=[]
    for row in eligible:
        image=cv2.imread(str(folder/row['frame']));mask=cv2.imread(str(folder/row['mask']),0)
        h,w=mask.shape;mask[:int(h*.15)]=0;mask[-int(h*.15):]=0
        if overlay is not None:mask[cv2.resize(overlay,(w,h),interpolation=cv2.INTER_NEAREST)>0]=0
        features.append((*sift.detectAndCompute(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),mask),h*w))
    groups=[]
    for i in range(len(eligible)):
        linked=False
        if i and eligible[i]['seconds']-eligible[i-1]['seconds']<=settings.get('direction_match_gap_seconds',2):
            ka,da,area=features[i-1];kb,db,_=features[i]
            if da is not None and db is not None and len(db)>=2:
                matches=[m[0] for m in matcher.knnMatch(da,db,k=2) if len(m)==2 and m[0].distance<.7*m[1].distance]
                if len(matches)>=gate['minimum_ransac_inliers']:
                    a=np.float32([ka[m.queryIdx].pt for m in matches]);b=np.float32([kb[m.trainIdx].pt for m in matches])
                    matrix,used=cv2.findHomography(a,b,cv2.RANSAC,3,maxIters=2500,confidence=.999)
                    if matrix is not None:
                        valid=used[:,0]>0;inliers=int(valid.sum());errors=np.linalg.norm(cv2.perspectiveTransform(a[:,None],matrix)[:,0]-b,axis=1)
                        coverage=float(cv2.contourArea(cv2.convexHull(a[valid]))/area) if inliers>=3 else 0
                        linked=inliers>=gate['minimum_ransac_inliers'] and valid.mean()>=.35 and coverage>=.02 and float(np.median(errors[valid]))<=gate['median_inlier_error_px_max']
                        if linked:edges.append({'seconds':[eligible[i-1]['seconds'],eligible[i]['seconds']],'inliers':inliers,'median_px':float(np.median(errors[valid])),'inlier_coverage':coverage})
        if linked:groups[-1].append(i)
        else:groups.append([i])
    assigned=[];conflicts=[]
    for group in groups:
        anchors=[eligible[i] for i in group if eligible[i].get('facade')];faces={a['facade'] for a in anchors}
        if len(faces)>1:conflicts.append([eligible[i]['seconds'] for i in group]);continue
        if len(faces)!=1:continue
        for i in group:
            row=eligible[i]
            near=[s for s in anchors if abs(s['seconds']-row['seconds'])<=limit]
            if row.get('facade') or not near:continue
            row.update(facade=next(iter(faces)),rooms=sorted({r for s in near for r in s['rooms']}),direction_inference={'method':'continuous masked-feature matches to existing room clips','seed_seconds':[s['seconds'] for s in near]})
            assigned.append(row['seconds'])
    return {'eligible_frames':len(eligible),'assigned_seconds':assigned,'matched_edges':edges,'conflicting_components':conflicts,'maximum_seed_distance_seconds':limit}


def rotation_graph(images, masks, gate):
    sift=cv2.SIFT_create(nfeatures=2200);features=[sift.detectAndCompute(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),m) for im,m in zip(images,masks)]
    edges=[];matcher=cv2.BFMatcher();minimum=gate['minimum_ransac_inliers']
    for i in range(len(images)):
        ki,di=features[i]
        if di is None:continue
        for j in range(i+1,len(images)):
            kj,dj=features[j]
            if dj is None:continue
            matches=[v[0] for v in matcher.knnMatch(di,dj,k=2) if len(v)==2 and v[0].distance<.70*v[1].distance]
            if len(matches)<minimum:continue
            a=np.float32([ki[m.queryIdx].pt for m in matches]);b=np.float32([kj[m.trainIdx].pt for m in matches])
            h,used=cv2.findHomography(a,b,cv2.RANSAC,3.0,maxIters=2500,confidence=.999)
            if h is None or int(used.sum())<minimum:continue
            errors=np.linalg.norm(cv2.perspectiveTransform(a[:,None],h)[:,0]-b,axis=1);median=float(np.median(errors[used[:,0]>0]))
            if median>gate['median_inlier_error_px_max'] or abs(np.linalg.det(h))<1e-8:continue
            # Four inliers on a thin line do not constrain a panorama transform.
            inlier=a[used[:,0]>0];spread=np.ptp(inlier,axis=0)
            if min(spread)<20:continue
            keep=np.flatnonzero(used[:,0]>0);keep=keep[::max(1,len(keep)//150)]
            edges.append({'i':i,'j':j,'matrix':h.tolist(),'inliers':int(used.sum()),'median_px':median,'source_points':a[keep].tolist(),'target_points':b[keep].tolist()})
    groups=[];unseen=set(range(len(images)))
    while unseen:
        group={unseen.pop()};changed=True
        while changed:
            changed=False
            for e in edges:
                if (e['i'] in group)!=(e['j'] in group):
                    other=e['j'] if e['i'] in group else e['i']
                    group.add(other);unseen.discard(other);changed=True
        groups.append(sorted(group))
    component=max(groups,key=lambda g:(len(g),sum(np.count_nonzero(masks[i]) for i in g)))
    reference=max(component,key=lambda i:np.count_nonzero(masks[i]));transforms={reference:np.eye(3)}
    while len(transforms)<len(component):
        possible=[e for e in edges if (e['i'] in transforms)!=(e['j'] in transforms) and e['i'] in component]
        e=max(possible,key=lambda e:e['inliers']);h=np.asarray(e['matrix'])
        if e['j'] in transforms:transforms[e['i']]=transforms[e['j']]@h
        else:transforms[e['j']]=transforms[e['i']]@np.linalg.inv(h)
    return reference,transforms,{'components':groups,'selected_component':component,'reference':reference,'edges':edges,
      'metric_note':'Neighbouring-frame homography fit; not independent geometry accuracy. Disconnected components are not aligned.'}


def nearest_rotation(matrix):
    u,_,vt=np.linalg.svd(matrix)
    if np.linalg.det(u@vt)<0:u[:,-1]*=-1
    return u@vt


def calibrate_focal(edges,width,height):
    """One bounded focal value from rotation constraints, without hand-picked points."""
    from scipy.optimize import minimize_scalar
    matrices=[np.asarray(e['matrix']) for e in edges if np.linalg.det(e['matrix'])>1e-8]
    if not matrices:raise ValueError('No orientation-preserving image relation')
    def loss(logf):
        f=math.exp(logf);k=np.array([[f,0,width/2],[0,f,height/2],[0,0,1.]])
        errors=[]
        for h in matrices:
            b=np.linalg.inv(k)@h@k;b/=np.cbrt(np.linalg.det(b));errors.append(float(np.linalg.norm(b.T@b-np.eye(3))))
        return float(np.mean(np.sqrt(np.square(errors)+.05**2)-.05))
    low=max(width,height)*.35;high=max(width,height)*3
    result=minimize_scalar(loss,bounds=(math.log(low),math.log(high)),method='bounded',options={'xatol':1e-7})
    f=math.exp(result.x);return f,{'method':'shared focal from polar rotation constraints of masked feature homographies','focal_pixels':f,'bounds':[low,high],'constraint_loss':float(result.fun),'at_bound':f<low*1.02 or f>high*.98,'independently_calibrated':False}


def rotation_transforms(images,masks,registration,gate):
    height,width=images[0].shape[:2];f,calibration=calibrate_focal(registration['edges'],width,height)
    k=np.array([[f,0,width/2],[0,f,height/2],[0,0,1.]]);inv=np.linalg.inv(k);edges=[]
    for edge in registration['edges']:
        h=np.asarray(edge['matrix']);b=inv@h@k
        if np.linalg.det(b)<=0:continue
        rotation=nearest_rotation(b/np.cbrt(np.linalg.det(b)))
        points=np.asarray(edge['source_points']);targets=np.asarray(edge['target_points']);rays=np.c_[points,np.ones(len(points))]@inv.T@rotation.T@k.T
        projected=rays[:,:2]/rays[:,2,None];errors=np.linalg.norm(projected-targets,axis=1);median=float(np.median(errors))
        if median<=gate['median_inlier_error_px_max']:edges.append({**edge,'rotation':rotation.tolist(),'rotation_median_px':median})
    unseen=set(range(len(images)));groups=[]
    while unseen:
        group={unseen.pop()};changed=True
        while changed:
            changed=False
            for e in edges:
                if (e['i'] in group)!=(e['j'] in group):
                    other=e['j'] if e['i'] in group else e['i'];group.add(other);unseen.discard(other);changed=True
        groups.append(sorted(group))
    component=max(groups,key=lambda g:(len(g),sum(np.count_nonzero(masks[i]) for i in g)))
    if len(component)<gate['minimum_source_frames']:raise ValueError('No rotation-consistent multi-frame component at frozen residual threshold')
    reference=max(component,key=lambda i:np.count_nonzero(masks[i]));transforms={reference:np.eye(3)}
    while len(transforms)<len(component):
        options=[e for e in edges if (e['i'] in transforms)!=(e['j'] in transforms) and e['i'] in component]
        e=max(options,key=lambda e:e['inliers']);rotation=np.asarray(e['rotation'])
        if e['j'] in transforms:transforms[e['i']]=transforms[e['j']]@rotation
        else:transforms[e['j']]=transforms[e['i']]@rotation.T
    registration.update(selected_component=component,reference=reference,rotation_components=groups,rotation_edges=edges,focal_estimation=calibration)
    return reference,transforms,f


def vertical_level(image,mask,focal):
    """Robust building vertical vanishing point; report uncertainty on failure."""
    h,w=mask.shape;edges=cv2.Canny(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),60,140);edges[mask==0]=0
    raw=cv2.HoughLinesP(edges,1,np.pi/360,35,minLineLength=min(h,w)*.12,maxLineGap=6)
    if raw is None:return np.eye(3),{'status':'unmeasured','reason':'no long exterior lines'}
    rows=[]
    for x0,y0,x1,y1 in raw[:,0]:
        if abs(y1-y0)<2*abs(x1-x0):continue
        line=np.cross([x0,y0,1.],[x1,y1,1.]);line/=np.linalg.norm(line[:2]);rows.append((line,math.hypot(x1-x0,y1-y0),[(x0+x1)/2,(y0+y1)/2]))
    if len(rows)<5:return np.eye(3),{'status':'unmeasured','reason':'too few vertical lines'}
    k=np.array([[focal,0,w/2],[0,focal,h/2],[0,0,1.]]);inv=np.linalg.inv(k);planes=np.array([k.T@r[0] for r in rows]);planes/=np.linalg.norm(planes,axis=1)[:,None]
    weights=np.array([r[1] for r in rows]);best=None;rng=np.random.default_rng(36)
    for _ in range(160):
        i,j=rng.choice(len(rows),2,replace=False);gravity=np.cross(planes[i],planes[j]);norm=np.linalg.norm(gravity)
        if norm<1e-6:continue
        gravity/=norm
        if gravity[1]<0:gravity=-gravity
        if gravity[1]<.75:continue
        valid=np.abs(planes@gravity)<math.sin(math.radians(1.5));score=float(weights[valid].sum())
        if valid.sum()>=5 and (best is None or score>best[0]):best=(score,gravity,valid)
    if best is None:return np.eye(3),{'status':'unmeasured','reason':'vertical lines disagree'}
    _,gravity,valid=best;_,_,vt=np.linalg.svd(planes[valid]*np.sqrt(weights[valid,None]));gravity=vt[-1]
    if gravity[1]<0:gravity=-gravity
    target=np.array([0.,1.,0.]);axis=np.cross(gravity,target);s=np.linalg.norm(axis);c=float(gravity@target)
    rotation=np.eye(3) if s<1e-8 else cv2.Rodrigues(axis/s*math.atan2(s,c))[0]
    return rotation,{'status':'estimated','method':'robust long exterior vertical lines','lines':len(rows),'inliers':int(valid.sum()),'gravity_camera':gravity.tolist(),'rotation':rotation.tolist(),'floor_height_measured':False}


def graphcut_blend(images, valid_masks, feather_pixels=12,max_sources=6,seam_max_side=512):
    """Choose overlap ownership, then blend only valid observed source pixels.

    A median across displaced nearby buildings produces doubled window grids.
    Graph-cut seams choose a single view locally; this is not depth recovery.
    Normalized weights never draw a redacted or unobserved source pixel.
    """
    # Dense neighbouring frames often cover almost exactly the same pixels.
    # Pairwise graph cuts scale quadratically, so greedily cover the observed
    # union with at most six source images before finding seams.
    union=np.logical_or.reduce(valid_masks);selected=[0];covered=valid_masks[0].copy()
    while len(selected)<max(1,min(12,int(max_sources))) and len(selected)<len(images):
        gains=[int((m&~covered).sum()) if i not in selected else -1 for i,m in enumerate(valid_masks)]
        best=int(np.argmax(gains))
        if gains[best]<=0:break
        selected.append(best);covered|=valid_masks[best]
    h,w=valid_masks[0].shape
    scale=min(1.,max(64,int(seam_max_side))/max(h,w))
    seam_size=(max(1,round(w*scale)),max(1,round(h*scale)))
    # Ownership can be chosen on a coarse graph. Final colours and the privacy
    # masks are always sampled at full resolution, including the fallback.
    masks=[cv2.UMat(cv2.resize(valid_masks[i].astype(np.uint8)*255,seam_size,interpolation=cv2.INTER_NEAREST)) for i in selected]
    inputs=[cv2.UMat(cv2.resize(np.where(valid_masks[i][:,:,None],images[i],0).astype(np.float32),seam_size,interpolation=cv2.INTER_AREA)) for i in selected]
    seams=cv2.detail_GraphCutSeamFinder('COST_COLOR_GRAD').find(inputs,[(0,0)]*len(selected),masks) if len(selected)>1 else masks
    if seams is None:seams=masks
    rgb=np.zeros((h,w,3),np.float32);weights=np.zeros((h,w),np.float32)
    for index,seam in zip(selected,seams):
        im,valid=images[index],valid_masks[index]
        ownership=seam.get() if hasattr(seam,'get') else seam
        ownership=cv2.resize(ownership,(w,h),interpolation=cv2.INTER_NEAREST)
        weight=cv2.GaussianBlur((ownership>0).astype(np.float32),(0,0),max(1,feather_pixels/3))*valid
        rgb+=im.astype(np.float32)*weight[:,:,None];weights+=weight
    supported=weights>1e-7;rgb[supported]/=weights[supported,None]
    fallback=~supported;fallback_count=int((fallback&union).sum())
    for im,valid in zip(images,valid_masks):
        take=fallback&valid;rgb[take]=im[take];fallback[take]=False
    return np.clip(rgb,0,255).astype(np.uint8),{'method':'graphcut ownership + normalized valid-pixel feather','seam_resolution':list(seam_size),'output_resolution':[w,h],'feather_pixels':feather_pixels,'max_sources':max_sources,'selected_sources':selected,'selected_observed_coverage':float((covered&union).sum()/max(1,union.sum())),'fallback_unassigned_pixels':fallback_count,'unobserved_pixels':int(fallback.sum()),'depth_recovered':False}


def cylindrical_median(images, masks, settings, gate):
    reference,transforms,registration=rotation_graph(images,masks,gate)
    if len(transforms)<gate['minimum_source_frames']:raise ValueError('No component with two independently sampled frames')
    h,w=images[reference].shape[:2];f=h/(2*math.tan(math.radians(settings['assumed_vertical_fov_degrees']/2)));cx=w/2;cy=h/2
    rotation_mode=settings.get('panorama_registration')=='rotation'
    if rotation_mode:
        reference,transforms,f=rotation_transforms(images,masks,registration,gate)
        level,level_report=vertical_level(images[reference],masks[reference],f)
        transforms={i:level@r for i,r in transforms.items()};registration['vertical_level']=level_report
    bounds=[]
    for i,matrix in transforms.items():
        yy,xx=np.where(masks[i]>0);stride=max(1,len(xx)//3000)
        if rotation_mode:
            rays=np.c_[(xx[::stride]-cx)/f,(yy[::stride]-cy)/f,np.ones(len(xx[::stride]))]@matrix.T
            selected=rays[:,2]>.08
            bounds.append(np.c_[np.arctan2(rays[selected,0],rays[selected,2]),rays[selected,1]/np.hypot(rays[selected,0],rays[selected,2])]);continue
        a=cv2.perspectiveTransform(np.float32(np.c_[xx[::stride],yy[::stride]])[:,None],matrix)[:,0]
        valid=np.isfinite(a).all(axis=1)&(np.abs(a[:,0]-cx)<f*10)&(np.abs(a[:,1]-cy)<f*8)
        a=a[valid]
        if not len(a):continue
        bounds.append(np.c_[np.arctan2(a[:,0]-cx,f),(a[:,1]-cy)/np.hypot(a[:,0]-cx,f)])
    if not bounds:raise ValueError('No stable cylindrical bounds')
    points=np.concatenate(bounds);lo=np.quantile(points,.002,axis=0);hi=np.quantile(points,.998,axis=0)
    lo[1]=max(-1.8,lo[1]);hi[1]=min(1.8,hi[1]);span=hi-lo
    if np.any(span<=.02) or math.degrees(span[0])>gate['maximum_angular_span_degrees']:raise ValueError('Unstable angular coverage')
    scale=min(settings['maximum_asset_dimension']/max(span),f*1.6);width=max(32,int(math.ceil(span[0]*scale)));height=max(32,int(math.ceil(span[1]*scale)))
    phi=np.linspace(lo[0],hi[0],width,dtype=np.float32);elevation=np.linspace(lo[1],hi[1],height,dtype=np.float32)
    rx=np.broadcast_to(cx+f*np.tan(phi),(height,width));ry=cy+elevation[:,None]*f/np.cos(phi)[None,:]
    coords=np.stack([rx,ry,np.ones_like(rx)]);warped=[];valids=[];gains=[]
    for i in [reference,*[k for k in transforms if k!=reference]]:
        if rotation_mode:
            rays=np.stack([np.broadcast_to(np.sin(phi),(height,width)),np.broadcast_to(elevation[:,None],(height,width)),np.broadcast_to(np.cos(phi),(height,width))])
            q=np.einsum('ij,jhw->ihw',transforms[i].T,rays);mx=(cx+f*q[0]/q[2]).astype(np.float32);my=(cy+f*q[1]/q[2]).astype(np.float32);mx[q[2]<=0]=-100;my[q[2]<=0]=-100
        else:q=np.einsum('ij,jhw->ihw',np.linalg.inv(transforms[i]),coords);mx=(q[0]/q[2]).astype(np.float32);my=(q[1]/q[2]).astype(np.float32)
        im=cv2.remap(images[i],mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
        mask=cv2.remap(masks[i],mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)>220
        gain=np.ones(3)
        if warped:
            overlap=mask&valids[0]
            if overlap.sum()>settings['minimum_overlap_pixels']:
                gain=np.median(warped[0][overlap],axis=0)/np.maximum(5,np.median(im[overlap],axis=0));gain=np.clip(gain,*settings['photometric_gain_bounds'])
                im=np.clip(im.astype(float)*gain,0,255).astype(np.uint8)
        warped.append(im);valids.append(mask);gains.append({'source_index':i,'rgb_gain':gain[::-1].tolist()})
    rgb=np.zeros((height,width,3),np.uint8);coverage=np.zeros((height,width),np.uint8)
    for y in range(0,height,48):
        stack=np.stack([im[y:y+48] for im in warped]).astype(np.float32);valid=np.stack([m[y:y+48] for m in valids]);stack[~valid]=np.nan
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',RuntimeWarning);rgb[y:y+48]=np.nan_to_num(np.nanmedian(stack,axis=0)).astype(np.uint8)
        coverage[y:y+48]=np.sum(valid,axis=0).clip(0,255).astype(np.uint8)
    blend_report=None
    if settings.get('panorama_blend')=='graphcut':
        rgb,blend_report=graphcut_blend(warped,valids,settings.get('seam_feather_pixels',12),settings.get('graphcut_max_sources',6),settings.get('graphcut_seam_max_side',512))
    observed=(coverage>0).astype(np.uint8)*255
    # Blend only observed pixels. The alpha boundary reaches zero before any
    # finite texture edge; missing values remain transparent, never mirrored.
    padded=cv2.copyMakeBorder(observed,1,1,1,1,cv2.BORDER_CONSTANT,value=0)
    distance=cv2.distanceTransform(padded,cv2.DIST_L2,3)[1:-1,1:-1]
    feather=max(8,min(width,height)*settings['mask_feather_fraction']);alpha=np.clip(distance/feather,0,1);alpha=alpha*alpha*(3-2*alpha)
    if settings.get('illustrative_colour_field') or settings.get('separate_mask_feathers'):
        # Tiny redacted signs should not make the entire building translucent.
        # The outer observation edge still gets the full wide feather.
        filled=np.zeros_like(observed);contours,_=cv2.findContours(observed,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);cv2.drawContours(filled,contours,-1,255,-1)
        outer=cv2.distanceTransform(cv2.copyMakeBorder(filled,1,1,1,1,cv2.BORDER_CONSTANT,value=0),cv2.DIST_L2,3)[1:-1,1:-1]
        outer=np.clip(outer/feather,0,1);outer=outer*outer*(3-2*outer)
        holes=(filled>0)&(observed==0)
        inner=cv2.distanceTransform((~holes).astype(np.uint8),cv2.DIST_L2,3) if holes.any() else np.ones_like(outer)*100
        inner=np.clip(inner/settings.get('internal_mask_feather_pixels',8),0,1);inner=inner*inner*(3-2*inner)
        alpha=outer*inner*(observed>0)
    rgba=np.dstack([rgb[:,:,::-1],(alpha*255).astype(np.uint8)])
    registration.update(transforms_to_reference={str(i):v.tolist() for i,v in transforms.items()},transform_kind='camera rotation' if rotation_mode else 'image homography',gains=gains,
      projection='cylindrical',phi_bounds=lo[:1].tolist()+hi[:1].tolist(),vertical_bounds=[float(lo[1]),float(hi[1])],
      focal_pixels_assumed=f,angular_span_degrees=math.degrees(span[0]),observed_fraction=float(np.mean(observed>0)),
      repeated_observation_fraction=float(np.mean(coverage[observed>0]>=2)),camera_calibration_verified=False,
      temporal_blend=blend_report or 'Per-channel masked median after overlap exposure compensation; cannot guarantee complete reflection removal')
    return rgba,coverage,registration


def load_cached_pretrained(loader,model,**kwargs):
    """Prefer the pinned cached revision before contacting model hosting again."""
    try:return loader.from_pretrained(model,local_files_only=True,**kwargs)
    except OSError:return loader.from_pretrained(model,local_files_only=False,**kwargs)


class Detector:
    def __init__(self,root,settings):
        import os,torch
        from transformers import AutoImageProcessor,AutoModelForSemanticSegmentation
        from torchvision.models.detection import ssdlite320_mobilenet_v3_large,SSDLite320_MobileNet_V3_Large_Weights
        os.environ['TORCH_HOME']=str(root/'models/torch');torch.set_num_threads(2)
        self.torch=torch;self.settings=settings;self.cache=root/'models/exterior';self.cache.mkdir(exist_ok=True)
        model=settings['segmentation_model'];rev=settings['segmentation_revision']
        self.processor=load_cached_pretrained(AutoImageProcessor,model,revision=rev,cache_dir=str(self.cache/'hf'),use_fast=False)
        self.model=load_cached_pretrained(AutoModelForSemanticSegmentation,model,revision=rev,cache_dir=str(self.cache/'hf'),use_safetensors=True).cuda().eval()
        self.labels={int(k):v for k,v in self.model.config.id2label.items()}
        names={'building','sky','tree','grass','road','earth','sidewalk','mountain','plant','water','house','sea','field','rock','fence','skyscraper','hill','bridge','land','lake','palm','river'}
        self.outdoor_ids=[i for i,n in self.labels.items() if n in names];self.window_ids=[i for i,n in self.labels.items() if n=='windowpane']
        self.people_weights=SSDLite320_MobileNet_V3_Large_Weights.COCO_V1
        self.people=ssdlite320_mobilenet_v3_large(weights=self.people_weights,progress=False).cuda().eval()
        self.ocr=None

    def semantic(self,bgr):
        torch=self.torch;image=Image.fromarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))
        with torch.inference_mode():
            inputs=self.processor(images=image,return_tensors='pt').to('cuda');logits=self.model(**inputs).logits
            logits=torch.nn.functional.interpolate(logits,size=bgr.shape[:2],mode='bilinear',align_corners=False)
            probs=logits.softmax(dim=1);conf,labels=probs.max(dim=1)
        return labels[0].cpu().numpy(),conf[0].cpu().numpy()

    def exterior_mask(self,bgr):
        labels,conf=self.semantic(bgr);mask=np.isin(labels,self.outdoor_ids)&(conf>=self.settings['outdoor_probability_min'])
        window=np.isin(labels,self.window_ids);h,w=mask.shape
        # Through-window scenery is often labelled windowpane at full-frame
        # scale. A door-sized component can itself contain a much smaller
        # window. Reclassify bounded nested crops; never assume the whole pane
        # is outdoors or invent pixels where the model remains uncertain.
        def refine(image,local_labels,levels):
            ih,iw=image.shape[:2];result=np.zeros((ih,iw),bool)
            _,_,stats,_=cv2.connectedComponentsWithStats(np.isin(local_labels,self.window_ids).astype(np.uint8),8)
            for x,y,cw,ch,area in stats[1:]:
                if area<self.settings.get('window_component_area_min',.025)*iw*ih or min(cw,ch)<self.settings.get('window_component_min_side',48):continue
                if levels>1 and cw*ch>=.95*iw*ih:continue
                crop=image[y:y+ch,x:x+cw];cl,cf=self.semantic(crop)
                outside=np.isin(cl,self.outdoor_ids)&(cf>=self.settings['outdoor_probability_min'])
                if levels>1:outside|=refine(crop,cl,levels-1)
                result[y:y+ch,x:x+cw]|=outside
            return result
        mask|=refine(bgr,labels,max(1,min(3,int(self.settings.get('window_crop_levels',1)))))
        # A narrow erosion keeps uncertain window frames/reflections out.
        binary=cv2.erode(mask.astype(np.uint8)*255,np.ones((3,3),np.uint8))
        lines=cv2.HoughLinesP(cv2.Canny(cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY),70,160),1,np.pi/180,50,minLineLength=min(h,w)*.15,maxLineGap=8)
        line_count=0 if lines is None else sum(abs(int(l[0][0])-int(l[0][2]))<5 or abs(int(l[0][1])-int(l[0][3]))<5 for l in lines)
        pixels=bgr[binary>0];luminance=pixels.mean(axis=1) if len(pixels) else np.array([])
        exposure=float(np.mean((luminance>15)&(luminance<245))) if len(luminance) else 0
        return binary,labels,{'window_fraction':float(window.mean()),'outdoor_fraction':float((binary>0).mean()),'straight_frame_line_count':int(line_count),'brightness_mean':float(bgr.mean()/255),'outdoor_exposure_quality':exposure}

    def private_mask(self,bgr):
        import easyocr
        torch=self.torch;h,w=bgr.shape[:2];excluded=np.zeros((h,w),np.uint8);record={'person_boxes':[],'text_boxes':[]}
        if self.ocr is None:self.ocr=easyocr.Reader(['ko','en'],gpu=True,model_storage_directory=str(self.cache/'ocr'),recognizer=False,verbose=False)
        if self.settings.get('detect_portrait_faces'):
            # Small presenter portraits can evade full-body COCO detection.
            # This packaged detector runs only within the GPU-server worker.
            cascade_path=Path(cv2.data.haarcascades)/'haarcascade_frontalface_default.xml'
            record['face_detector_sha256']=sha(cascade_path)
            face_detector=cv2.CascadeClassifier(str(cascade_path));scale=min(1,1280/max(w,h))
            gray=cv2.cvtColor(cv2.resize(bgr,None,fx=scale,fy=scale),cv2.COLOR_BGR2GRAY)
            faces,_,weights=face_detector.detectMultiScale3(gray,scaleFactor=1.1,minNeighbors=5,minSize=(18,18),outputRejectLevels=True)
            record['face_boxes']=[]
            for (x,y,fw,fh),confidence in zip(faces,weights):
                if float(confidence)<5.5:continue
                rect=[max(0,int((x-fw*.4)/scale)),max(0,int((y-fh*.55)/scale)),min(w,int((x+fw*1.4)/scale)),min(h,int((y+fh*1.55)/scale))]
                cv2.rectangle(excluded,tuple(rect[:2]),tuple(rect[2:]),255,-1);record['face_boxes'].append({'box':rect,'score':float(confidence)})
        regions=[(0,0,w,h)]
        if self.settings.get('tiled_privacy_detection'):
            tile=640;stride=480
            xs=sorted(set([0,max(0,w-tile),*range(0,max(1,w-tile),stride)]));ys=sorted(set([0,max(0,h-tile),*range(0,max(1,h-tile),stride)]))
            regions.extend((x,y,min(tile,w-x),min(tile,h-y)) for y in ys for x in xs if w>tile or h>tile)
        record['detection_regions']=regions
        for ox,oy,cw,ch in regions:
            crop=bgr[oy:oy+ch,ox:ox+cw];image=Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB))
            with torch.inference_mode():pred=self.people([self.people_weights.transforms()(image).cuda()])[0]
            boxes=pred['boxes'][(pred['labels']==1)&(pred['scores']>=self.settings['person_score_threshold'])].cpu().tolist()
            for x0,y0,x1,y1 in boxes:
                m=max(4,.08*max(x1-x0,y1-y0));rect=[max(0,int(x0+ox-m)),max(0,int(y0+oy-m)),min(w,int(x1+ox+m)),min(h,int(y1+oy+m))];cv2.rectangle(excluded,tuple(rect[:2]),tuple(rect[2:]),255,-1);record['person_boxes'].append(rect)
            horizontal,free=self.ocr.detect(crop,canvas_size=1280,mag_ratio=1.5 if len(regions)>1 else 1.0,text_threshold=self.settings.get('privacy_text_threshold',.4),low_text=.2,link_threshold=.3,min_size=4)
            for x0,x1,y0,y1 in horizontal[0]:
                upper=self.settings.get('text_logo_upper_margin_heights',0)
                # Footer captions do not justify deleting buildings far above
                # them. Keep the complete detected text plus its shadow margin.
                if y1+oy>h*.85:upper=min(upper,self.settings.get('footer_text_upper_margin_heights',upper))
                m=max(5,int((y1-y0)*.6));top=max(m,int((y1-y0)*upper))
                rect=[max(0,int(x0+ox)-m),max(0,int(y0+oy)-top),min(w,int(x1+ox)+m),min(h,int(y1+oy)+m)];cv2.rectangle(excluded,tuple(rect[:2]),tuple(rect[2:]),255,-1);record['text_boxes'].append(rect)
            for polygon in free[0]:
                pp=np.array(polygon,np.int32)+[ox,oy];cv2.fillPoly(excluded,[pp],255);record['text_boxes'].append(pp.tolist())
        excluded=cv2.dilate(excluded,np.ones((5,5),np.uint8));margin=self.settings['privacy_margin_fraction'];dy=int(h*margin);dx=int(w*margin)
        excluded[:dy]=255;excluded[-dy:]=255;excluded[:,:dx]=255;excluded[:,-dx:]=255
        record['border_crop_fraction']=margin;record['removed_fraction']=float((excluded>0).mean())
        return excluded,record


def static_overlay(samples):
    """Stationary high-contrast marks across varied scenes, at image margins."""
    if len(samples)<6:return np.zeros(samples[0].shape[:2],np.uint8) if samples else None
    shapes={x.shape for x in samples}
    if len(shapes)!=1:return np.zeros(samples[0].shape[:2],np.uint8)
    h,w=samples[0].shape[:2];frequency=np.mean([cv2.Canny(im,20,60)>0 for im in samples],axis=0)
    border=np.ones((h,w),bool);border[int(h*.28):int(h*.72),int(w*.28):int(w*.72)]=False
    persistent=((frequency>=.60)&border).astype(np.uint8)*255
    grouped=cv2.morphologyEx(persistent,cv2.MORPH_CLOSE,np.ones((17,17),np.uint8));grouped=cv2.dilate(grouped,np.ones((9,9),np.uint8))
    _,_,stats,_=cv2.connectedComponentsWithStats(grouped,8);mask=np.zeros((h,w),np.uint8)
    for x,y,cw,ch,area in stats[1:]:
        if area<12 or cw*ch>.42*w*h:continue
        margin=max(3,int(min(w,h)*.02));mask[max(0,y-margin):min(h,y+ch+margin),max(0,x-margin):min(w,x+cw+margin)]=255
    return mask


def illustrative_colour_field(rgba):
    """A 6x4 observed-colour palette, with no reproduced photographic detail."""
    rgb=rgba[:,:,:3];valid=rgba[:,:,3]>16;h,w=valid.shape
    fallback=np.median(rgb[valid],axis=0) if valid.any() else np.array([190,196,193])
    palette=np.empty((4,6,3),np.uint8)
    for y,ys in enumerate(np.array_split(np.arange(h),4)):
        for x,xs in enumerate(np.array_split(np.arange(w),6)):
            pixels=rgb[np.ix_(ys,xs)];mask=valid[np.ix_(ys,xs)]
            palette[y,x]=np.median(pixels[mask],axis=0) if mask.any() else fallback
    field=cv2.resize(palette,(96,64),interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(field,(0,0),8)


def run_job(folder,root,job):
    if job.get('processing_mode')=='layer-coverage':
        from layered_exterior import measure_job
        return measure_job(folder,root,job)
    if job.get('processing_mode')=='depth-layers':
        from layered_exterior import run_job as run_layers
        return run_layers(folder,root,job)
    single_photo=job.get('processing_mode')=='single-photo'
    settings=job['settings'];gate=job['policy']['registration'];out=folder/'analysis';out.mkdir();cv2.setNumThreads(2);cv2.setRNGSeed(36)
    detector=Detector(root,settings);report={'status':'running','videos':[],'facades':[],'warnings':[],'manual_pixel_coordinates':0,
      'prior_manual_dependencies':job['prior_manual_dependencies'],'segmentation_labels':detector.labels,'settings':settings,'gpu_kernel_seconds':None}
    def save():dump(out/'report.json',report)
    save();started=time.monotonic();detector.torch.cuda.reset_peak_memory_stats()
    for source in job['videos']:
        video=folder/source['input'];reader=VideoReader(video,settings.get('decode_backend','auto'));duration=reader.duration
        digest=sha(video)
        if digest!=source['sha256']:raise ValueError('Transferred video digest mismatch')
        vid_dir=out/source['id'];vid_dir.mkdir();row={'id':source['id'],'youtubeId':source['youtubeId'],'sameUnit':source['sameUnit'],'sha256':digest,'duration_seconds':duration,'sample_seconds':settings['sample_seconds'],'decoder':reader.backend,'decoder_metadata':reader.metadata,'scan_timestamp_tolerance_seconds':settings['sample_seconds'] if reader.backend=='ffmpeg' else 1/reader.fps,'frames':[],'selected':[],'decode_failures':[]};report['videos'].append(row);save();overlay_samples=[]
        for number,sec,im in reader.scan(settings['sample_seconds'],settings['scan_max_dimension']):
            if im is None:row['decode_failures'].append(float(sec));continue
            mask,labels,summary=detector.exterior_mask(im);facade,rooms=facade_for_time(float(sec),source['id'],job['segments'],job['windows'])
            entry={'seconds':float(sec),'facade':facade,'rooms':rooms,**summary};row['frames'].append(entry)
            if len(overlay_samples)<24 and number%max(1,int(duration/settings['sample_seconds']/24))==0:overlay_samples.append(cv2.resize(im,(320,180)))
            if single_photo and number%max(1,int(duration/settings['sample_seconds']/12))==0:
                sample=vid_dir/f'diagnostic-{number:06d}.jpg';cv2.imwrite(str(sample),im,[cv2.IMWRITE_JPEG_QUALITY,90]);row.setdefault('diagnostic_samples',[]).append({'seconds':float(sec),'frame':str(sample.relative_to(out))})
            if summary['outdoor_fraction']>=settings['candidate_area_fraction_min']:
                sharpness=math.sqrt(max(1,cv2.Laplacian(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),cv2.CV_32F).var()))
                entry['quality']=float(summary['outdoor_fraction']*sharpness*(.2+.8*summary['outdoor_exposure_quality'])*(1+.025*min(20,summary['straight_frame_line_count'])))
                name=f'frame-{number:06d}';cv2.imwrite(str(vid_dir/(name+'.jpg')),im,[cv2.IMWRITE_JPEG_QUALITY,95]);cv2.imwrite(str(vid_dir/(name+'-mask.png')),mask);cv2.imwrite(str(vid_dir/(name+'-labels.png')),labels.astype(np.uint8));entry['frame']=source['id']+'/'+name+'.jpg';entry['mask']=source['id']+'/'+name+'-mask.png';entry['labels']=source['id']+'/'+name+'-labels.png'
            if number%25==0:save();print('scan',job['home_id'],source['id'],int(sec),int(duration),flush=True)
        small_overlay=static_overlay(overlay_samples);row['full_video_scanned']=not row['decode_failures'] and len(row['frames'])>=max(1,math.floor(duration/settings['sample_seconds']))
        if settings.get('propagate_unlabelled_directions'):
            row['direction_propagation']=propagate_directions(row['frames'],out,small_overlay,settings,gate)
        save()
        for face in sorted({e['facade'] for e in row['frames'] if e['facade'] and e.get('frame')}):
            candidates=[e for e in row['frames'] if e['facade']==face and e.get('frame')]
            chosen=choose_frames(candidates,settings['maximum_selected_frames_per_facade_video']);images=[];masks=[];kept=[]
            local_samples=[cv2.resize(cv2.imread(str(out/e['frame'])),(320,180)) for e in chosen]
            # A single facade is mostly stationary real scenery. It is not a
            # valid sample set for identifying screen-space logos/graphics.
            local_overlay=static_overlay(local_samples) if settings.get('local_persistent_overlay',True) else None
            for entry in chosen:
                entry=dict(entry)
                if settings.get('preserve_selected_native_resolution',False):
                    image=reader.frame(entry['seconds'])
                    if image is None:raise ValueError('Cannot re-read selected original frame')
                    native_pixels=[image.shape[1],image.shape[0]];scale=min(1,settings.get('selected_max_dimension',2048)/max(image.shape[:2]));image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
                    mask,labels,_=detector.exterior_mask(image);stem=Path(entry['frame']).stem+'-native'
                    entry.update(scan_frame=entry['frame'],frame=source['id']+'/'+stem+'.jpg',mask=source['id']+'/'+stem+'-mask.png',labels=source['id']+'/'+stem+'-labels.png',native_pixels=native_pixels)
                    cv2.imwrite(str(out/entry['frame']),image,[cv2.IMWRITE_JPEG_QUALITY,96]);cv2.imwrite(str(out/entry['mask']),mask);cv2.imwrite(str(out/entry['labels']),labels.astype(np.uint8))
                else:image=cv2.imread(str(out/entry['frame']));mask=cv2.imread(str(out/entry['mask']),0)
                excluded,privacy=detector.private_mask(image)
                if small_overlay is not None:
                    overlay=cv2.resize(small_overlay,(image.shape[1],image.shape[0]),interpolation=cv2.INTER_NEAREST);excluded|=overlay;privacy['static_margin_overlay_pixels']=int((overlay>0).sum())
                if local_overlay is not None:
                    overlay=cv2.resize(local_overlay,(image.shape[1],image.shape[0]),interpolation=cv2.INTER_NEAREST);excluded|=overlay;privacy['local_persistent_overlay_pixels']=int((overlay>0).sum())
                raw_mask_pixels=int(np.count_nonzero(mask));mask[excluded>0]=0;clean=Path(entry['mask']).with_name(Path(entry['mask']).stem+'-clean.png');cv2.imwrite(str(out/clean),mask)
                record={**entry,'clean_mask':str(clean),'privacy':privacy,'raw_mask_pixels':raw_mask_pixels,'clean_pixels':int(np.count_nonzero(mask)),'frame_sha256':sha(out/entry['frame']),'mask_sha256':sha(out/clean)};row['selected'].append(record)
                if np.count_nonzero(mask)<1000:record['status']='insufficient_after_removal';continue
                images.append(image);masks.append(mask);kept.append(record)
            asset={'id':face+'-'+source['id'],'facade':face,'video':source['id'],'youtubeId':source['youtubeId'],'sameUnit':source['sameUnit'],'sources':kept,'status':'running'};report['facades'].append(asset);save()
            if single_photo:
                asset['status']='masked-source-pool';save();continue
            try:
                if len(images)<2:raise ValueError('Insufficient automatically masked source frames')
                rgba,coverage,fit=cylindrical_median(images,masks,settings,gate);dest=out/(asset['id']+'.webp');Image.fromarray(rgba).save(dest,'WEBP',quality=settings['webp_quality'],method=6)
                cv2.imwrite(str(out/(asset['id']+'-coverage.png')),coverage);asset.update(status='completed',file=dest.name,bytes=dest.stat().st_size,sha256=sha(dest),pixels=list(Image.open(dest).size),registration=fit)
                if settings.get('illustrative_colour_field'):
                    backdrop=out/(asset['id']+'-colours.webp');Image.fromarray(illustrative_colour_field(rgba)).save(backdrop,'WEBP',quality=85,method=6)
                    asset['colour_field']={'file':backdrop.name,'bytes':backdrop.stat().st_size,'sha256':sha(backdrop),'description':'6x4 observed median colours, smoothed; illustrative gradient with no photographed geometry'}
                asset['supported_angular_span']=fit['angular_span_degrees']>=gate['minimum_observed_angular_span_degrees']
                if settings.get('illustrative_building_context'):
                    from exterior_context_fit import fit_context
                    label_images=[cv2.imread(str(out/entry['labels']),0) for entry in kept]
                    asset['illustrative_context']=fit_context(images,masks,label_images,fit,rgba,settings,detector.labels)
                # Colours describe observed pixels, not measured geometry.
                all_rgb=np.concatenate([im[m>0][:,::-1] for im,m in zip(images,masks)])
                asset['observed_median_rgb']=np.median(all_rgb,axis=0).astype(int).tolist()
                sky=[];ground=[];building=[]
                for im,m,e in zip(images,masks,kept):
                    labels=cv2.imread(str(out/e['labels']),0)
                    for collection,names in [(sky,{'sky'}),(ground,{'grass','earth','road','tree','sidewalk'}),(building,{'building','house','skyscraper'})]:
                        ids=[k for k,v in detector.labels.items() if v in names];pixels=im[(m>0)&np.isin(labels,ids)]
                        if len(pixels):collection.append(pixels[:,::-1])
                for key,collection in [('sky_rgb',sky),('ground_rgb',ground),('building_rgb',building)]:asset[key]=np.median(np.concatenate(collection),axis=0).astype(int).tolist() if collection else None
                asset['horizon_status']=('estimated from exterior vertical lines; independent calibration and floor height unmeasured' if fit.get('vertical_level',{}).get('status')=='estimated' else 'unmeasured; no stable exterior vertical-line estimate or floor-height measurement')
            except Exception as e:asset.update(status='failed',error=repr(e))
            save();print('panorama',job['home_id'],asset['id'],asset['status'],flush=True)
        reader.close()
    if single_photo:
        from single_photo import finish
        save();finish(out,job,report)
    report.update(status='completed',wall_seconds=time.monotonic()-started,vram_peak_allocated_bytes=detector.torch.cuda.max_memory_allocated(),gpu_name=detector.torch.cuda.get_device_name(),all_videos_scanned=all(v['full_video_scanned'] for v in report['videos']),manual_pixel_coordinates=0)
    report['model_files']=[{'name':str(p.relative_to(detector.cache)),'sha256':sha(p),'bytes':p.stat().st_size} for p in detector.cache.rglob('*') if p.is_file() and p.suffix in {'.safetensors','.pth','.json'} and not p.is_symlink()]
    save();return report
