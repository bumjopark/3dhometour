#!/usr/bin/env python3
"""Original-image draft: automatic footprint, OCR seeds, dimension ticks and windows.

No reference trace or house-specific coordinates are accepted. All proposals
remain needs_review; a navigation check is not a geometric accuracy claim.
"""
import hashlib, json, re, time
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw
from trace_plan import largest, contour, wall_bands, intervals, infer_rooms

def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

from source_background import page_background

def main_component(rgb,params=None):
    gray=rgb.mean(2);chroma=rgb.max(2).astype(int)-rgb.min(2)
    # Bright coloured room fills belong to the plan. Saturated dark callout
    # strokes (red boxes/arrows) do not become the footprint.
    mask=ndi.binary_opening((gray<242)&((chroma<65)|(rgb.min(2)>80))&~page_background(rgb,params or {}),structure=np.ones((3,3)))
    mask=ndi.binary_closing(mask,structure=np.ones((7,7)))
    labels,_=ndi.label(mask);options=[]
    for i,s in enumerate(ndi.find_objects(labels),1):
        if s is None:continue
        y,x=s;area=int((labels[s]==i).sum());w=x.stop-x.start;h=y.stop-y.start
        if min(w,h)>80 and area/(w*h)>.15 and x.start>1 and y.start>1 and x.stop<rgb.shape[1]-1 and y.stop<rgb.shape[0]-1: options.append((area,i))
    if not options:raise ValueError('No compact main plan component')
    filled=ndi.binary_fill_holes(labels==max(options)[1])
    filled=ndi.binary_opening(filled,structure=np.ones((17,17)))
    filled=ndi.binary_fill_holes(largest(ndi.binary_closing(filled,structure=np.ones((17,17)))))
    # Piecewise constant row envelope removes dimension leaders and raster noise.
    rows=[]
    for y in range(filled.shape[0]):
        xs=np.flatnonzero(filled[y])
        if len(xs)>80:rows.append((y,int(xs[0]),int(xs[-1]+1)))
    runs=[]
    for y,left,right in rows:
        if not runs or abs(left-np.median([r[1] for r in runs[-1]]))>20 or abs(right-np.median([r[2] for r in runs[-1]]))>20:runs.append([])
        runs[-1].append((y,left,right))
    runs=[r for r in runs if len(r)>=20]
    if not runs:raise ValueError('No stable footprint rows')
    output=np.zeros_like(filled)
    for r in runs:
        left=round(float(np.median([x[1] for x in r])));right=round(float(np.median([x[2] for x in r])))
        output[r[0][0]:r[-1][0]+1,left:right]=True
    output=ndi.binary_fill_holes(largest(output))
    poly=contour(output,epsilon=0)
    # Exact cell contour includes collinear points; schema requires turns only.
    poly=[p for i,p in enumerate(poly) if (np.array(p)-poly[i-1])[0]*(np.array(poly[(i+1)%len(poly)])-p)[1] != (np.array(p)-poly[i-1])[1]*(np.array(poly[(i+1)%len(poly)])-p)[0]]
    return output,poly

def plan_component(rgb,params,words=()):
    """Optional reviewed region selection; legacy generation stays unchanged."""
    selection=params.get('region_selection')
    if not selection or not selection.get('enabled'):
        mask,poly=main_component(rgb,params);return mask,poly,None
    from plan_region import select_region
    region=select_region(rgb,selection,words);x0,y0,x1,y1=region['box']
    crop=rgb[y0:y1,x0:x1]
    local,poly=main_component(crop,params)
    mask=np.zeros(rgb.shape[:2],bool);mask[y0:y1,x0:x1]=local
    return mask,[[x+x0,y+y0] for x,y in poly],region

def word_record(w):
    p=np.asarray(w['polygon']);bounds=[float(p[:,0].min()),float(p[:,1].min()),float(p[:,0].max()),float(p[:,1].max())]
    return {**w,'center':p.mean(0).tolist(),'bounds':bounds,'source_label_boxes':[bounds]}

def room_kind(text,fuzzy=True):
    from room_dictionary import settings,classify
    dictionary=settings()
    if dictionary.get('enabled'):return classify(text,dictionary)['kind']
    t=re.sub(r'[\s/|]','',text)
    for pattern,kind in [('주방|식당','kitchen'),('거실','living'),('드레스|파우더','dress'),('알파|멀티룸','alpha'),('현관','entry'),('실외기|다용도|다목적|팬트리|펜트리|대피공간','utility'),('욕실|욕심','bath'),('침실|안방','bedroom'),('발코니|말코니|밥코니','balcony')]:
        if re.search(pattern,t):return kind
    # A single OCR syllable substitution is advisory, never a confirmed label.
    for canonical,kind in ([('실외기실','utility'),('현관','entry'),('드레스룸','dress'),('알파공간','alpha')] if fuzzy else []):
        if len(t)==len(canonical) and sum(a!=b for a,b in zip(t,canonical))<=1:return kind
    return None

def normalized_room_name(text,kind,confidence):
    from room_names import normalize_name
    return normalize_name(text,kind)

def infer_scale(gray,words,poly,params=None):
    # Thin dimension ticks, not glyph strokes. Work only beside the selected
    # footprint: a smaller second plan on the same page cannot set its scale.
    p=np.array(poly);lo=p.min(0);hi=p.max(0);clean=gray.copy();candidates=[]
    for w in words:
        x0,y0,x1,y1=np.array(w['bounds']).astype(int)
        # OCR often calls a solid vertical dimension tick "1". Erasing that
        # stroke destroys the bracket around otherwise readable dimensions.
        text=re.sub('[, ]','',w['text'])
        if (params or {}).get('retain_tick_like_ocr',False) and re.fullmatch(r'\d{1,2}',text) and (y1-y0)/max(1,x1-x0)>=(params or {})['tick_ocr_minimum_aspect']:
            continue
        clean[max(0,y0):y1+1,max(0,x0):x1+1]=255
    for w in words:
        text=re.sub('[, ]','',w['text'])
        if not re.fullmatch(r'\d{3,5}',text) or not 500<=int(text)<=30000 or w['confidence']<.7:continue
        b=w['bounds'];axis=int(b[3]-b[1]>b[2]-b[0]);perp=1-axis;at=w['center'][axis];c=w['center'][perp]
        margin=max(80,min(220,.35*(hi[perp]-lo[perp])))
        if (params or {}).get('adaptive_printed_ticks'):
            import cv2
            inside=cv2.pointPolygonTest(np.asarray(poly,dtype=np.float32),tuple(map(float,w['center'])),False)>=0
        else:inside=lo[perp]<c<hi[perp]
        if inside or not lo[perp]-margin<=c<=hi[perp]+margin or not lo[axis]-40<at<hi[axis]+40:continue
        half=max(10,min(21,(b[perp+2]-b[perp])/2+2));low=max(0,int(lo[axis]-40));high=min(gray.shape[perp],int(hi[axis]+40))
        pl=max(0,int(c-half));ph=min(gray.shape[axis],int(c+half)+1)
        patch=clean[pl:ph,low:high] if axis==0 else clean[low:high,pl:ph].T
        tick_length=(max(4,min(12,round((b[perp+2]-b[perp])*.8)))
                     if (params or {}).get('adaptive_printed_ticks') else 12)
        ticks=ndi.binary_opening(patch<235,structure=np.ones((tick_length,1)));profile=ticks.sum(0)
        centers=[(a+b-1)/2+low for a,b in intervals(profile>=tick_length)]
        before=[t for t in centers if t<at-10];after=[t for t in centers if t>at+10]
        if not before or not after:continue
        a,z=max(before),min(after);m=int(text)/1000/(z-a);coverage=(z-a)/(hi[axis]-lo[axis])
        maximum=(params or {}).get('maximum_meters_per_pixel',.06)
        if .005<m<maximum:
            candidates.append({'text':text,'confidence':w['confidence'],'axis':axis,'pixelFrom':a,'pixelTo':z,'metersPerPixel':m,'center':w['center'],'coverage':coverage,'overall':bool(int(text)>=8000 and .75<coverage<1.15)})
    selected=[];methods=[]
    for axis in (0,1):
        pool=[c for c in candidates if c['axis']==axis]
        overall=[c for c in pool if c['overall']]
        if overall:
            selected.append(max(overall,key=lambda c:(c['coverage'],c['confidence'])));methods.append('printed-overall-dimension');continue
        partial=[c for c in pool if .08<c['coverage']<.8]
        # Multiple distinct labels must independently support a common scale.
        unique={(tuple(c['center']),c['text']):c for c in partial};partial=list(unique.values())
        median=float(np.median([c['metersPerPixel'] for c in partial])) if partial else None
        consistent=[c for c in partial if abs(c['metersPerPixel']/median-1)<=.05]
        if len(consistent)>=3 and len(consistent)/len(partial)>=.75:
            selected.append(min(consistent,key=lambda c:abs(c['metersPerPixel']-median)));methods.append('consistent-partial-dimensions')
        else:selected.append(None);methods.append('unverified')
    if not any(selected):raise ValueError('No reliable printed dimension beside selected footprint; input requires a dimensioned plan (do not transfer another plan variant)')
    verified=[v is not None for v in selected];fallback=next(v for v in selected if v is not None)
    axes=[(v or fallback)['metersPerPixel'] for v in selected]
    return selected[0] or fallback,{'selected':selected[0] or fallback,'selected_axes':selected,'meters_per_pixel_axes':axes,'axis_verified':verified,'axis_methods':methods,'candidates':candidates,'independent_axis':[selected[1]] if selected[1] else [],'status':'needs_review','missing_axis_assumption':'Unobserved axis uses the other scale; not independently verified.' if not all(verified) else None,'relative_axis_disagreement':abs(axes[1]/axes[0]-1)}

def join_split_room_aliases(words,wallmask,known_fragments=False):
    """Join tightly stacked source fragments only into an exact alias.

    Whole labels such as 현관 and 팬트리 remain separate. The second pass
    permits a known suffix or explicitly parenthesized bedroom qualifier.
    Ambiguous pairings and intervening source walls abstain.
    """
    from room_dictionary import settings,classify,numbered_qualifier
    dictionary=settings()
    if not dictionary.get('enabled'):return words
    readings=[classify(w['text'],dictionary) for w in words]
    unknown=[i for i,w in enumerate(words) if readings[i]['status']=='needs_review']
    eligible=list(range(len(words))) if known_fragments else unknown
    candidates=[]
    for i in eligible:
        upper=words[i];a=upper['bounds'];ha=a[3]-a[1]
        for j in eligible:
            if i==j:continue
            lower=words[j];b=lower['bounds'];hb=b[3]-b[1]
            if known_fragments:
                kinds=[readings[k] for k in [i,j]]
                if not any(v['status']=='room' for v in kinds):continue
                if not all(re.search('[A-Za-z가-힣]',words[k]['text']) for k in [i,j]):continue
                if any(v['status']=='nonroom' for v in kinds):continue
                if all(v['status']=='room' for v in kinds):
                    # Two whole room names remain distinct. Only printed,
                    # balanced parentheses explicitly identify one space.
                    if not numbered_qualifier(upper['text'].strip()+lower['text'].strip(),dictionary):continue
            dy=lower['center'][1]-upper['center'][1]
            if min(ha,hb)<=0 or dy<.45*min(ha,hb) or not .5<=ha/hb<=2:continue
            gap=b[1]-a[3];overlap=min(a[2],b[2])-max(a[0],b[0])
            if not -.35*min(ha,hb)<=gap<=.35*min(ha,hb):continue
            if overlap<.8*min(a[2]-a[0],b[2]-b[0]):continue
            if abs(upper['center'][0]-lower['center'][0])>.25*max(a[2]-a[0],b[2]-b[0]):continue
            text=upper['text'].strip()+lower['text'].strip()
            if classify(text,dictionary)['status']!='room':continue
            points=np.linspace(upper['center'],lower['center'],max(2,round(np.linalg.norm(np.array(upper['center'])-lower['center']))+1)).astype(int)
            if np.any(wallmask[np.clip(points[:,1],0,wallmask.shape[0]-1),np.clip(points[:,0],0,wallmask.shape[1]-1)]):continue
            candidates.append((i,j,text))
    counts={i:sum(i in pair[:2] for pair in candidates) for i in eligible}
    replacements={};removed=set()
    for i,j,text in candidates:
        if counts[i]!=1 or counts[j]!=1:continue
        upper,lower=words[i],words[j];a,b=upper['bounds'],lower['bounds']
        bounds=[min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])]
        replacements[i]={**upper,'text':text,'bounds':bounds,
            'source_label_boxes':upper.get('source_label_boxes',[a])+lower.get('source_label_boxes',[b]),
            'center':[(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2],
            'confidence':min(upper['confidence'],lower['confidence']),
            'merged_readings':[text],
            'source_fragment_readings':upper.get('source_fragment_readings',upper.get('merged_readings',[upper['text']]))+lower.get('source_fragment_readings',lower.get('merged_readings',[lower['text']])),
            'merge_evidence':'Tightly stacked source fragments form an exact alias or explicit parenthetical qualifier; unique pairing and no intervening wall'}
        removed.add(j)
    return [replacements.get(i,w) for i,w in enumerate(words) if i not in removed]

def merge_room_words(words,wallmask):
    """Merge overlapping/multiline readings of one label, never through a wall.

    Bounded label crops may each read the same complete two-line room name.
    Their boxes still overlap or have a sub-character vertical gap. Preserve
    different printed room numbers and spatially separate repeated room names.
    """
    words=join_split_room_aliases(words,wallmask)
    merged=[]
    for word in words:
        compact=re.sub(r'\s','',word['text']);kind=room_kind(compact)
        match=None
        for prior in merged:
            text=re.sub(r'\s','',prior['text'])
            if kind is None or kind!=room_kind(text) or not (compact==text or compact in text or text in compact):continue
            if re.findall(r'\d+',compact)!=re.findall(r'\d+',text):continue
            a,b=word['bounds'],prior['bounds'];ha=a[3]-a[1];hb=b[3]-b[1]
            overlap=min(a[2],b[2])-max(a[0],b[0]);gap=max(a[1],b[1])-min(a[3],b[3])
            if overlap<.5*min(a[2]-a[0],b[2]-b[0]) or gap>.5*min(ha,hb):continue
            if abs(word['center'][1]-prior['center'][1])>1.5*max(ha,hb):continue
            points=np.linspace(word['center'],prior['center'],max(2,round(np.linalg.norm(np.array(word['center'])-prior['center']))+1)).astype(int)
            if np.any(wallmask[np.clip(points[:,1],0,wallmask.shape[0]-1),np.clip(points[:,0],0,wallmask.shape[1]-1)]):continue
            match=prior;break
        if match is None:merged.append({**word,'merged_readings':word.get('merged_readings',[word['text']])});continue
        a,b=word['bounds'],match['bounds'];bounds=[min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])]
        match.update(bounds=bounds,center=[(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2],confidence=max(word['confidence'],match['confidence']))
        match['source_label_boxes']=match.get('source_label_boxes',[b])+word.get('source_label_boxes',[a])
        if len(compact)>len(re.sub(r'\s','',match['text'])):match['text']=word['text']
        match['merged_readings'].append(word['text'])
    return join_split_room_aliases(merged,wallmask,known_fragments=True)

def structural_walls(rgb,gray,footprint,params):
    """Calibrate against solid outer-wall ink, not furniture or label glyphs."""
    ceiling=params.get('structural_wall_gray_max',125)
    neutral=(rgb.max(2).astype(int)-rgb.min(2)<65)&footprint
    bands,mask=wall_bands((gray<ceiling)&neutral,params['minimum_wall_length_px'],params['minimum_wall_thickness_px'])
    threshold=ceiling;median=None;count=0
    if params.get('adapt_structural_wall_tone',False):
        samples=gray[mask & (ndi.distance_transform_edt(footprint)<=18)]
        count=len(samples)
        if count>=100:
            median=float(np.median(samples))
            threshold=min(ceiling,max(params['structural_wall_gray_min'],median+params['structural_wall_tone_margin']))
            if threshold<ceiling:
                source_bands=bands
                bands,mask=wall_bands((gray<threshold)&neutral,params['minimum_wall_length_px'],params['minimum_wall_thickness_px'])
                # Dark-core extraction may narrow a real wall by a pixel or two.
                # Do not then misclassify that surviving wall as a thin door leaf.
                for band in bands:
                    axis=0 if band['axis']=='h' else 1;perp=1-axis
                    matches=[old for old in source_bands if old['axis']==band['axis']
                             and abs(old['from'][perp]-band['from'][perp])<=old['thicknessPixels']/2
                             and min(old['to'][axis],band['to'][axis])-max(old['from'][axis],band['from'][axis])>=.8*(band['to'][axis]-band['from'][axis])]
                    band['darkCoreThicknessPixels']=band['thicknessPixels']
                    band['thicknessPixels']=max([old['thicknessPixels'] for old in matches]+[band['thicknessPixels']])
    return bands,mask,{'gray_threshold':threshold,'boundary_ink_median':median,'boundary_samples':count,'gray_ceiling':ceiling,'method':'boundary-tone' if params.get('adapt_structural_wall_tone') else 'fixed'}

def recover_partition_bands(rgb,gray,footprint,rooms,labels,bands,axis_scales,params):
    """Recover observed long thin partitions, never invent a room-bisector wall.

    Thin lines and lighter neutral ink can be real non-loadbearing partitions.
    Restrict recovery to a closed-room shared boundary and to runs longer than
    a doorway. This does not change the room topology, scale or envelope.
    """
    if not params.get('recover_thin_room_partitions',False):return []
    closed={'bedroom','bath','dress','utility'};kinds={r['id']:r['kind'] for r in labels}
    allowed=[]
    for i,a in enumerate(rooms):
        for b in rooms[i+1:]:
            if not (kinds[a['id']] in closed or kinds[b['id']] in closed) or 'balcony' in [kinds[a['id']],kinds[b['id']]]:continue
            for axis in [0,1]:
                perp=1-axis;aa=a['bounds'];bb=b['bounds'];lo=max(aa[axis],bb[axis]);hi=min(aa[axis+2],bb[axis+2])
                if (hi-lo)*axis_scales[axis]<.5:continue
                edges=[(aa[perp+2],bb[perp]),(bb[perp+2],aa[perp])]
                x,y=min(edges,key=lambda v:abs(v[0]-v[1]))
                if abs(x-y)*axis_scales[perp]>.4:continue
                allowed.append((axis,(x+y)/2,lo,hi))
    from partition_recovery import partition_ink,observed_strip
    candidates,_=wall_bands(partition_ink(rgb,gray,footprint,params),params['minimum_wall_length_px'],2)
    recovered=[]
    for w in candidates:
        if not observed_strip(w,gray,axis_scales,params):continue
        axis=0 if w['axis']=='h' else 1;perp=1-axis;lo=w['from'][axis];hi=w['to'][axis]
        length_m=(hi-lo)*axis_scales[axis]
        short=length_m<=params.get('partition_recovery_minimum_length_m',1.3)
        # A short thin continuation aligned to an observed long wall is not an
        # isolated swing-leaf glyph. Preserve the observed ink, not the gap.
        continuation=any(old['axis']==w['axis'] and abs(old['from'][perp]-w['from'][perp])*axis_scales[perp]<=.12
            and (old['to'][axis]-old['from'][axis])*axis_scales[axis]>1.3
            and 0<min(abs(old['to'][axis]-lo),abs(old['from'][axis]-hi))*axis_scales[axis]<=.4 for old in bands)
        if short and not (length_m>=.6 and continuation):continue
        if not any(axis==a and abs(w['from'][perp]-f)*axis_scales[perp]<=.5 and (min(hi,h)-max(lo,l))*axis_scales[axis]>=.5 for a,f,l,h in allowed):continue
        # The threshold applies to NEW source ink. A long existing black jamb
        # must not lend its length to a short gray door-frame continuation.
        # Keep the old observed wall, and send short new strokes through the
        # separate, source-validated jamb/tip rules instead of bridging a door.
        from partition_recovery import novel_fragments,effective_bands
        existing=list(effective_bands(bands,axis_scales,params))
        fragments=novel_fragments(w,existing,axis_scales,minimum_m=.01)
        for fragment in fragments:
            start,end=fragment['from'][axis],fragment['to'][axis]
            fragment_m=(end-start)*axis_scales[axis]
            fragment_continuation=any(old['axis']==fragment['axis']
                and abs(old['from'][perp]-fragment['from'][perp])*axis_scales[perp]<=.12
                and (old['to'][axis]-old['from'][axis])*axis_scales[axis]>1.3
                and 0<min(abs(old['to'][axis]-start),abs(old['from'][axis]-end))*axis_scales[axis]<=.4 for old in existing)
            if fragment_m<=params.get('partition_recovery_minimum_length_m',1.3) and not (fragment_m>=.6 and fragment_continuation):continue
            if not observed_strip(fragment,gray,axis_scales,params):continue
            recovered.append({**fragment,'recovery':'neutral-thin-long-closed-room-partition','source_full_strip':{k:w[k] for k in ['from','to','axis','thicknessPixels']},'new_source_length_m':fragment_m})
    return recovered

def room_cells(footprint,wallmask,labels,params):
    """Existing observed-wall rays and open-zone bisectors, without geometry."""
    rooms=infer_rooms(footprint,wallmask,labels,(0,0))
    for i,r in enumerate(rooms if params['partition_room_bounds'] else []):
        for q in rooms[i+1:]:
            a,b=r['bounds'],q['bounds']
            if min(a[2],b[2])<=max(a[0],b[0]) or min(a[3],b[3])<=max(a[1],b[1]):continue
            delta=np.array(q['spawn'])-r['spawn'];axis=int(abs(delta[1])>abs(delta[0]));cut=(q['spawn'][axis]+r['spawn'][axis])/2
            if delta[axis]>0:a[axis+2]=min(a[axis+2],cut);b[axis]=max(b[axis],cut)
            else:b[axis+2]=min(b[axis+2],cut);a[axis]=max(a[axis],cut)
    return rooms

def refresh_room_cells(rooms,labels,footprint,wallmask,wallparts,doors,params,polygon,area_scale):
    """Accepted source walls delimit cells; door closures are semantic only."""
    config=params.get('refresh_room_cells',{})
    if not config.get('enabled'):return rooms,wallmask,{'enabled':False}
    size=(wallmask.shape[1],wallmask.shape[0]);ink=Image.new('L',size,0);draw=ImageDraw.Draw(ink)
    recovered=[w for w in wallparts if w.get('recovery')]
    for wall in recovered:
        draw.line([tuple(wall['from']),tuple(wall['to'])],fill=255,width=max(1,round(wall['thicknessPixels'])))
    physical=wallmask|((np.asarray(ink)>0)&footprint)
    closures=Image.new('L',size,0);draw=ImageDraw.Draw(closures)
    for door in doors:
        draw.line([tuple(door['from']),tuple(door['to'])],fill=255,width=config['door_closure_width_pixels'])
    semantic=physical|((np.asarray(closures)>0)&footprint)
    after=room_cells(footprint,semantic,labels,params)
    if area_scale:
        from auto_area_scale import fit_room_bounds
        fit_room_bounds(after,footprint,polygon)
    ids=[r['id'] for r in rooms];after_ids=[r['id'] for r in after]
    swallowed=[{'room_id':r['id'],'button_name':r['name']} for r in labels if semantic[round(r['position'][1]),round(r['position'][0])]]
    accepted=ids==after_ids and not swallowed
    before={r['id']:r for r in rooms}
    audit={'enabled':True,'settings':config,'accepted':accepted,'room_ids_preserved':ids==after_ids,
        'labels_on_semantic_barrier':swallowed,'recovered_source_walls':recovered,'source_door_closures':doors,
        'new_physical_mask_pixels':int((physical&~wallmask).sum()),'semantic_only_closure_pixels':int((semantic&~physical).sum()),
        'physical_mask_sha256':hashlib.sha256(physical.tobytes()).hexdigest(),'semantic_mask_sha256':hashlib.sha256(semantic.tobytes()).hexdigest(),
        'physical_geometry_changed':False,'door_closures_in_physical_mask':False,
        'changes':[{'room_id':r['id'],'button_name':r['name'],'before':before[r['id']]['bounds'],'after':r['bounds']} for r in after if r['id'] in before and r['bounds']!=before[r['id']]['bounds']],
        'status':'accepted' if accepted else 'held-original-room-cells-label-identity-conflict'}
    return (after if accepted else rooms),physical,audit

def pixel_topology(rgb,gray,footprint,ocr,params,diagnostics=None,label_source_boxes=False):
    words=[word_record(w) for w in ocr['words']];labels=[];counts={}
    # Mid-tone countertop/cabinet fills are not structural wall ink. Their
    # connected rectangles used to become several full-height wall strips.
    # Keep the boundary/window detector's separate threshold unchanged.
    bands,wallmask,ink=structural_walls(rgb,gray,footprint,params)
    if diagnostics is not None:diagnostics.update(ink)
    if params.get('merge_multiline_room_labels',False):words=merge_room_words(words,wallmask)
    for w in words:
        x,y=w['center'];kind=room_kind(w['text'],params['fuzzy_room_labels'])
        if not kind or not footprint[int(y),int(x)]:continue
        counts[kind]=counts.get(kind,0)+1;rid=kind+str(counts[kind])
        labels.append({'id':rid,'room_id':rid,'name':w['text'],'position':[x,y],'kind':kind,'ocrConfidence':w['confidence'],'mergedReadings':w.get('merged_readings',[w['text']])})
        if label_source_boxes:labels[-1]['sourceLabelBoxes']=w.get('source_label_boxes',[w['bounds']])
        if w.get('source_fragment_readings'):
            labels[-1].update(sourceFragmentReadings=w['source_fragment_readings'],sourceLabelMergeEvidence=w['merge_evidence'])
    if not labels:raise ValueError('No recognizable room labels')
    from room_names import normalize_room_names
    normalize_room_names(labels)
    # Keep observed solid strips; no invented partitions between open-room labels.
    rooms=room_cells(footprint,wallmask,labels,params)
    # Open zones can overlap after independent rays. Split only their overlapping
    # rectangles at seed bisectors; this does NOT create a physical partition.
    return labels,rooms,bands,wallmask


def topology_document(plan,ocr,rgb,footprint,poly,region,labels,rooms,wallmask):
    """Retain the same unscaled observations used by geometry, before conversion."""
    from auto_video_sequence import pixel_adjacency
    adjacency=pixel_adjacency(footprint,wallmask,labels)
    return {'source_plan_sha256':sha(plan),'source_ocr_sha256':hashlib.sha256(json.dumps(ocr,sort_keys=True).encode()).hexdigest(),
      'footprintPixels':poly,'region_selection':region,'image_size':[rgb.shape[1],rgb.shape[0]],'labels':labels,'rooms':rooms,
      'adjacency':adjacency,'metric_scale':None,'reference_home_read':False,'status':'unscaled-topology-needs-review'}


def extract_topology(plan,ocr,rules):
    """Evidence-only path; missing dimensions cannot create a metric home."""
    if ocr['plan_sha256']!=sha(plan):raise ValueError('OCR provenance mismatch')
    rgb=np.asarray(Image.open(plan).convert('RGB'));gray=np.asarray(Image.open(plan).convert('L'))
    from plan_region import settings_with_observations
    params={**rules['plan'],'region_selection':settings_with_observations(rules['plan']['region_selection'],ocr)}
    footprint,poly,region=plan_component(rgb,params,ocr['words'])
    labels,rooms,bands,wallmask=pixel_topology(rgb,gray,footprint,ocr,rules['plan'])
    return topology_document(plan,ocr,rgb,footprint,poly,region,labels,rooms,wallmask)


def retained_scale_audit(retained):
    """Scale kept from an already published home of the same plan (a rebuild
    that replaces it). Not a new measurement; recorded as such."""
    axes=[float(v) for v in retained['meters_per_pixel_axes']]
    if len(axes)!=2 or any(not .005<v<.06 for v in axes):raise ValueError('Invalid retained scale')
    scale={'metersPerPixel':axes[0],'text':None,'pixelFrom':None,'pixelTo':None}
    return scale,{'meters_per_pixel_axes':axes,'axis_verified':[False,False],'axis_methods':['retained-published-home']*2,
                  'status':'retained','method':'retained-published-home','retained_from':{k:retained[k] for k in retained if k not in ('meters_per_pixel_axes','scale_estimation','sources')},
                  'scale_estimation':retained.get('scale_estimation'),'retained_sources':retained.get('sources')}

def generate(plan,ocr,meta,output,rules=None,partition_classifier=None,retained_scale=None,label_source_boxes=False):
    rules=rules or json.loads((Path(__file__).resolve().parents[1]/'configs/automation/default-rules.json').read_text())
    from plan_region import settings_with_observations
    params={**rules['plan'],'region_selection':settings_with_observations(rules['plan']['region_selection'],ocr)};timings=[];begin=time.monotonic()
    rgb=np.asarray(Image.open(plan).convert('RGB'));gray=np.asarray(Image.open(plan).convert('L'))
    if ocr['plan_sha256']!=sha(plan):raise ValueError('OCR provenance mismatch')
    try:
        if retained_scale and (retained_scale.get('scale_estimation') or {}).get('method')=='exclusive-area':
            # Same outline step as the area-scaled published home, same scale.
            from auto_area_scale import area_footprint
            _,_,_,region,_,poly,footprint,_,_=area_footprint(rgb,ocr,Path(__file__).resolve().parents[1]/rules['area_scale_activation'],output.parent/(output.name+'-footprint'))
            scale,scale_audit=retained_scale_audit(retained_scale)
        else:
            footprint,poly,region=plan_component(rgb,params,ocr['words'])
            if retained_scale:scale,scale_audit=retained_scale_audit(retained_scale)
            else:scale,scale_audit=infer_scale(gray,[word_record(w) for w in ocr['words']],poly,params)
    except ValueError:
        if retained_scale:raise
        if not rules.get('area_scale_activation'):raise
        from auto_area_scale import infer as infer_area
        scale,scale_audit,footprint,poly,region=infer_area(plan,rgb,ocr,meta,Path(__file__).resolve().parents[1]/rules['area_scale_activation'],output.parent/(output.name+'-footprint'))
    if rules.get('footprint_excess',{}).get('enabled'):
        from footprint_excess import inspect
        from plan_region import local_words
        x0,y0,x1,y1=region['box']
        excess=inspect(rgb[y0:y1,x0:x1],footprint[y0:y1,x0:x1],local_words(ocr['words'],region['box']),rules['footprint_excess'])[0]
        scale_audit['excess']=excess
        if not excess['accepted']:raise ValueError('공용부 섞임: '+json.dumps(excess,ensure_ascii=False))
    from orthogonal_footprint import simplify as simplify_footprint
    # A reduced contour must also satisfy the existing viewer's 1cm edge gate.
    # Convert that fixed metric limit through each estimated axis; do not loosen
    # the validation threshold or change already-valid short source contours.
    minimum_edges=[.010001/v for v in scale_audit['meters_per_pixel_axes']]
    poly,footprint_simplification=simplify_footprint(poly,params.get('footprint_vertex_limit',128),params.get('footprint_simplification_maximum_error',.005),minimum_edges)
    coords=np.array(poly);origin=coords.min(0)
    timings.append({'stage':'plan-footprint','wall_seconds':time.monotonic()-begin});begin=time.monotonic()
    m=scale['metersPerPixel'];axis_scales=np.array(scale_audit['meters_per_pixel_axes'])
    timings.append({'stage':'metric-scale-proposal','wall_seconds':time.monotonic()-begin});begin=time.monotonic()
    wall_ink={};labels,rooms,bands,wallmask=pixel_topology(rgb,gray,footprint,ocr,params,wall_ink,label_source_boxes)
    # A retained area-based scale keeps the same area-based room fitting.
    area_fit=scale_audit.get('method')=='exclusive-area' or (scale_audit.get('method')=='retained-published-home' and (scale_audit.get('scale_estimation') or {}).get('method')=='exclusive-area')
    if area_fit:
        from auto_area_scale import fit_room_bounds
        fit_room_bounds(rooms,footprint,poly)
    bands += recover_partition_bands(rgb,gray,footprint,rooms,labels,bands,axis_scales,params)
    from partition_recovery import recover_door_side_bands
    short_partitions,short_partition_audit=recover_door_side_bands(rgb,gray,footprint,rooms,labels,bands,axis_scales,params)
    bands += short_partitions
    from partition_recovery import recover_core_tips
    core_tips=[]
    if params.get('core_endpoint_recovery',{}).get('enabled'):
        broad_bands,_,_=structural_walls(rgb,gray,footprint,{**params,'adapt_structural_wall_tone':False})
        core_tips=recover_core_tips(bands,broad_bands,axis_scales,params)
        bands+=core_tips
    observed_partition_audit={'enabled':False}
    observed_settings=params.get('observed_partition_recovery',{})
    if observed_settings.get('enabled'):
        from partition_recovery import novel_fragments,effective_bands,paired_source_jambs
        candidate_params={**params,'partition_ink':observed_settings['ink'],
            'door_side_partition_recovery':{**params['door_side_partition_recovery'],'line_distance_m':observed_settings['boundary_search_distance_m']}}
        long=recover_partition_bands(rgb,gray,footprint,rooms,labels,bands,axis_scales,candidate_params)
        short,proposal_audit=recover_door_side_bands(rgb,gray,footprint,rooms,labels,bands+long,axis_scales,candidate_params)
        existing=list(effective_bands(bands,axis_scales,params))
        candidates=[w for w in long+short if novel_fragments(w,existing,axis_scales)]
        boundary_support_audit=[]
        support_settings=observed_settings.get('shared_boundary_support',{})
        if support_settings.get('enabled'):
            from partition_recovery import shared_boundary_supported_candidates
            candidates,boundary_support_audit=shared_boundary_supported_candidates(candidates,rooms,labels,axis_scales,support_settings)
        approved,pair_audit=paired_source_jambs(candidates,existing,axis_scales,observed_settings.get('paired_jambs',{}))
        from partition_recovery import paired_cap_extents
        source_extents,extent_audit=paired_cap_extents(pair_audit,rgb,gray,footprint,axis_scales,params)
        unclassified=[w for w in candidates if w not in approved];classification=None
        if partition_classifier is not None:
            classified,classification=partition_classifier(unclassified,region['box']);approved+=classified
        added=[]
        for stroke in approved:
            if stroke not in candidates:raise ValueError('Partition classifier changed source geometry')
            observed=next((extended for original,extended in source_extents if original==stroke),stroke)
            for fragment in novel_fragments(observed,existing+added,axis_scales):
                fragment['recovery']='source-observed-validated-partition';added.append(fragment)
        bands+=added
        observed_partition_audit={'enabled':True,'candidates':candidates,'approved_strokes':approved,'added':added,
            'classification':classification,'shared_boundary_support':boundary_support_audit,'paired_jambs':pair_audit,'source_extent_audit':extent_audit,'model_available':partition_classifier is not None,
            'unclassified_action':'retain original walls; no unverified gray geometry','settings':observed_settings,'proposal_audit':proposal_audit}
    from source_doors import detect as detect_source_doors,cut_observed_doors
    source_doors,source_door_audit=detect_source_doors(rgb,gray,footprint,rooms,labels,bands,axis_scales,params)
    for pair in observed_partition_audit.get('paired_jambs',[]):
        left,right=pair['strokes'];axis=0 if left['axis']=='h' else 1;perp=1-axis
        a=list(left['to']);b=list(right['from']);a[perp]=b[perp]=(a[perp]+b[perp])/2
        source_doors.append({'from':a,'to':b,'axis':axis,'kind':'observed-paired-jamb-gap','width_m':pair['gap_m'],
            'connects':left['boundary_rooms'],'source_strokes':[left,right],'arc_observed':False})
    dark_ink=(gray<125)&(rgb.max(2).astype(int)-rgb.min(2)<65)
    def point(p):return [round((float(p[i])-origin[i])*axis_scales[i],7) for i in range(2)]
    def bounds(b):return point(b[:2])+point(b[2:])
    timings.append({'stage':'room-and-wall-proposals','wall_seconds':time.monotonic()-begin});begin=time.monotonic()
    fp=[point(p) for p in poly];windows=[];wallparts=[]
    # Fill structural boundary runs, preserving lighter framed gaps as proposals.
    for edge,(a,b) in enumerate(zip(poly,poly[1:]+poly[:1])):
        a=np.array(a);b=np.array(b);axis=0 if a[1]==b[1] else 1;fixed=1-axis
        lower,upper=sorted([int(a[axis]),int(b[axis])]);c=int(a[fixed]);support=[]
        for t in range(lower,upper):
            xx,yy=(t,c) if axis==0 else (c,t)
            boundary_patch=dark_ink[max(0,yy-10):yy+11,max(0,xx-10):xx+11]
            support.append(float(boundary_patch.mean())>.25)
        solid=ndi.binary_closing(np.array(support),structure=np.ones(5));solid[:5]=True;solid[-5:]=True
        for lo,hi in intervals(~solid):
            if (hi-lo)*axis_scales[axis]<.45:solid[lo:hi]=True;continue
            u=a.copy();v=a.copy();u[axis]=lower+lo;v[axis]=lower+hi
            windows.append({'id':f'auto-window-{edge}-{lo}','from':u.tolist(),'to':v.tolist(),'axis':axis,'needs_review':True})
        for lo,hi in intervals(solid):
            if hi-lo<3:continue
            u=a.copy();v=a.copy();u[axis]=lower+lo;v[axis]=lower+hi;wallparts.append({'from':u.tolist(),'to':v.tolist(),'outer':True})
    # Outer envelope already owns these walls. Avoid duplicated strips around it.
    boundary_distance=ndi.distance_transform_edt(footprint);thin_short_proposals=[]
    for w in bands:
        mid=(np.array(w['from'])+w['to'])/2
        if boundary_distance[round(mid[1]),round(mid[0])]<18:continue
        if not w.get('recovery') and params['omit_short_thin_strips'] and w['thicknessPixels']<=params['short_strip_max_thickness_px'] and params['short_strip_min_m']<=float(np.linalg.norm((np.array(w['to'])-w['from'])*axis_scales))<=params['short_strip_max_m']:
            thin_short_proposals.append({**w,'status':'needs_review','reason':'Thin short strip: possible door leaf or furniture edge, omitted from solid wall draft.'});continue
        wallparts.append(w)
    boundary_recovered=[]
    if params.get('boundary_overlap_recovery',{}).get('enabled'):
        from partition_recovery import effective_bands,boundary_fragments
        # The envelope owns its actual collinear span, not all nearby walls.
        # Window spans also belong to the envelope and must remain openings.
        owned_windows=[{**w,'outer':True} for w in windows]
        for w in effective_bands(bands,axis_scales,params):
            mid=(np.array(w['from'])+w['to'])/2
            if boundary_distance[round(mid[1]),round(mid[0])]>=18:continue
            fragments=boundary_fragments(w,wallparts+owned_windows,axis_scales,params['boundary_overlap_recovery']['minimum_length_m'])
            wallparts+=fragments;boundary_recovered+=fragments
    wallparts=cut_observed_doors(wallparts,source_doors,axis_scales)
    rooms,wallmask,cell_audit=refresh_room_cells(rooms,labels,footprint,wallmask,wallparts,source_doors,params,poly,area_fit)
    walls=[{'id':f'auto-wall-{i}','from':point(w['from']),'to':point(w['to']),'thickness':.16 if not w.get('outer') else .22,'height':2.4} for i,w in enumerate(wallparts)]
    converted=[]
    for r in rooms:
        label=next(l for l in labels if l['id']==r['id']);converted.append({'id':r['id'],'name':r['name'],'bounds':bounds(r['bounds']),'spawn':point(r['spawn']),'color':'#ded8cb','evidence':'원본 도면 OCR + 벽선 자동 초안 · 확인 필요','autoKind':label['kind']})
    home={'schemaVersion':1,'id':meta['id'],'kind':'floorplan','title':meta['title'],'description':'원본 도면·영상만으로 생성한 비교용 초안. 방 이름·벽·창·예시 가구·영상 배정은 확인 필요이며 실측 복원이 아닙니다.','units':'meters','floor':{'minX':min(p[0] for p in fp),'maxX':max(p[0] for p in fp),'minZ':min(p[1] for p in fp),'maxZ':max(p[1] for p in fp),'y':0,'footprint':fp},'eyeHeight':1.6,'start':{'x':converted[0]['spawn'][0],'z':converted[0]['spawn'][1],'yaw':0},'rooms':converted,'walls':walls,'openings':[],'exclusions':[],'sources':{'video':'https://www.youtube.com/watch?v='+meta['videos'][0]['youtubeId'],'floorplan':meta.get('plan_url')},'alignment':{'status':'unverified','notes':'자동 생성 초안; 영상 카메라 정합 미검증.'},'scaleEstimation':{'status':'estimated','confidence':'low','metersPerPixel':m,'metersPerPixelAxes':axis_scales.tolist(),'axesVerified':scale_audit['axis_verified'],'axisMethods':scale_audit['axis_methods'],'referenceLengthMeters':int(scale['text'])/1000 if scale['text'] is not None else None,'referencePixels':scale['pixelTo']-scale['pixelFrom'] if scale['pixelTo'] is not None else None,'evidence':'인쇄 치수와 가는 치수선 자동 검출. 두 축은 별도 추정하며 미관측 축은 다른 축을 가정해 사용합니다. 실측 아님.','assumptions':['미터 축척 추정; 현장 실측 없음.']},'splat':None,'metrics':{'gpuSeconds':None,'manualMinutes':None,'costAmount':None,'currency':None},'uncertainties':['자동 초안: 벽·창·방 종류와 축척 모두 확인 필요.','가구는 일반 규칙 예시이며 실제 배치가 아님.','두 영상의 동일 세대·반전 여부 미확인.','실내 사진 정합 없음. 창밖 후보는 별도 검증 후 비교하며 미승격 면은 예시 풍경.'],'automation':{'status':'needs_review','method':'image-cv-ocr-rules','manualCoordinatePairs':0,'sourcePlanSha256':sha(plan)}}
    if scale_audit.get('method')=='retained-published-home':
        # Same plan, same scale: keep the published estimate record verbatim.
        kept=dict(scale_audit['scale_estimation'] or {})
        if kept.get('metersPerPixelAxes')!=scale_audit['meters_per_pixel_axes']:raise ValueError('Retained scale record differs from retained axes')
        kept['retainedFrom']=scale_audit['retained_from']
        kept['evidence']=(kept.get('evidence','')+' 같은 도면의 이전 공개본 축척을 그대로 씀.').strip()
        home['scaleEstimation']=kept
        # The published area-based notices travel with the retained area scale
        # (same text as a fresh exclusive-area build), so a rebuild never drops them.
        if kept.get('method')=='exclusive-area':
            from auto_area_scale import NOTICE
            home['description']+=' '+NOTICE;home['uncertainties'].append(NOTICE)
            if kept.get('areaSource')=='public-complex-information':
                source=(scale_audit.get('retained_sources') or {}).get('exclusiveArea')
                if not source:raise ValueError('Retained public area input needs the published sources.exclusiveArea')
                home['sources']['exclusiveArea']=source
                home['uncertainties'].append('도면 대신 공개 단지 정보의 전용면적을 입력해 크기를 추정했습니다. 현장 실측이 아닙니다.')
    for i,door in enumerate(source_doors):
        home['openings'].append({'id':f'source-door-{i+1}','kind':'doorway','from':point(door['from']),'to':point(door['to']),'connects':door['connects'],'evidence':'원본 도면 문 표시 자동 검출: '+door['kind']+'; 실측 아님.'})
    if scale_audit.get('method')=='exclusive-area':
        home['scaleEstimation'].update(method='exclusive-area',exclusiveAreaM2=scale_audit['area']['area_m2'],referenceLengthMeters=None,referencePixels=None,evidence=scale_audit['notice'],assumptions=['고정 면적 보정계수로 두 축 추정. 실제 치수 및 민간 팸플릿 일반성 미검증.'])
        home['description']+=' '+scale_audit['notice'];home['uncertainties'].append(scale_audit['notice'])
        if scale_audit['area'].get('input_preparation_only'):
            observation=scale_audit['area']['observations'][0]
            note='도면 대신 공개 단지 정보의 전용면적을 입력해 크기를 추정했습니다. 현장 실측이 아닙니다.'
            home['sources']['exclusiveArea']=observation['source_url']
            home['scaleEstimation'].update(areaSource='public-complex-information',evidence=note)
            home['uncertainties'].append(note)
    fixtures=[];non_glazed=[]
    for w in windows:
        middle=(np.array(w['from'])+w['to'])/2
        nearest=min(labels,key=lambda r:np.linalg.norm(np.array(r['position'])-middle))
        if params['exclude_entry_service_glazing'] and nearest['kind'] in {'entry','utility'}:
            non_glazed.append({**w,'nearestRoom':nearest['id'],'reason':'Entry/service boundary gap is not assumed to be glazing; needs_review.'})
            home['walls'].append({'id':'opaque-'+w['id'],'from':point(w['from']),'to':point(w['to']),'thickness':.16,'height':2.4})
            continue
        if params['close_window_backing']:
            # The viewer cuts the visible glazing from this full-height wall,
            # retaining its sill/lintel and the physical ground-plane barrier.
            home['walls'].append({'id':'backing-'+w['id'],'from':point(w['from']),'to':point(w['to']),'thickness':.16,'height':2.4})
        a,b=np.array(point(w['from'])),np.array(point(w['to']));mid=(a+b)/2;length=float(np.linalg.norm(b-a));inward=np.array([0.,0.]);axis=w['axis'];fixed=1-axis
        # Move the frame volume inside the footprint, preserving detected span.
        probe=np.array(w['from'],float)*.5+np.array(w['to'],float)*.5;probe[fixed]+=5
        sign=1 if 0<=int(probe[1])<footprint.shape[0] and 0<=int(probe[0])<footprint.shape[1] and footprint[int(probe[1]),int(probe[0])] else -1
        mid[fixed]+=sign*.06
        fixtures.append({'id':w['id'],'type':'window','position':[float(mid[0]),1.45,float(mid[1])],'size':[max(.1,length-.08),1.6,.08],'rotationY':(0 if sign==1 else float(np.pi)) if axis==0 else float(sign*np.pi/2),'collision':False,'confidence':'low','evidence':'외곽 벽선 사이 밝은 구간 자동 검출. 창 여부·높이 확인 필요.','material':{'color':'#c9d9df','roughness':.4,'metalness':0}})
    if fixtures:
        home['meshInterior']={'schemaVersion':1,'status':'automatic-draft','metricVerified':False,'description':'자동 창 위치 초안. 높이와 재질은 예시.','evidenceUrl':'./evidence/'+meta['id']+'/index.json','roomIds':[r['id'] for r in converted],'surfaces':{'floor':{'color':'#c9b898','roughness':.8,'metalness':0},'wall':{'color':'#eeeae0','roughness':.9,'metalness':0}},'fixtures':fixtures};home['obstacles']=[]
    timings.append({'stage':'openings-windows-and-assembly','wall_seconds':time.monotonic()-begin})
    audit={'source_plan_sha256':sha(plan),'footprint_simplification':footprint_simplification,'originPixel':origin.tolist(),'footprintPixels':poly,'region_selection':region,'rooms':rooms,'labels':labels,'windows':windows,'wall_proposals':bands,'solid_wall_parts':wallparts,'wall_ink':wall_ink,'non_glazed_boundary_proposals':non_glazed,'scale':scale_audit,'thin_short_strip_proposals':thin_short_proposals,'manual_coordinate_pairs':0,'status':'needs_review','parameters':params,'timings':timings}
    audit['door_side_partition_recovery']=short_partition_audit
    audit['observed_partition_recovery']=observed_partition_audit
    audit['source_door_symbols']=source_door_audit
    audit['core_endpoint_recovery']={'settings':params.get('core_endpoint_recovery',{}),'added':core_tips}
    audit['boundary_overlap_recovery']={'settings':params.get('boundary_overlap_recovery',{}),'added':boundary_recovered}
    audit['room_cell_refresh']=cell_audit
    output.mkdir(parents=True,exist_ok=False);dump(output/'home.json',home);dump(output/'plan-audit.json',audit)
    dump(output/'topology.json',topology_document(plan,ocr,rgb,footprint,poly,region,labels,rooms,wallmask))
    overlay=Image.fromarray(rgb);d=ImageDraw.Draw(overlay)
    for w in wallparts:d.line([tuple(w['from']),tuple(w['to'])],fill='magenta',width=3)
    for w in windows:d.line([tuple(w['from']),tuple(w['to'])],fill='blue',width=5)
    for r in rooms:d.rectangle(r['bounds'],outline='green',width=2)
    overlay.save(output/'private-overlay.jpg',quality=90)
    return home,audit
