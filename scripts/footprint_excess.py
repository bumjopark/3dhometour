"""Conservative common-core veto: paired stair / lift symbols or explicit text.

The veto adds no geometry. Uncertain common-core boundaries are rejected rather
than subtracted. Corridors, PD labels and isolated crosses are not sufficient.
"""
import re
import cv2
import numpy as np

def boundary_wall_support(rgb,mask):
    """Distinguish a filled colour panel from an outline following dark walls."""
    ink=((rgb.mean(2)<135)&(rgb.max(2).astype(int)-rgb.min(2)<65)).astype('uint8')
    edge=mask & ~cv2.erode(mask.astype('uint8'),np.ones((3,3),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0).astype(bool)
    near=cv2.dilate(ink,np.ones((9,9),np.uint8)).astype(bool)
    ys,xs=np.where(mask)
    rectangle=int((xs.max()-xs.min()+1)*(ys.max()-ys.min()+1)) if len(xs) else 1
    return {'boundary_pixels':int(edge.sum()),'wall_supported_fraction':float((edge&near).sum()/max(1,edge.sum())),
            'rectangle_fill_fraction':float(mask.sum()/rectangle),'tolerance_pixels':4}

def inspect(rgb,mask,words=(),settings=None):
    settings=settings or {};limit=settings.get('analysis_max_side',600)
    boundary=boundary_wall_support(rgb,mask)
    background=bool(settings.get('reject_unsupported_background',False) and
                    boundary['rectangle_fill_fraction']>=.97 and boundary['wall_supported_fraction']<.10)
    scale=min(1,limit/max(rgb.shape[:2]));size=(round(rgb.shape[1]*scale),round(rgb.shape[0]*scale))
    im=cv2.resize(rgb,size,interpolation=cv2.INTER_AREA) if scale<1 else rgb
    inside=cv2.resize(mask.astype('uint8'),size,interpolation=cv2.INTER_NEAREST).astype(bool)
    gray=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY).astype('float32');span=min(gray.shape)
    chroma=im.max(2).astype(int)-im.min(2);crosses=[]
    for w in range(max(12,round(span*.045)),round(span*.17)+1,2):
        for ratio in (.9,1,1.1):
            h=round(w*ratio);t=np.full((h,w),255,np.float32)
            cv2.line(t,(1,1),(w-2,h-2),0,1);cv2.line(t,(w-2,1),(1,h-2),0,1)
            t=cv2.GaussianBlur(t,(3,3),.6);scores=cv2.matchTemplate(gray,t,cv2.TM_CCOEFF_NORMED)
            ys,xs=np.where((scores>=settings.get('minimum_cross_score',.70))&(scores==cv2.dilate(scores,np.ones((7,7),np.uint8))))
            for x,y in zip(xs,ys):
                if inside[y:y+h,x:x+w].mean()<.85 or (chroma[y:y+h,x:x+w]<25).mean()<.85:continue
                crosses.append({'box':[int(x),int(y),int(x+w),int(y+h)],'score':float(scores[y,x])})
    selected=[]
    for c in sorted(crosses,key=lambda c:-c['score']):
        a,b,cc,d=c['box'];center=np.array([(a+cc)/2,(b+d)/2])
        if any(np.linalg.norm(center-np.array([(v['box'][0]+v['box'][2])/2,(v['box'][1]+v['box'][3])/2]))<span*.06 for v in selected):continue
        selected.append(c)
        if len(selected)>=12:break
    paired=[]
    for cross in selected:
        a,b,c,d=cross['box'];pad=round(span*.28);x0=max(0,a-pad);y0=max(0,b-pad);x1=min(size[0],c+pad);y1=min(size[1],d+pad)
        patch=gray[y0:y1,x0:x1];best=None
        for w in range(max(16,round(span*.06)),round(span*.17)+1,2):
            for ratio in (1,1.4,1.8):
                h=round(w*ratio)
                for n in (6,7,8,9):
                    t=np.full((h,w),255,np.float32)
                    for x in np.linspace(1,w-2,n).astype(int):cv2.line(t,(x,1),(x,h-2),0,1)
                    for axis in (0,1):
                        template=t.T.copy() if axis else t;hh,ww=template.shape
                        if hh>patch.shape[0] or ww>patch.shape[1]:continue
                        scores=cv2.matchTemplate(patch,template,cv2.TM_CCOEFF_NORMED);_,score,_,(x,y)=cv2.minMaxLoc(scores);x+=x0;y+=y0
                        if score<settings.get('minimum_stair_score',.53):continue
                        # Neutral light enclosure and contained mask support.
                        region=im[y:y+hh,x:x+ww];white=((region.mean(2)>210)&(region.max(2).astype(int)-region.min(2)<25)).mean()
                        coverage=float(inside[y:y+hh,x:x+ww].mean())
                        # The enclosed mask can leave a stairwell interior
                        # open while still measuring its walls and adjacent
                        # lift. Require the lift inside, not the stair fill.
                        if white<.5:continue
                        # Separate symbols, rather than a cross inside a tile grid.
                        overlap=max(0,min(x+ww,c)-max(x,a))*max(0,min(y+hh,d)-max(y,b))
                        if overlap>0:continue
                        if best is None or score>best['score']:best={'box':[x,y,x+ww,y+hh],'score':score,'treads':n,'white_fraction':float(white),'mask_coverage':coverage}
        if best:paired.append({'kind':'paired-stairs-and-lift','lift':cross,'stairs':best})
    texts=[]
    for w in words:
        text=re.sub(r'\s','',w['text']);p=np.asarray(w['polygon']);x,y=p.mean(0);x,y=int(x),int(y)
        if not(0<=y<mask.shape[0] and 0<=x<mask.shape[1] and mask[y,x]):continue
        if re.search(r'계단|엘리베이터|승강기|^EV\.?$|공용홀|공용복도',text,re.I) and w.get('confidence',0)>=.6:
            a,b,c,d=(*p.min(0),*p.max(0));texts.append({'kind':'common-core-label','text':text,'box':[int(a),int(b),int(c)+1,int(d)+1]})
    suspects=np.zeros_like(mask)
    for pair in paired:
        for symbol in ('lift','stairs'):
            pair[symbol]['box']=[round(v/scale) for v in pair[symbol]['box']]
            a,b,c,d=pair[symbol]['box'];suspects[b:d,a:c]=True
    for t in texts:
        a,b,c,d=t['box'];suspects[max(0,b):min(d,mask.shape[0]),max(0,a):min(c,mask.shape[1])]=True
    if background:suspects|=mask
    count=int((suspects&mask).sum());accepted=not(paired or texts or background)
    return {'enabled':True,'accepted':accepted,'status':'measurable' if accepted else '배경 섞임' if background else '공용부 섞임',
            'suspect_pixels':count,'suspect_fraction':count/max(1,int(mask.sum())),
            'paired_core_candidates':paired,'common_labels':texts,'trimmed_pixels':0,'boundary_support':boundary,'background_panel':background,
            'method':'paired stair/lift symbols or explicit common-core label veto; no ambiguous trimming'},suspects
