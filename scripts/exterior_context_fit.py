"""Observed semantic silhouettes -> explicitly illustrative background blocks.

The distance is a declared modelling assumption. No metric building layout or
actual floor height is recovered. Unknown pixels never supply geometry samples.
"""
import math
import cv2
import numpy as np


def colour(pixels, quantile):
    if not len(pixels):
        return '#a8aaa5'
    brightness=pixels.mean(axis=1)
    low,high=np.quantile(brightness,[max(0,quantile-.1),min(1,quantile+.1)])
    selected=pixels[(brightness>=low)&(brightness<=high)]
    return '#'+''.join(f'{int(v):02x}' for v in np.median(selected if len(selected) else pixels,axis=0))


def repetition(values, fallback):
    values=np.asarray(values,float)
    if len(values)<32 or np.std(values)<2:
        return fallback,'illustrative default; image repetition unresolved'
    trend=cv2.GaussianBlur(values.reshape(-1,1),(1,0),8).ravel()
    values=values-trend
    corr=np.correlate(values,values,'full')[len(values)-1:]
    if corr[0]<1e-6:
        return fallback,'illustrative default; image repetition unresolved'
    corr/=corr[0]
    peaks=[i for i in range(8,min(80,len(values)//3)-1) if corr[i]>.2 and corr[i]>corr[i-1] and corr[i]>=corr[i+1]]
    if not peaks:
        return fallback,'illustrative default; image repetition unresolved'
    period=max(peaks,key=lambda i:corr[i])
    return max(2,min(60,round(len(values)/period))),'image intensity repetition; not a measured floor/window count'


def profiles_from_maps(rgba,building,ground,fit,settings):
    height,width=building.shape
    valid=rgba[:,:,3]>25
    building=building&valid;ground=ground&valid
    distance=float(settings.get('context_distance_m',65))
    low,high=fit['phi_bounds'];top,bottom=fit['vertical_bounds']
    bins=int(settings.get('context_building_bins',48));edges=np.linspace(0,width,bins+1,dtype=int)
    strips=[]
    for left,right in zip(edges[:-1],edges[1:]):
        yy,xx=np.where(building[:,left:right])
        if len(yy)<max(40,height*(right-left)*.04):
            strips.append(None);continue
        a,b=np.quantile(yy,[.025,.975])
        if b-a<height*.08:
            strips.append(None);continue
        pixels=rgba[:,left:right,:3][building[:,left:right]]
        strips.append({'left':int(left),'right':int(right),'top':float(a),'bottom':float(b),'median':np.median(pixels,axis=0)})
    groups=[]
    for strip in strips:
        if strip is None:continue
        previous=groups[-1] if groups else None
        if previous and math.degrees((high-low)*(strip['right']-previous['left'])/width)<=settings.get('context_max_segment_degrees',20) and strip['left']==previous['right'] and abs(strip['top']-previous['top'])<height*.045 and abs(strip['bottom']-previous['bottom'])<height*.12 and np.linalg.norm(strip['median']-previous['median'])<45:
            previous['right']=strip['right'];previous['top']=min(previous['top'],strip['top']);previous['bottom']=max(previous['bottom'],strip['bottom'])
        else:groups.append(dict(strip))
    buildings=[]
    for group in groups:
        left,right=group['left'],group['right'];phi0=low+(high-low)*left/width;phi1=low+(high-low)*right/width
        if math.degrees(phi1-phi0)<settings.get('context_min_segment_degrees',3):continue
        y0=max(0,int(group['top']));y1=min(height,int(group['bottom'])+1)
        pixels=rgba[:,left:right,:3][building[:,left:right]]
        crop=rgba[y0:y1,left:right,:3].astype(float);mask=building[y0:y1,left:right]
        with np.errstate(invalid='ignore',divide='ignore'):
            gray=crop.mean(axis=2);rows=np.divide((gray*mask).sum(axis=1),mask.sum(axis=1),out=np.zeros(len(gray)),where=mask.sum(axis=1)>0)
            columns=np.divide((gray*mask).sum(axis=0),mask.sum(axis=0),out=np.zeros(gray.shape[1]),where=mask.sum(axis=0)>0)
        row_count,row_status=repetition(rows,20);column_count,column_status=repetition(columns,6)
        top_y=-distance*(top+(bottom-top)*group['top']/height)
        bottom_y=-distance*(top+(bottom-top)*group['bottom']/height)
        buildings.append({'angle':float((phi0+phi1)/2),'angularBounds':[float(phi0),float(phi1)],
            'distance':distance,'width':float(2*distance*math.tan((phi1-phi0)/2)),
            'topAboveEye':float(top_y),'bottomAboveEye':float(bottom_y),'depth':6.,
            'wallColor':colour(pixels,.7),'windowColor':colour(pixels,.15),
            'windowRows':row_count,'windowColumns':column_count,
            'gridEvidence':{'rows':row_status,'columns':column_status}})
    yy,_=np.where(ground)
    ground_below_eye=None
    if len(yy)>=256:
        elevation=top+(bottom-top)*float(np.quantile(yy,.65))/height
        if elevation>.03:ground_below_eye=float(np.clip(distance*elevation,3,60))
    return {'buildings':buildings,'groundBelowEye':ground_below_eye,'assumedDistance':distance,
        'measuredLayout':False,'method':'Semantic silhouette strips projected at an assumed distance; approximate heights, colours and image repetition. Not detected building identities or measured geometry.',
        'groundStatus':'visual estimate at assumed distance; actual floor height unmeasured' if ground_below_eye is not None else 'unmeasured; insufficient visible road/ground',
        'buildingSamples':int(building.sum()),'groundSamples':int(ground.sum())}


def fit_context(images,masks,label_images,fit,rgba,settings,label_names):
    if fit.get('transform_kind')!='camera rotation':
        return {'buildings':[],'groundBelowEye':None,'reason':'Rotation coordinates required','measuredLayout':False}
    height,width=rgba.shape[:2];source_h,source_w=images[0].shape[:2];f=fit['focal_pixels_assumed']
    phi=np.linspace(*fit['phi_bounds'],width,dtype=np.float32);elevation=np.linspace(*fit['vertical_bounds'],height,dtype=np.float32)
    rays=np.stack([np.broadcast_to(np.sin(phi),(height,width)),np.broadcast_to(elevation[:,None],(height,width)),np.broadcast_to(np.cos(phi),(height,width))])
    valid_count=np.zeros((height,width),np.float32);building_count=valid_count.copy();ground_count=valid_count.copy()
    buildings=[int(k) for k,v in label_names.items() if v in {'building','house','skyscraper'}]
    grounds=[int(k) for k,v in label_names.items() if v in {'road','sidewalk','earth','land','field'}]
    for index,rotation in fit['transforms_to_reference'].items():
        index=int(index);q=np.einsum('ij,jhw->ihw',np.asarray(rotation).T,rays)
        mx=(source_w/2+f*q[0]/q[2]).astype(np.float32);my=(source_h/2+f*q[1]/q[2]).astype(np.float32);mx[q[2]<=0]=-100;my[q[2]<=0]=-100
        valid=cv2.remap(masks[index],mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT)>220
        labels=cv2.remap(label_images[index],mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT,borderValue=255)
        valid_count+=valid;building_count+=valid&np.isin(labels,buildings);ground_count+=valid&np.isin(labels,grounds)
    building=(valid_count>0)&(building_count>=valid_count*.5);ground=(valid_count>0)&(ground_count>=valid_count*.5)
    return profiles_from_maps(rgba,building,ground,fit,settings)
