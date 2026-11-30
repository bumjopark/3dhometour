"""Source-observed quarter arcs and paired sliding strokes, never guessed doors."""
import math
import numpy as np
from scipy import ndimage as ndi
from partition_recovery import effective_bands
from trace_plan import wall_bands


def sliding_strokes(gray,ink,scale,settings):
    """Separate observed lines from a gray floor without erasing source ink."""
    strokes,_=wall_bands(ink,5,1)
    local=settings.get('sliding_local_contrast',{})
    if not local.get('enabled'):return strokes
    values=gray.astype(float)
    for axis,tag in [(0,'h'),(1,'v')]:
        for offset_m in local['flank_offsets_m']:
            shift=max(2,round(offset_m/scale[1-axis]))
            contrast=np.minimum(np.roll(values,shift,axis=axis),np.roll(values,-shift,axis=axis))-values
            # Rolled image edges are not observed neighboring pixels.
            if axis==0:contrast[:shift,:]=contrast[-shift:,:]=0
            else:contrast[:,:shift]=contrast[:,-shift:]=0
            found,_=wall_bands(ink&(contrast>=local['minimum_contrast']),5,1)
            strokes.extend(w for w in found if w['axis']==tag)
    return strokes


def room_pair(a,b,axis,rooms,labels,scale,footprint):
    middle=(np.array(a)+b)/2;perp=1-axis;found=[]
    kinds={r['id']:r['kind'] for r in labels}
    for sign in [-1,1]:
        matches=[]
        for distance_m in [.3,.45,.6]:
            p=middle.copy();p[perp]+=sign*distance_m/scale[perp]
            x,y=map(lambda v:int(round(v)),p)
            if not (0<=x<footprint.shape[1] and 0<=y<footprint.shape[0] and footprint[y,x]):break
            inside=[r for r in rooms if r['bounds'][0]<=p[0]<=r['bounds'][2] and r['bounds'][1]<=p[1]<=r['bounds'][3]]
            if len(inside)==1:matches=inside;break
        if not matches:return None
        found.append(matches[0]['id'])
    if found[0]==found[1] or not any(kinds[x] in {'bedroom','bath','dress','utility'} for x in found):return None
    return found


def detect(rgb,gray,footprint,rooms,labels,bands,scale,params):
    settings=params.get('source_door_symbols',{})
    if not settings.get('enabled'):return [],{'enabled':False}
    ink=(gray<settings['ink_gray_max'])&(rgb.max(2).astype(int)-rgb.min(2)<settings['neutral_spread_max'])&footprint
    distance=ndi.distance_transform_edt(~ink);effective=list(effective_bands(bands,scale,params));proposals=[];rejected=[];source_observations=[]
    def support(points):
        xy=np.rint(points).astype(int);valid=(xy[:,0]>=0)&(xy[:,0]<gray.shape[1])&(xy[:,1]>=0)&(xy[:,1]<gray.shape[0]);hit=np.zeros(len(xy),bool)
        hit[valid]=distance[xy[valid,1],xy[valid,0]]<=settings['ink_tolerance_px']
        return float(hit.mean())
    def admit(a,b,axis,kind,score,extra):
        width=math.dist(a,b)*scale[axis]
        if not settings['minimum_width_m']<=width<=settings['maximum_width_m']:
            rejected.append({'kind':kind,'width_m':width,'reason':'outside-0.6-1.3m','from':a,'to':b});return
        # Source evidence is recorded before room association for diagnostics.
        # An unresolved association still cannot create an opening.
        # Source solid wall body must not run through the proposed passage.
        p=np.linspace(a,b,40)[4:-4];perp=1-axis;offset=max(2,.06/scale[perp]);density=[]
        for d in [-offset,0,offset]:
            q=p.copy();q[:,perp]+=d;xy=np.rint(q).astype(int);xy[:,0]=np.clip(xy[:,0],0,gray.shape[1]-1);xy[:,1]=np.clip(xy[:,1],0,gray.shape[0]-1)
            density.append(float((gray[xy[:,1],xy[:,0]]<100).mean()))
        if min(density)>.5:return
        observed={'from':list(a),'to':list(b),'axis':axis,'kind':kind,'width_m':width,'score':score,'source_body_density':density,**extra}
        pair=room_pair(a,b,axis,rooms,labels,scale,footprint)
        source_observations.append({**observed,'room_pair':pair,'admitted':bool(pair),'rejection':None if pair else 'room-cell-pair-unresolved'})
        if not pair:return
        proposals.append({'from':list(a),'to':list(b),'axis':axis,'kind':kind,'width_m':width,'connects':pair,'score':score,'source_body_density':density,**extra})
    angles=np.linspace(math.radians(12),math.radians(78),25)
    for wall in effective:
        axis=0 if wall['axis']=='h' else 1;perp=1-axis
        if (wall['to'][axis]-wall['from'][axis])*scale[axis]<.18:continue
        for end in ['from','to']:
            sign=1 if end=='to' else -1
            for offset in [0,-wall['thicknessPixels']/2,wall['thicknessPixels']/2]:
                hinge=np.array(wall[end],float);hinge[perp]+=offset
                for radius in range(max(4,math.floor(.4/scale[axis])),math.ceil(1.6/scale[axis])+1):
                    for side in [-1,1]:
                        vectors=np.zeros((len(angles),2));vectors[:,axis]=sign*np.cos(angles);vectors[:,perp]=side*np.sin(angles)
                        arc=support(hinge+radius*vectors)
                        if arc<settings['minimum_arc_support']:continue
                        radial_offset=max(3,.09/scale[axis])
                        flank=max(support(hinge+(radius+d)*vectors) for d in [-radial_offset,radial_offset])
                        if flank>settings['maximum_arc_flank_support']:continue
                        leaf=hinge.copy();leaf[perp]+=side*radius
                        if support(np.linspace(hinge,leaf,30)[4:])<settings['minimum_leaf_support']:continue
                        opposite=vectors.copy();opposite[:,axis]*=-1
                        if support(hinge+radius*opposite)>.6:continue
                        closure=hinge.copy();closure[axis]+=sign*radius
                        admit(hinge.tolist(),closure.tolist(),axis,'swing-quarter-arc',arc,{'radius_pixels':radius,'hinge':hinge.tolist(),'arc_flank_support':flank,'anchor':wall})
    if settings.get('allow_paired_angled_leaf'):
        # Rendered brochures often omit the swing arc. Two parallel oblique
        # leaf edges plus BOTH source jambs supply an alternative observation.
        # A single line or a model guess never supplies an opening.
        import cv2
        ys,xs=np.nonzero(footprint);box=[int(xs.min()),int(ys.min()),int(xs.max())+1,int(ys.max())+1]
        edges=cv2.Canny(gray[box[1]:box[3],box[0]:box[2]],40,120)
        raw=cv2.HoughLinesP(edges,1,np.pi/360,threshold=10,minLineLength=max(8,int(.5/max(scale))),maxLineGap=2)
        lines=[]
        for raw_line in ([] if raw is None else raw[:,0]):
            a=np.array(raw_line[:2],float)+box[:2];b=np.array(raw_line[2:],float)+box[:2];delta=b-a;length=np.linalg.norm(delta)
            angle=abs(math.degrees(math.atan2(delta[1],delta[0])))%90
            if not 8<=angle<=82 or not .5<=np.linalg.norm(delta*scale)<=1.4:continue
            lines.append((a,b,delta/length,length))
        for i,(a,b,u,length) in enumerate(lines):
            pair=next((line for j,line in enumerate(lines) if j!=i and abs(np.dot(u,line[2]))>.995
                       and .7<=abs(np.cross(u,line[0]-a))<=4.5
                       and min(max(np.dot(line[0]-a,u),np.dot(line[1]-a,u)),length)-max(min(np.dot(line[0]-a,u),np.dot(line[1]-a,u)),0)>.65*length),None)
            if pair is None:continue
            for tip in [a,b]:
                leaf=b if np.array_equal(tip,a) else a
                for wall in effective:
                    axis=0 if wall['axis']=='h' else 1;perp=1-axis
                    for end in ['from','to']:
                        hinge=np.array(wall[end],float)
                        if np.linalg.norm((tip-hinge)*scale)>.18:continue
                        sign=1 if end=='to' else -1
                        # The leaf must swing into the proposed gap, not back
                        # over the supporting wall.
                        if sign*(leaf[axis]-hinge[axis])<-.12/scale[axis]:continue
                        radius=float(np.linalg.norm(leaf-hinge));closure=hinge.copy();closure[axis]+=sign*radius
                        jamb=any(np.linalg.norm((closure-np.array(other[e]))*scale)<.18 for other in effective if other is not wall for e in ['from','to'])
                        if not jamb:continue
                        admit(hinge.tolist(),closure.tolist(),axis,'paired-angled-leaf-with-two-jambs',.9,{'leaf_edges':[[a.tolist(),b.tolist()],[pair[0].tolist(),pair[1].tolist()]],'hinge':hinge.tolist(),'leaf_length_pixels':radius,'arc_observed':False})
    # A sliding symbol must lie in a bounded observed gap and contain two thin,
    # overlapping strokes. Their extent never sets a wider invented passage.
    thin=sliding_strokes(gray,ink,scale,settings)
    for left in effective:
        axis=0 if left['axis']=='h' else 1;perp=1-axis
        for right in effective:
            if right['axis']!=left['axis'] or abs(right['from'][perp]-left['from'][perp])*scale[perp]>.1:continue
            lo=left['to'][axis];hi=right['from'][axis];width=(hi-lo)*scale[axis]
            if not settings['minimum_width_m']<=width<=settings['maximum_width_m']:continue
            fixed=(left['from'][perp]+right['from'][perp])/2
            maximum_thickness=settings.get('sliding_maximum_stroke_thickness_m',3*scale[perp])
            lines=[w for w in thin if w['axis']==left['axis'] and w['thicknessPixels']*scale[perp]<=maximum_thickness and abs(w['from'][perp]-fixed)*scale[perp]<=.15
                   and min(w['to'][axis],hi)-max(w['from'][axis],lo)>=(hi-lo)*.55]
            pairs=[(a,b) for i,a in enumerate(lines) for b in lines[i+1:] if .025<=abs(a['from'][perp]-b['from'][perp])*scale[perp]<=.15]
            if not pairs:continue
            a=[0.,0.];b=[0.,0.];a[axis]=lo;b[axis]=hi;a[perp]=b[perp]=fixed
            admit(a,b,axis,'paired-sliding-strokes',1,{'source_strokes':list(pairs[0])})
    selected=[]
    for p in sorted(proposals,key=lambda p:-p['score']):
        middle=(np.array(p['from'])+p['to'])/2
        if any(p['axis']==q['axis'] and np.linalg.norm((middle-(np.array(q['from'])+q['to'])/2)*scale)<.35 for q in selected):continue
        selected.append(p)
    return selected,{'enabled':True,'selected':selected,'rejected_widths':rejected,'source_observations':source_observations,'settings':settings,'method':'Quarter arc radius + radial contrast + visible door leaf + observed hinge; or two thin overlapping sliding strokes in a bounded source gap. Two actual room cells and source footprint required.'}


def cut_observed_doors(parts,doors,scale):
    if not doors:return parts
    result=[]
    for wall in parts:
        axis=0 if wall['from'][1]==wall['to'][1] else 1;perp=1-axis
        spans=[sorted([wall['from'][axis],wall['to'][axis]])]
        for door in doors:
            if wall.get('outer') or door['axis']!=axis or abs(door['from'][perp]-wall['from'][perp])*scale[perp]>.16:continue
            lo,hi=sorted([door['from'][axis],door['to'][axis]]);remaining=[]
            for a,b in spans:
                if hi<=a or lo>=b:remaining.append([a,b]);continue
                if a<lo:remaining.append([a,lo])
                if hi<b:remaining.append([hi,b])
            spans=remaining
        for a,b in spans:
            if (b-a)*scale[axis]<.01:continue
            w={**wall,'from':list(wall['from']),'to':list(wall['to'])};w['from'][axis]=a;w['to'][axis]=b;result.append(w)
    return result
