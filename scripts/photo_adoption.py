"""Conservative per-facade photo eligibility from existing alpha and projection.

No frame selection, model inference, mask edits or automatic public promotion.
The one-positive development calibration is not a general quality guarantee.
"""
import argparse,json,math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from auto_plan import dump,sha


def components(mask):
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    sizes=stats[1:,cv2.CC_STAT_AREA];total=int(mask.sum())
    return {'coverage':float(mask.mean()),'largest_fraction':float(sizes.max()/total) if total else 0.,
            'detached_pieces':max(0,int((sizes>=max(5,mask.size*.001)).sum())-1)}


def projected_alpha(image,window,spec,home,camera,grid=128):
    a=window.get('rotationY',0);normal=np.array([math.sin(a),0,math.cos(a)]);tangent=np.array([math.cos(a),0,-math.sin(a)])
    u,v=np.meshgrid((np.arange(grid)+.5)/grid-.5,(np.arange(grid)+.5)/grid-.5)
    center=np.array(window['position']);points=center+u[...,None]*window['size'][0]*tangent
    points[:,:,1]+=v*window['size'][1]
    eye=home['floor']['y']+home['eyeHeight'];cam=np.array([camera[0],eye,camera[1]])
    anchor=np.array([spec.get('anchor',[center[0],center[2]])[0],eye,spec.get('anchor',[center[0],center[2]])[1]])
    ray=points-cam;ray/=np.linalg.norm(ray,axis=2)[...,None];oc=cam-anchor;b=np.sum(ray*oc,axis=2)
    t=-b+np.sqrt(np.maximum(0,b*b-np.dot(oc,oc)+spec.get('radius',36)**2))
    direction=cam+t[...,None]*ray-anchor;forward=-np.sum(direction*normal,axis=2)
    x=.5+np.sum(direction*tangent,axis=2)/(2*forward*spec['tanHorizontal'])
    y=spec.get('horizonUV',.5)+direction[:,:,1]/(2*forward*spec['tanVertical'])
    alpha=np.asarray(image.convert('RGBA'))[:,:,3]/255.;h,w=alpha.shape
    inside=(forward>0)&(x>=0)&(x<1)&(y>=0)&(y<1)
    sampled=alpha[np.clip(((1-y)*h).astype(int),0,h-1),np.clip((x*w).astype(int),0,w-1)]
    edge=np.clip(np.minimum.reduce([x,1-x,y,1-y])/spec.get('feather',.14),0,1);edge=edge*edge*(3-2*edge)
    return sampled*inside*edge


def assess(home,candidate,asset_root,policy):
    rows=[];windows={w['id']:w for w in home.get('meshInterior',{}).get('fixtures',[]) if w['type'] in ('window','living-window')}
    rooms={r['id']:r for r in home['rooms']}
    for face,entry in candidate.get('facades',{}).items():
        row={'face':face,'windows':entry.get('windows',[]),'accepted':False};rows.append(row)
        if entry.get('status')!='candidate':row['reason']=entry.get('reason','No candidate');continue
        choices=[windows[w] for w in row['windows'] if w in windows and candidate.get('windowRooms',{}).get(w) in rooms]
        if not choices:row['reason']='No existing aperture with a recognized room';continue
        win=max(choices,key=lambda w:(w['size'][0]*w['size'][1],w['id']));spec=candidate['photos'][win['id']]
        path=asset_root/Path(spec['url']).name
        if not path.exists():row['reason']='Existing alpha asset missing';continue
        im=Image.open(path);native=components(np.asarray(im.convert('RGBA'))[:,:,3]>127)
        room=rooms[candidate['windowRooms'][win['id']]];a=win.get('rotationY',0)
        poses={'start':room['spawn'],'near':[win['position'][0]+math.sin(a),win['position'][2]+math.cos(a)]}
        metrics={}
        for name,p in poses.items():
            alpha=projected_alpha(im,win,spec,home,p,policy['grid']);metrics[name]={**components(alpha>=policy['alpha_threshold']),'mean_alpha':float(alpha.mean())}
        row.update(window=win['id'],room=room['id'],asset_sha256=sha(path),native=native,poses=metrics,
                   minimum_coverage=min(m['coverage'] for m in metrics.values()),minimum_largest_fraction=min(m['largest_fraction'] for m in metrics.values()),
                   maximum_detached_pieces=max(m['detached_pieces'] for m in metrics.values()))
        row['accepted']=bool(policy['enabled'] and row['minimum_coverage']>=policy['minimum_coverage'] and row['minimum_largest_fraction']>=policy['minimum_largest_fraction'] and row['maximum_detached_pieces']<=policy['maximum_detached_pieces'])
        row['reason']='Eligible for blind review only' if row['accepted'] else 'Keep example exterior: conservative mask/projection criteria'
    return {'home':home['id'],'rows':rows,'public_promotion':False,'scope':'Development calibration with one positive; generality unverified'}


def select_eligible_photos(candidate,assessment,policy_sha256):
    accepted={r['face'] for r in assessment['rows'] if r['accepted']}
    windows={w for face in accepted for w in candidate['facades'][face]['windows']}
    return {**candidate,'photos':{k:v for k,v in candidate['photos'].items() if k in windows},
        'facades':{k:({**v,'adoption_eligible':True} if k in accepted else {**v,'status':'example-fallback','adoption_eligible':False}) for k,v in candidate['facades'].items()},
        'automatic_promotion':False,'adoption_policy_sha256':policy_sha256}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--home',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--policy',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('Output already exists')
    r=assess(json.loads(a.home.read_text()),json.loads(a.candidate.read_text()),a.assets,json.loads(a.policy.read_text()));r.update(policy=str(a.policy),policy_sha256=sha(a.policy),home_sha256=sha(a.home),candidate_sha256=sha(a.candidate));a.output.parent.mkdir(parents=True,exist_ok=True);dump(a.output,r)
