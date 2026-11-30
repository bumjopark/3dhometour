"""Select the main orthogonal 2D plan, keeping source pixel coordinates.

Connected components propose regions. Long horizontal/vertical wall strokes and
room-label support rank them, rather than page area or any printed dimensions.
The small analysis raster never replaces the full-resolution selected crop.
"""
import re,unicodedata
import cv2
import numpy as np
from scipy import ndimage as ndi
from source_background import page_background

ROOM = re.compile(r'(?:거실|침실|안방|주방|식당|욕실|드레스룸|드레스실|현관|발코니|다용도실|다용도공간|다목적실|다목적공간|실외기실|실외기공간|알파룸|알파공간|부부욕실|공용욕실|실외기)+')

def settings_with_observations(settings,ocr):
    result=dict(settings)
    for source,key in [('figure_variant_review','source_variant_observations'),('printed_figure_headings','source_printed_headings')]:
        evidence=ocr.get(source)
        if evidence:
            if evidence['source_plan_sha256']!=ocr['plan_sha256']:raise ValueError('Variant evidence source mismatch')
            result[key]=evidence
    return result

def validate_expanded_resolution(box,evidence):
    # This policy concerns a SMALLER expanded alternative on a mixed sheet,
    # not a new minimum for every existing single-diagram input.
    competing_basic=any(v['variant']=='basic' and v['confidence']>=evidence['minimum_confidence'] for v in evidence['observations'])
    native_long=max(box[2]-box[0],box[3]-box[1])
    if competing_basic and native_long<evidence['minimum_expanded_long_side_pixels']:
        raise ValueError('Expanded source figure too small: '+str(native_long)+'px; minimum '+str(evidence['minimum_expanded_long_side_pixels'])+'px; do not silently use basic variant')

def variant_kind(text):
 text=re.sub(r'\s','',unicodedata.normalize('NFKC',str(text))).strip(':：[]')
 if re.search('비확장|미확장',text):return 'basic'
 # A leading main heading keeps its meaning when a paid-package note follows.
 # The inverse caption 기본제공옵션(확장형) remains an OPTION inset.
 if re.fullmatch(r'(?:확장기본형|확장형)(?:\([^()]*\))?',text):return 'expanded'
 if re.fullmatch(r'발코니확장\+(?:추가)?선택품목',text):return 'expanded'
 if re.search('옵션|선택형|선형|선택품목|유상',text):return 'option'
 if re.search('확장기본형|확장형',text):return 'expanded'
 if '기본형' in text and '확장' not in text:return 'basic'
 return None

def prune_thin_callouts(rgb,mask,details=None,stroke_settings=None):
    """Remove small coloured callout discs joined outside solid walls by thin ink.

    Broad balcony/service projections have broad source-pixel attachments and
    are retained. Filled holes between two leaders must not turn their white
    background into an apparently broad attachment.
    """
    gray=rgb.mean(2);chroma=rgb.max(2).astype(int)-rgb.min(2)
    ink=((gray<135)&(chroma<65)).astype('uint8')
    occupied=(gray<242)&((chroma<65)|(rgb.min(2)>80))
    length=max(12,round(min(mask.shape)*.08))
    coarse=(cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((3,length),np.uint8))|
            cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,3),np.uint8))).astype(bool)
    if not coarse.any():return mask
    distance=cv2.distanceTransform(ink,cv2.DIST_L2,5)
    thickness=max(3,round(float(np.percentile(distance[coarse],85))*1.3))
    walls=(cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((thickness,length),np.uint8))|
           cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,thickness),np.uint8))).astype(bool)
    ys,xs=np.where(walls)
    if not len(xs):return mask
    bounds=[int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)]
    result=mask.copy();observations=[]
    for axis,edge,sign in [(1,bounds[0],-1),(1,bounds[2],1),(0,bounds[1],-1),(0,bounds[3],1)]:
        coords=np.indices(mask.shape)[axis];outside=mask&(coords<edge if sign<0 else coords>=edge)
        n,labels,stats,_=cv2.connectedComponentsWithStats(outside.astype('uint8'),8)
        for i in range(1,n):
            branch=labels==i;x,y,w,h,area=map(int,stats[i]);extent=w if axis==1 else h
            detached=not (branch[:,edge-1 if sign<0 else edge].any() if axis==1 else branch[edge-1 if sign<0 else edge,:].any())
            if area>mask.sum()*.02 or (extent<thickness*1.5 and not detached):continue
            cut=max(0,min(mask.shape[axis]-1,edge+sign*max(2,thickness//2)))
            neck=int(((occupied&branch)[:,cut] if axis==1 else (occupied&branch)[cut,:]).sum())
            coloured=((chroma>65)&branch).astype('uint8');cn,_,cs,_=cv2.connectedComponentsWithStats(coloured,8)
            discs=[s.tolist() for s in cs[1:] if s[4]>=12 and min(s[2:4])>=6 and max(s[2:4])<=thickness*4 and .5<=s[2]/max(1,s[3])<=2 and s[4]/(s[2]*s[3])>=.3]
            remove=bool(discs and (0<neck<=thickness or detached))
            observations.append({'axis':axis,'edge':edge,'sign':sign,'area':area,'extent':extent,'source_neck_pixels':neck,'disc_count':len(discs),'detached':detached,'removed':remove})
            if remove:result[branch]=False
    # Local concavities can contain a neutral door leaf/arc even though they
    # lie inside the global wall bounding box. Opening proposes small lobes;
    # source wall support vetoes deleting actual structural projections.
    stroke_observations=[]
    if stroke_settings and stroke_settings.get('enabled'):
        cfg=stroke_settings
        kernel=max(3,round(thickness*cfg['opening_wall_factor']))|1
        opened=cv2.morphologyEx(result.astype('uint8'),cv2.MORPH_OPEN,np.ones((kernel,kernel),np.uint8)).astype(bool)
        n,labels,stats,_=cv2.connectedComponentsWithStats((result&~opened).astype('uint8'),8)
        for i in range(1,n):
            branch=labels==i;x,y,w,h,area=map(int,stats[i])
            colour=float((chroma[branch]>65).mean())
            wall_pixels=int((walls&branch).sum())
            stroke_radius=float(distance[branch].max())
            remove=bool(area<=mask.sum()*cfg['maximum_area_fraction']
                and max(w,h)<=thickness*cfg['maximum_extent_wall_factor']
                and colour<=cfg['maximum_chromatic_fraction']
                and wall_pixels==0 and stroke_radius<=thickness*cfg['maximum_source_radius_factor'])
            stroke_observations.append({'box':[x,y,x+w,y+h],'area':area,'wall_pixels':wall_pixels,
                'maximum_source_radius':stroke_radius,'chromatic_fraction':colour,'removed':remove})
            if remove:result[branch]=False
    if details is not None:details.update(wall_thickness=thickness,wall_bounds=bounds,candidates=observations,
        local_strokes=stroke_observations,removed_pixels=int((mask&~result).sum()))
    return result

def enclosed_footprint(rgb, settings):
    """Fill the outer envelope without discarding short row runs/protrusions.

    All enclosed balconies/service rooms are included. Thin dimension leaders
    are removed before hole filling. No metric labels or house coordinates.
    """
    gray=rgb.mean(2);chroma=rgb.max(2).astype(int)-rgb.min(2)
    occupied=((gray<242)&((chroma<65)|(rgb.min(2)>80))&~page_background(rgb,settings)).astype('uint8')
    opened=cv2.morphologyEx(occupied,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    closed=cv2.morphologyEx(opened,cv2.MORPH_CLOSE,np.ones((7,7),np.uint8))
    n,labels,stats,_=cv2.connectedComponentsWithStats(closed,8)
    candidates=[i for i in range(1,n) if min(stats[i,2:4])>40]
    if not candidates:raise ValueError('No enclosed plan component')
    chosen=max(candidates,key=lambda i:stats[i,cv2.CC_STAT_AREA])
    component=labels==chosen
    distance=cv2.distanceTransform((~component).astype('uint8'),cv2.DIST_L2,5)
    # A coloured callout can cut through a balcony. Retain nearby substantial
    # components inside the already selected plan region, with one shared rule.
    for i in candidates:
        if (stats[i,cv2.CC_STAT_AREA]>=stats[chosen,cv2.CC_STAT_AREA]*settings['minimum_adjacent_area_fraction']
            and distance[labels==i].min()<=min(rgb.shape[:2])*settings['maximum_component_gap_fraction']):
            component|=labels==i
    gap=max(7,round(min(rgb.shape[:2])*settings['maximum_component_gap_fraction']))
    component=cv2.morphologyEx(component.astype('uint8'),cv2.MORPH_CLOSE,np.ones((gap,gap),np.uint8))
    filled=ndi.binary_fill_holes(component).astype('uint8')
    # Unlike 20px row-run rejection, a small spatial opening cannot delete a
    # broad band merely because its stepped outline varies from row to row.
    opening=max(3,round(min(rgb.shape[:2])*settings['outline_opening_fraction']))
    filled=cv2.morphologyEx(filled,cv2.MORPH_OPEN,np.ones((opening,opening),np.uint8))
    filled=ndi.binary_fill_holes(filled)
    if settings.get('prune_thin_callouts',False):filled=prune_thin_callouts(rgb,filled,stroke_settings=settings.get('thin_external_strokes'))
    contours,_=cv2.findContours(filled.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    polygon=max(contours,key=cv2.contourArea).reshape(-1,2).tolist()
    return filled,polygon

def detached_option_insets(rgb,mask,words,settings):
    """Identify separate option diagrams, never unsupported missing unit walls.

    A printed option caption, a distinct source-ink component, no overlap with
    the unit, and a visible whitespace gap are all required. Thin leaders do
    not join two diagrams. No house-specific coordinates or area tolerance.
    """
    cfg=settings.get('detached_option_insets',{})
    if not cfg.get('enabled'):return np.zeros_like(mask,dtype=bool),[]
    captions=[w for w in words if re.search(r'옵션|유상|선택품목|선택형',re.sub(r'\s','',w['text'])) and w.get('confidence',0)>=cfg['minimum_caption_confidence']]
    if not captions:return np.zeros_like(mask,dtype=bool),[]
    gray=rgb.mean(2);chroma=rgb.max(2).astype(int)-rgb.min(2)
    occupied=((gray<242)&((chroma<65)|(rgb.min(2)>80))).astype('uint8')
    occupied=cv2.morphologyEx(cv2.morphologyEx(occupied,cv2.MORPH_OPEN,np.ones((3,3),np.uint8)),cv2.MORPH_CLOSE,np.ones((7,7),np.uint8))
    n,labels,stats,_=cv2.connectedComponentsWithStats(occupied,8)
    distance=cv2.distanceTransform((~mask.astype(bool)).astype('uint8'),cv2.DIST_L2,5)
    required_gap=max(cfg['minimum_gap_pixels'],min(mask.shape)*cfg['minimum_gap_fraction'])
    excluded=np.zeros_like(mask,dtype=bool);audit=[]
    for i in range(1,n):
        x,y,w,h,area=map(int,stats[i]);component=labels==i
        if area<cfg['minimum_component_pixels'] or (component&mask.astype(bool)).any():continue
        gap=float(distance[component].min())
        if gap<required_gap:continue
        evidence=[]
        for caption in captions:
            px,py=np.asarray(caption['polygon']).mean(0)
            if x<=px<x+w and y<=py<y+h:evidence.append(caption['text'])
        if not evidence:continue
        excluded|=component;audit.append({'box':[x,y,x+w,y+h],'caption_text':evidence,'source_component_pixels':area,'source_gap_pixels':gap,'required_gap_pixels':required_gap,'overlap_with_unit_pixels':0})
    return excluded,audit

def footprint_completeness(rgb, mask, settings, details=None, words=()):
    """Independent wall evidence, including strokes outside the filled blob.

    Test in the selected image region, NOT only in the selected component.
    Long thick neutral strokes are wall candidates; sparse text and dimension
    lines do not qualify. Outer ray extrema provide boundary-wall evidence.
    """
    gray=rgb.mean(2);chroma=rgb.max(2).astype(int)-rgb.min(2)
    ink=((gray<settings['wall_gray_max'])&(chroma<65)).astype('uint8')
    excluded=[]
    if settings.get('exclude_variant_caption_ink'):
        for word in words:
            text=re.sub(r'\s','',word['text'])
            if len(text)>18 or not re.search('확장형|기본형|비확장|옵션|선택형',text):continue
            if word.get('confidence',0)<.5:continue
            p=np.asarray(word['polygon']);x,y=p.min(0);xx,yy=p.max(0)
            padding=max(4,round((yy-y)*.25))
            a,b,c,d=max(0,int(x)-padding),max(0,int(y)-padding),min(ink.shape[1],int(xx)+padding+1),min(ink.shape[0],int(yy)+padding+1)
            if a<c and b<d:
                ink[b:d,a:c]=0;excluded.append({'text':word['text'],'box':[a,b,c,d]})
    option_mask,option_audit=detached_option_insets(rgb,mask,words,settings)
    ink[option_mask]=0
    length=max(12,round(min(mask.shape)*settings['wall_run_fraction']))
    thickness=settings['minimum_wall_thickness_px']
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((thickness,length),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,thickness),np.uint8))
    walls=(horizontal|vertical).astype(bool);outer=np.zeros_like(walls)
    ys=np.flatnonzero(walls.any(1));xs=np.flatnonzero(walls.any(0))
    if len(ys):
        outer[ys,np.argmax(walls[ys],axis=1)]=True
        outer[ys,walls.shape[1]-1-np.argmax(walls[ys,::-1],axis=1)]=True
    if len(xs):
        outer[np.argmax(walls[:,xs],axis=0),xs]=True
        outer[walls.shape[0]-1-np.argmax(walls[::-1,xs],axis=0),xs]=True
    tolerance=settings['edge_tolerance_px']
    covered=cv2.dilate(mask.astype('uint8'),np.ones((2*tolerance+1,2*tolerance+1),np.uint8)).astype(bool)
    count=int(outer.sum());outside=int((outer&~covered).sum())
    fraction=outside/count if count else 1.
    accepted=count>=settings['minimum_boundary_pixels'] and fraction<=settings['maximum_missing_fraction']
    if details is not None:details.update(walls=walls,outer=outer,outside=outer&~covered)
    result={'boundary_wall_pixels':count,'outside_boundary_pixels':outside,'missing_fraction':fraction,
            'accepted':bool(accepted),'status':'measurable' if accepted else '치수 필요',
            'threshold':settings['maximum_missing_fraction'],'excluded_caption_ink':excluded}
    if option_audit:result['excluded_detached_option_insets']=option_audit
    return result

def local_words(words, box):
    return [{**w,'polygon':(np.asarray(w['polygon'])-box[:2]).tolist()} for w in words]

def save_footprint_evidence(rgb, region, mask, polygon, settings, output, words=(), excess_settings=None):
    """Save rejected evidence too, in native source coordinates, privately."""
    import json
    from pathlib import Path
    from PIL import Image, ImageDraw
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    x,y,xx,yy=region['box'];details={}
    result=footprint_completeness(rgb[y:yy,x:xx],mask,settings,details,local_words(words,region['box']))
    points=np.argwhere(details['outside'])[:,::-1]+[x,y]
    poly=(np.asarray(polygon)+[x,y]).tolist()
    record={'region_selection':region,'polygon':poly,'outside_wall_pixels':points.tolist(),
            'completeness':result,'coordinates':'native full source image pixels','manual_coordinates':0}
    suspect=None
    if excess_settings and excess_settings.get('enabled'):
        from footprint_excess import inspect
        excess,suspect=inspect(rgb[y:yy,x:xx],mask,local_words(words,region['box']),excess_settings)
        record['excess']=excess
    (output/'evidence.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    Image.fromarray((mask*255).astype('uint8')).save(output/'mask.png')
    Image.fromarray((details['outside']*255).astype('uint8')).save(output/'outside-wall.png')
    if suspect is not None:Image.fromarray((suspect*255).astype('uint8')).save(output/'suspected-common-core.png')
    overlay=Image.fromarray(rgb).convert('RGBA');tint=Image.new('RGBA',overlay.size)
    draw=ImageDraw.Draw(tint);draw.polygon([tuple(p) for p in poly],fill=(0,180,70,50),outline=(0,150,45,255))
    for px,py in points:draw.ellipse((int(px)-2,int(py)-2,int(px)+2,int(py)+2),fill=(240,0,40,255))
    if suspect is not None:
        for pair in record['excess']['paired_core_candidates']:
            for symbol in ('lift','stairs'):
                a,b,c,d=pair[symbol]['box'];draw.rectangle((a+x,b+y,c+x,d+y),fill=(255,100,0,110),outline=(240,40,0,255),width=2)
        for item in record['excess']['common_labels']:
            a,b,c,d=item['box'];draw.rectangle((a+x,b+y,c+x,d+y),fill=(255,100,0,110),outline=(240,40,0,255),width=2)
    Image.alpha_composite(overlay,tint).convert('RGB').save(output/'overlay.jpg',quality=94)
    return record

def select_region(rgb, settings, words=(), allow_rejection=False):
    background=page_background(rgb,settings)
    if background.any():
        rgb=rgb.copy();rgb[background]=255
    height,width=rgb.shape[:2];ratio=min(1,settings['analysis_max_side']/max(height,width))
    image=cv2.resize(rgb,(round(width*ratio),round(height*ratio)),interpolation=cv2.INTER_AREA) if ratio<1 else rgb
    gray=image.mean(2);chroma=image.max(2).astype(int)-image.min(2)
    # Neutral walls and light room fills, excluding saturated callout marks.
    occupied=((gray<242)&((chroma<65)|(image.min(2)>80))).astype('uint8')
    occupied=cv2.morphologyEx(occupied,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    occupied=cv2.morphologyEx(occupied,cv2.MORPH_CLOSE,np.ones((7,7),np.uint8))
    count,labels,stats,_=cv2.connectedComponentsWithStats(occupied,8)
    ink=((gray<settings['wall_gray_max'])&(chroma<65)).astype('uint8')
    room_words=[]
    for word in words:
        label=re.sub(r'[\s\d/\[\]|?\x27\x22.·()!tIl]','',word['text'])
        if len(label)>12 or not ROOM.fullmatch(label):continue
        p=np.asarray(word['polygon'],float).mean(0)*ratio
        room_words.append((p[0],p[1],word['text']))
    candidates=[];shapes={}
    for label in range(1,count):
        x,y,w,h,area=map(int,stats[label]);fill=area/(w*h)
        if min(w,h)<settings['minimum_side'] or fill<.12:continue
        if w/image.shape[1]>.97 and h/image.shape[0]>.97:continue
        local=ink[y:y+h,x:x+w];length=max(12,round(min(w,h)*settings['wall_run_fraction']))
        horizontal=cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
        vertical=cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        axial=(horizontal|vertical).astype(bool);ink_count=int(local.sum())
        orthogonality=min(1.,float(axial.sum()/max(ink_count,1)))
        balance=min(horizontal.sum(),vertical.sum())/max(1,max(horizontal.sum(),vertical.sum()))
        names=[t for xx,yy,t in room_words if x<=xx<x+w and y<=yy<y+h]
        # Dense prose/table blocks lack balanced long wall runs; isometric views
        # mostly contain diagonals. Insets do not win on a large coloured panel.
        aspect=max(w,h)/min(w,h);dark_fraction=ink_count/(w*h)
        eligible=(orthogonality>=settings['minimum_orthogonality'] and balance>=settings['minimum_axis_balance']
                  and aspect<=settings.get('maximum_aspect_ratio',float('inf')) and dark_fraction<=settings.get('maximum_dark_fraction',1.))
        area_support=area**settings['area_score_power'] if settings.get('area_score_power') else np.log1p(area)
        score=float(area_support*orthogonality**2*np.sqrt(balance)*(1+settings['room_label_weight']*len(names))) if eligible else 0.
        box=[max(0,int(np.floor(x/ratio))),max(0,int(np.floor(y/ratio))),min(width,int(np.ceil((x+w)/ratio))),min(height,int(np.ceil((y+h)/ratio)))]
        candidates.append({'box':box,'area_analysis_pixels':area,'orthogonality':orthogonality,'axis_balance':float(balance),'aspect_ratio':aspect,'dark_fraction':dark_fraction,'room_labels':names,'score':score,'eligible':bool(eligible)})
        shapes[tuple(box)]=cv2.resize(ndi.binary_fill_holes(labels[y:y+h,x:x+w]==label).astype('uint8'),(64,64),interpolation=cv2.INTER_NEAREST).astype(bool)
    ranked=sorted(candidates,key=lambda c:(-c['score'],c['box'][1],c['box'][0]))
    if not ranked or ranked[0]['score']<=0:
        if allow_rejection:return {'box':None,'selected':None,'candidates':ranked,'selection_method':'no-supported-2d-region'}
        raise ValueError('No supported orthogonal 2D plan region')
    def readable_copies(group):
        # A larger duplicate with no printed room names cannot replace the
        # legible source copy. Do not compare basic vs expanded here: callers
        # use either duplicate fallback copies or SAME classified alternatives.
        kept=[]
        for candidate in group:
            peers=[]
            for other in group:
                a=shapes[tuple(candidate['box'])];b=shapes[tuple(other['box'])]
                iou=float((a&b).sum()/max(1,(a|b).sum()))
                if iou>=.85 and abs(candidate['aspect_ratio']/other['aspect_ratio']-1)<=.08:peers.append(other)
            maximum=max([len(v['room_labels'])for v in peers]+[0])
            minimum=settings.get('minimum_duplicate_room_labels',3)
            enough=maximum<minimum or len(candidate['room_labels'])>=max(minimum,maximum*settings.get('minimum_duplicate_label_fraction',.5))
            if enough:kept.append(candidate)
            else:candidate['duplicate_readability_hold']={'printed_room_labels':len(candidate['room_labels']),'peer_maximum':maximum,'reason':'Keep room-label evidence instead of replacing it with an unlabeled duplicate'}
        return kept or group
    chosen=ranked[0];method='wall-and-room-score-fallback';variant_labels=[]
    if settings.get('prefer_expanded_variants'):
        for word in words:
            text=re.sub(r'\s','',word['text'])
            if len(text)>18 or word.get('confidence',1)<.15:continue
            kind=variant_kind(text)
            if not kind:continue
            px,py=np.asarray(word['polygon']).mean(0)
            distances=[]
            for c in ranked:
                if not c['eligible']:continue
                x,y,xx,yy=c['box'];w=xx-x;h=yy-y
                dx=max(x-px,0,px-xx);dy=max(y-py,0,py-yy)
                if px>x+w*.7 or py>y+h*.4 or dx>w*.4 or dy>h*.6:continue
                distances.append((dx**2+abs(y-py)**2,c))
            if distances:
                target=min(distances,key=lambda pair:pair[0])[1]
                target.setdefault('variant_labels',[]).append({'text':word['text'],'kind':kind,'polygon':word['polygon']})
                variant_labels.append(word['text'])
        expanded=[c for c in ranked if c['eligible'] and 'expanded' in {w['kind'] for w in c.get('variant_labels',[])}
                  and not {'basic','option'} & {w['kind'] for w in c.get('variant_labels',[])}]
        if expanded:
            chosen=max(expanded,key=lambda c:c['area_analysis_pixels']);method='printed-expanded-label-largest'
        elif not variant_labels:
            # Same outline at different scales is a duplicate, even when the
            # small copy happens to have more readable OCR room labels.
            a=shapes[tuple(chosen['box'])];copies=[]
            for c in ranked:
                b=shapes[tuple(c['box'])];iou=float((a&b).sum()/max(1,(a|b).sum()))
                if c['eligible'] and iou>=.85 and abs(c['aspect_ratio']/chosen['aspect_ratio']-1)<=.08:
                    copies.append(c);c['duplicate_outline_iou']=iou
            largest=max(readable_copies(copies),key=lambda c:c['area_analysis_pixels']) if copies else chosen
            if largest['area_analysis_pixels']>chosen['area_analysis_pixels']*1.5:
                chosen=largest;method='largest-matching-outline-copy'
    printed=settings.get('source_printed_headings')
    title_associations=[]
    printed_expanded=False
    if printed:
        from plan_captions import associate_heading
        if printed.get('conflicting_reads'):raise ValueError('Conflicting original printed variant headings; hold input')
        for heading in printed['headings']:
            match=associate_heading(heading['center'],ranked,printed['settings'])
            if heading['variant']=='expanded' and match['reason']=='Ambiguous neighboring figures':
                evidence=settings.get('source_variant_observations')
                contenders=[m for m in match['matches']
                            if m['score']-match['matches'][0]['score']<=printed['settings']['minimum_unique_margin']]
                classified=[]
                if evidence:
                    for contender in contenders:
                        observation=next((o for o in evidence['observations'] if o['box']==contender['box']),None)
                        if (observation is None or observation['variant'] not in ('basic','expanded')
                                or not observation['confidence']>=evidence['minimum_confidence']):
                            break
                        classified.append(observation)
                expanded_neighbors=[o for o in classified if o['variant']=='expanded']
                if len(classified)==len(contenders) and len(expanded_neighbors)==1:
                    match={**match,'accepted':True,'box':expanded_neighbors[0]['box'],
                           'reason':'Ambiguous neighbors resolved by figure classification'}
            title_associations.append({'heading':heading,'association':match})
            if not match['accepted']:
                if heading['variant']=='expanded':raise ValueError('Expanded printed title cannot be uniquely associated with a figure')
                continue
            target=next(c for c in ranked if c['box']==match['box'])
            target.setdefault('source_printed_variants',[]).append(heading['variant'])
        expanded=[c for c in ranked if set(c.get('source_printed_variants',[]))=={'expanded'}]
        conflicts=[c for c in ranked if 'expanded' in c.get('source_printed_variants',[]) and set(c['source_printed_variants'])!={'expanded'}]
        if conflicts:raise ValueError('One figure has contradictory original printed variant labels')
        if expanded:
            chosen=max(expanded,key=lambda c:c['area_analysis_pixels']);method='source-printed-expanded-largest';printed_expanded=True
    evidence=settings.get('source_variant_observations')
    if evidence and method not in ['printed-expanded-label-largest','source-printed-expanded-largest']:
        alternatives=[]
        for observation in evidence['observations']:
            if observation['variant']!='expanded' or observation['confidence']<evidence['minimum_confidence']:continue
            match=next((c for c in ranked if c['box']==observation['box'] and c['eligible']),None)
            if match is not None:alternatives.append(match)
        if alternatives:
            chosen=max(readable_copies(alternatives),key=lambda c:c['area_analysis_pixels'])
            validate_expanded_resolution(chosen['box'],evidence)
            method='source-classified-expanded-largest'
    if evidence and method in ['printed-expanded-label-largest','source-printed-expanded-largest']:
        resolution={**evidence,'observations':list(evidence['observations'])}
        if printed:
            resolution['observations'] += [{'variant':h['variant'],'confidence':h['confidence']}for h in printed['headings']]
        validate_expanded_resolution(chosen['box'],resolution)
    margin=settings['crop_padding_native_pixels'];x0,y0,x1,y1=chosen['box']
    return {'box':[max(0,x0-margin),max(0,y0-margin),min(width,x1+margin),min(height,y1+margin)],
            'source_size':[width,height],'analysis_scale':ratio,'selected':chosen,'candidates':ranked,
            'manual_coordinates_used':False,'metric_dimensions_used':False,'selection_method':method,
            'variant_label_observations':variant_labels,'printed_heading_associations':title_associations}
