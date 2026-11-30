"""Source-observed short door-side walls; never close a whole inferred room edge."""
import math
import numpy as np
from trace_plan import wall_bands


def partition_ink(rgb, gray, footprint, params):
    """Optional neutral-ink extension; keep structural wall calibration separate."""
    settings=params.get('partition_ink',{})
    ceiling=settings.get('gray_max',params['structural_wall_gray_max'])
    spread=settings.get('neutral_spread_max',65)
    return (gray<ceiling)&(rgb.max(2).astype(int)-rgb.min(2)<spread)&footprint


def observed_strip(w, gray, scale, params):
    settings=params.get('partition_ink',{})
    if not settings:return True
    axis=0 if w['axis']=='h' else 1;perp=1-axis
    if w['thicknessPixels']*scale[perp]>settings['maximum_thickness_m']:return False
    # The centre must be darker than both nearby surfaces. Wood grain, a grout
    # seam or the edge of a broad coloured fill cannot qualify on tone alone.
    lo=int(math.ceil(w['from'][axis]));hi=int(math.floor(w['to'][axis]))
    t=np.arange(lo,hi+1);fixed=int(round(w['from'][perp]));off=math.ceil(w['thicknessPixels']/2)+2
    if not len(t) or fixed-off<0 or fixed+off>=gray.shape[axis]:return False
    get=lambda f: gray[f,t] if axis==0 else gray[t,f]
    middle=float(np.median(get(fixed)));flanks=[float(np.median(get(fixed+s*off))) for s in [-1,1]]
    return middle+settings['minimum_flank_contrast']<=min(flanks)


def novel_fragments(stroke,existing,scale,minimum_m=.15):
    axis=0 if stroke['axis']=='h' else 1;perp=1-axis
    coverage=[(w['from'][axis],w['to'][axis]) for w in existing if w['axis']==stroke['axis'] and abs(w['from'][perp]-stroke['from'][perp])*scale[perp]<=.12]
    result=[]
    for lo,hi in uncovered(stroke['from'][axis],stroke['to'][axis],coverage):
        if (hi-lo)*scale[axis]<minimum_m:continue
        w={**stroke,'from':list(stroke['from']),'to':list(stroke['to'])};w['from'][axis]=lo;w['to'][axis]=hi;result.append(w)
    return result


def paired_source_jambs(candidates,bands,scale,settings):
    """Two collinear caps, each attached to an existing perpendicular wall.

    A lone cabinet edge and two staggered bathtub strokes cannot qualify.
    Coordinates and the gap come unchanged from source ink.
    """
    if not settings.get('enabled'):return [],[]
    approved=[];audit=[]
    def anchored(point,axis):
        perp=1-axis
        return any((0 if w['axis']=='h' else 1)==perp
                   and abs(point[axis]-w['from'][axis])*scale[axis]<=w['thicknessPixels']*scale[axis]/2+settings['anchor_slack_m']
                   and min(w['from'][perp],w['to'][perp])-settings['anchor_slack_m']/scale[perp]<=point[perp]<=max(w['from'][perp],w['to'][perp])+settings['anchor_slack_m']/scale[perp]
                   and (w['to'][perp]-w['from'][perp])*scale[perp]>=.5 for w in bands)
    for i,a in enumerate(candidates):
        if not a.get('boundary_rooms'):continue
        axis=0 if a['axis']=='h' else 1;perp=1-axis
        for b in candidates[i+1:]:
            if b.get('boundary_rooms')!=a['boundary_rooms'] or b['axis']!=a['axis']:continue
            if abs(a['from'][perp]-b['from'][perp])*scale[perp]>settings['maximum_line_offset_m']:continue
            left,right=sorted([a,b],key=lambda w:w['from'][axis]);gap=(right['from'][axis]-left['to'][axis])*scale[axis]
            if not .6<=gap<=1.3 or not anchored(left['from'],axis) or not anchored(right['to'],axis):continue
            audit.append({'strokes':[left,right],'gap_m':gap,'reason':'two-collinear-observed-jambs-attached-to-existing-perpendicular-walls'})
            for w in [left,right]:
                if w not in approved:approved.append(w)
    return approved,audit


def paired_cap_extents(pairs,rgb,gray,footprint,scale,params):
    """Undo room-cell clipping only along continuous observed paired-cap ink."""
    settings=params['observed_partition_recovery']['paired_jambs'];limit=settings.get('maximum_source_extension_m',0)
    if not limit:return [],[]
    ink=partition_ink(rgb,gray,footprint,{**params,'partition_ink':params['observed_partition_recovery']['ink']});mapping=[];audit=[]
    for pair in pairs:
        extended=[]
        for original in pair['strokes']:
            axis=0 if original['axis']=='h' else 1;perp=1-axis;fixed=int(round(original['from'][perp]));half=max(0,(original['thicknessPixels']-1)//2)
            strip=ink[max(0,fixed-half):fixed+half+1,:] if axis==0 else ink[:,max(0,fixed-half):fixed+half+1]
            support=strip.mean(axis=0 if axis==0 else 1)>=settings['minimum_cross_support']
            candidate={**original,'from':list(original['from']),'to':list(original['to'])}
            for key,sign in [('from',-1),('to',1)]:
                old=int(round(original[key][axis]));last=old
                for distance in range(1,math.floor(limit/scale[axis])+1):
                    position=old+sign*distance
                    if not 0<=position<len(support) or not support[position]:break
                    last=position
                if abs(last-old)*scale[axis]>=settings['minimum_source_extension_m']:candidate[key][axis]=last
            if not observed_strip(candidate,gray,scale,{**params,'partition_ink':params['observed_partition_recovery']['ink']}):candidate=original
            extended.append(candidate)
        axis=0 if extended[0]['axis']=='h' else 1
        gap=float((extended[1]['from'][axis]-extended[0]['to'][axis])*scale[axis])
        accepted=.6<=gap<=1.3
        audit.append({'original_strokes':pair['strokes'],'candidate_strokes':extended,'gap_m':gap,'accepted':accepted})
        if accepted:
            for original,candidate in zip(pair['strokes'],extended):mapping.append((original,candidate))
            pair['strokes']=extended;pair['gap_m']=gap
    return mapping,audit


def uncovered(lo, hi, spans):
    result=[]; cursor=lo
    for a,b in sorted(spans):
        a=max(lo,a);b=min(hi,b)
        if b<=a:continue
        if a>cursor:result.append((cursor,a))
        cursor=max(cursor,b)
    if cursor<hi:result.append((cursor,hi))
    return result


def effective_bands(bands, scale, params):
    for w in bands:
        axis=0 if w['axis']=='h' else 1
        length=(w['to'][axis]-w['from'][axis])*scale[axis]
        if not w.get('recovery') and params.get('omit_short_thin_strips') and w['thicknessPixels']<=params['short_strip_max_thickness_px'] and params['short_strip_min_m']<=length<=params['short_strip_max_m']:continue
        yield w


def recover_core_tips(bands, source_bands, scale, params):
    """Restore observed faint tips of a long, already established dark wall.

    The source ceiling is the original structural threshold, not the gray
    furniture/partition threshold. Only the interval beyond the dark core is
    eligible; a nearby parallel line cannot replace or duplicate that core.
    """
    settings=params.get('core_endpoint_recovery',{})
    if not settings.get('enabled'):return []
    existing=list(effective_bands(bands,scale,params));added=[]
    for core in existing:
        if core.get('recovery') or not core.get('darkCoreThicknessPixels'):continue
        axis=0 if core['axis']=='h' else 1;perp=1-axis;lo,hi=core['from'][axis],core['to'][axis]
        if (hi-lo)*scale[axis]<settings['minimum_core_length_m']:continue
        for broad in source_bands:
            if broad['axis']!=core['axis'] or abs(broad['from'][perp]-core['from'][perp])>broad['thicknessPixels']/2:continue
            a,b=broad['from'][axis],broad['to'][axis]
            if max(0,min(hi,b)-max(lo,a))<settings['minimum_dark_core_fraction']*(b-a):continue
            if broad['thicknessPixels']*scale[perp]>settings['maximum_thickness_m']:continue
            extension=max(0,lo-a,b-hi)*scale[axis]
            if not settings['minimum_extension_m']<=extension<=settings['maximum_extension_m']:continue
            for start,end in uncovered(a,b,[(lo,hi)]):
                candidate={**core,'from':list(core['from']),'to':list(core['to']),'recovery':'source-observed-dark-core-tip'}
                candidate['from'][axis]=start;candidate['to'][axis]=end
                for fragment in novel_fragments(candidate,existing+added,scale,settings['minimum_extension_m']):
                    fragment['source_core']={k:core[k] for k in ['from','to','axis','thicknessPixels']}
                    added.append(fragment)
    return added


def boundary_fragments(stroke, existing, scale, minimum_m=.15):
    """Subtract actual parallel wall coverage, retaining observed inner spans.

    A whole wall near a concave envelope may contain a genuine interior tail.
    Proximity alone cannot prove the entire strip belongs to the outer wall.
    Never extends a source segment or recovers a missing door leaf.
    """
    axis=0 if stroke['axis']=='h' else 1;perp=1-axis;coverage=[]
    for old in existing:
        other_axis=0 if abs(old['from'][1]-old['to'][1])<1e-6 else 1
        tolerance=(stroke['thicknessPixels']*scale[perp]/2+.11) if old.get('outer') else .12
        if other_axis!=axis or abs(old['from'][perp]-stroke['from'][perp])*scale[perp]>tolerance:continue
        coverage.append(sorted([old['from'][axis],old['to'][axis]]))
    result=[]
    for lo,hi in uncovered(stroke['from'][axis],stroke['to'][axis],coverage):
        if (hi-lo)*scale[axis]<minimum_m:continue
        part={**stroke,'from':list(stroke['from']),'to':list(stroke['to'])}
        part['from'][axis]=lo;part['to'][axis]=hi
        part['recovery']='source-band-uncovered-by-outer-envelope';result.append(part)
    return result


def recover_door_side_bands(rgb, gray, footprint, rooms, labels, bands, scale, params):
    settings=params.get('door_side_partition_recovery',{})
    if not settings.get('enabled'):return [],[]
    minimum=settings['minimum_length_m']; maximum=settings['maximum_length_m']
    dark=partition_ink(rgb,gray,footprint,params)
    kinds={r['id']:r['kind'] for r in labels};existing=list(effective_bands(bands,scale,params))
    recovered=[];audit=[];seen=set()
    for i,a in enumerate(rooms):
        for b in rooms[i+1:]:
            ks=[kinds[a['id']],kinds[b['id']]]
            if 'balcony' in ks or not any(k in {'bedroom','bath','dress','utility'} for k in ks):continue
            for axis in [0,1]:
                perp=1-axis;aa=a['bounds'];bb=b['bounds'];lo=max(aa[axis],bb[axis]);hi=min(aa[axis+2],bb[axis+2])
                if (hi-lo)*scale[axis]<settings['minimum_boundary_m']:continue
                x,y=min([(aa[perp+2],bb[perp]),(bb[perp+2],aa[perp])],key=lambda v:abs(v[0]-v[1]))
                if abs(x-y)*scale[perp]>settings['boundary_distance_m']:continue
                fixed=(x+y)/2
                # Isolate this boundary before connected-strip extraction. A
                # short jamb can join the entire outer-wall network, whose
                # global component support would otherwise suppress it.
                margin=settings['line_distance_m']/scale[perp]
                box=[0,0,0,0];box[axis]=max(0,math.floor(lo));box[axis+2]=min(dark.shape[1-axis],math.ceil(hi)+1)
                box[perp]=max(0,math.floor(fixed-margin));box[perp+2]=min(dark.shape[axis],math.ceil(fixed+margin)+1)
                crop=dark[box[1]:box[3],box[0]:box[2]]
                candidates,_=wall_bands(crop,max(3,math.floor(minimum/scale[axis])),settings['minimum_thickness_px'])
                for w in candidates:
                    w['from']=[w['from'][j]+box[j] for j in [0,1]];w['to']=[w['to'][j]+box[j] for j in [0,1]]
                aligned=lambda w: (0 if w['axis']=='h' else 1)==axis and abs(w['from'][perp]-fixed)*scale[perp]<=settings['line_distance_m']
                coverage=[(w['from'][axis],w['to'][axis]) for w in existing if aligned(w)]
                before=uncovered(lo,hi,coverage)
                if not before or max(h-l for l,h in before)*scale[axis]<=1.3:continue
                accepted=[]
                for w in candidates:
                    if not aligned(w):continue
                    if not observed_strip(w,gray,scale,params):continue
                    length=(w['to'][axis]-w['from'][axis])*scale[axis]
                    if not minimum<=length<=maximum or w['thicknessPixels']*scale[perp]>settings['maximum_thickness_m']:continue
                    start=max(lo,w['from'][axis]);end=min(hi,w['to'][axis])
                    missing=uncovered(start,end,coverage)
                    if sum(h-l for l,h in missing)*scale[axis]<minimum:continue
                    # Keep source endpoints: clipping may trim outside this edge,
                    # but never extends a stroke or fills a white door gap.
                    for l,h in missing:
                        if (h-l)*scale[axis]<minimum:continue
                        u=list(w['from']);v=list(w['to']);u[axis]=l;v[axis]=h
                        accepted.append({**w,'from':u,'to':v,'recovery':'source-dark-door-side-fragment','boundary_rooms':[a['id'],b['id']]})
                after=uncovered(lo,hi,coverage+[(w['from'][axis],w['to'][axis]) for w in accepted])
                doors=[(l,h) for l,h in after if settings['minimum_door_m']<=(h-l)*scale[axis]<=settings['maximum_door_m']]
                ok=bool(accepted and doors)
                audit.append({'rooms':[a['id'],b['id']],'axis':axis,'fixed_pixel':fixed,'boundary_pixels':[lo,hi],'gaps_before_m':[(h-l)*scale[axis] for l,h in before],'gaps_after_m':[(h-l)*scale[axis] for l,h in after],'candidate_fragments':accepted,'accepted':ok,'reason':'observed-fragments-with-preserved-door' if ok else 'no-observed-fragment-or-no-door-gap-left'})
                if ok:
                    for w in accepted:
                        key=(w['axis'],tuple(w['from']),tuple(w['to']))
                        if key not in seen:seen.add(key);recovered.append(w)
    return recovered,audit


def shared_boundary_supported_candidates(candidates, rooms, labels, scales, settings):
    kinds = {row['id']: row['kind'] for row in labels}
    closed = {'bedroom', 'bath', 'dress', 'utility'}
    boundaries = []
    for index, a in enumerate(rooms):
        for b in rooms[index+1:]:
            if not (kinds[a['id']] in closed or kinds[b['id']] in closed):
                continue
            if 'balcony' in (kinds[a['id']], kinds[b['id']]):
                continue
            for axis in (0, 1):
                perp = 1-axis
                aa, bb = a['bounds'], b['bounds']
                low, high = max(aa[axis], bb[axis]), min(aa[axis+2], bb[axis+2])
                if (high-low)*scales[axis] < settings['minimum_shared_length_m']:
                    continue
                x, y = min([(aa[perp+2], bb[perp]), (bb[perp+2], aa[perp])], key=lambda v: abs(v[0]-v[1]))
                if abs(x-y)*scales[perp] > settings['maximum_boundary_separation_m']:
                    continue
                boundaries.append({'axis': axis, 'fixed': (x+y)/2, 'low': low, 'high': high,
                                   'rooms': [a['id'], b['id']]})
    accepted, audit = [], []
    for stroke in candidates:
        axis = 0 if stroke['axis'] == 'h' else 1
        perp = 1-axis
        low, high = sorted([stroke['from'][axis], stroke['to'][axis]])
        matches = [boundary for boundary in boundaries
                   if boundary['axis'] == axis
                   and abs(boundary['fixed']-stroke['from'][perp])*scales[perp] <= settings['maximum_line_distance_m']
                   and max(0, boundary['low']-low)*scales[axis] <= settings['maximum_endpoint_overhang_m']
                   and max(0, high-boundary['high'])*scales[axis] <= settings['maximum_endpoint_overhang_m']]
        if matches:
            accepted.append(stroke)
        audit.append({'stroke': stroke, 'accepted_for_classification': bool(matches),
                      'supporting_boundaries': matches,
                      'reason': 'Whole source stroke supported by shared-room boundary' if matches
                      else 'A short overlap cannot authorize extending a wall across another room interior'})
    return accepted, audit
