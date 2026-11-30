"""Frozen area fallback from OCR/PDF or an explicitly sourced occupied-home input."""
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
import numpy as np
from plan_region import select_region, enclosed_footprint, footprint_completeness, save_footprint_evidence, local_words
from trace_plan import contour

ROOT = Path(__file__).resolve().parents[1]
NOTICE = '도면에 치수가 없어 면적으로 크기를 추정했습니다'

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def exclusive_area(words, documents=(), public_input=None, plan_identity=None):
    from area_text import read_table
    table=read_table(words)
    if not table['accepted']:raise ValueError('면적 글자 확인 필요: '+json.dumps({k:v for k,v in table.items() if k!='observations'},ensure_ascii=False))
    candidates=[]
    if table['values_m2']['exclusive'] is not None:
        candidates.append({'area_m2':table['values_m2']['exclusive'],'method':'labeled-area-table','rows':table['observations']['exclusive']})
    for label in words:
        text=re.sub(r'\s','',label['text'])
        if not re.search(r'(?:주거)?전용면적',text):continue
        p=np.asarray(label['polygon']);x0,y0=p.min(0);x1,y1=p.max(0);height=max(1,y1-y0)
        fragments=[label]
        fragments += [w for w in words if w is not label and
                      0<=np.asarray(w['polygon'])[:,0].mean()-x1<=max(400,6*(x1-x0)) and
                      abs(np.asarray(w['polygon'])[:,1].mean()-(y0+y1)/2)<=height*.8]
        for w in fragments:
            for match in re.finditer(r'(?<![\d.])(8\d\.\d{2,4})\s*(?:㎡|m|M|m²|m2)',w['text']):
                if w.get('confidence',0)<.5:continue
                candidates.append({'area_m2':float(match[1]),'method':'source-page-ocr',
                                   'label':label,'value_word':w})
    # A type heading is a lookup key, never an area measurement by itself.
    types={re.sub(r'[㎡m²\s]','',w['text']) for w in words
           if re.fullmatch(r'\s*8\d\s*(?:㎡|m²)?\s*[A-Z]?\s*',w['text'])}
    for source in documents:
        path=ROOT/source['path']
        text=subprocess.check_output(['pdftotext','-layout',str(path),'-'],text=True)
        for page,body in enumerate(text.split('\f'),1):
            if '전용면적' not in re.sub(r'\s','',body):continue
            for line in body.splitlines():
                # Original official table: full type / short type / repeated
                # exclusive area. Repetition disambiguates supply/contract area.
                m=re.search(r'(?<!\d)(0?8\d\.\d{2,4})([A-Z]?)\s+(8\d[A-Z]?)\s+(8\d\.\d{2,4})(?!\d)',line)
                if m and m[3] in types and float(m[1])==float(m[4]):
                    candidates.append({'area_m2':float(m[4]),'method':'same-source-document-table',
                      'path':str(path.relative_to(ROOT)),'sha256':digest(path),'source_url':source['url'],'page':page,'line':line.strip(),'type':m[3]})
    if public_input is not None:
        from public_area_input import validate
        supplied=validate(public_input,plan_identity)
        # This input is permitted only when the plan has no area table. It must
        # never rescue contradictory, unreadable or already measured plan text.
        if table['labels_present'] or candidates:
            raise ValueError('Public area input cannot override an existing plan/source area table')
        return {'area_m2':supplied['area_m2'],'observations':[supplied],
                'operator_area_values':1,'operator_geometry_values':0,
                'input_preparation_only':True,'sum_check':table}
    values={c['area_m2'] for c in candidates}
    if len(values)!=1:raise ValueError('면적 필요: no unique automatically read exclusive area (80–89.99m² calibration scope)')
    return {'area_m2':next(iter(values)),'observations':candidates,'operator_area_values':0,'sum_check':table}

def reject_paid_option(region,words):
    x0,y0,x1,y1=region['box'];span=y1-y0
    for w in words:
        if not re.search(r'(?:공급가|계약금|[₩￦#])\s*[:：]?\s*[\d,]{5,}',w['text']):continue
        p=np.asarray(w['polygon']);x,y=p.mean(0)
        if x0<=x<=x1 and y1-25<=y<=y1+max(50,span*.22):
            raise ValueError('기본형 도면 필요: selected plan has a paid-option price directly below; do not infer unit geometry from an option application')

def fit_room_bounds(rooms,footprint,polygon):
    """Largest supported rectangle containing the OCR seed, within its draft.

    A centre ray can miss a stepped facade at a corner. This affects bounds
    only, never fills the missing footprint or changes the frozen area pixels.
    """
    prefix=np.vstack([np.zeros((1,footprint.shape[1]),int),np.cumsum(~footprint,axis=0)])
    for room in rooms:
        a=room['bounds'];x0,y0,x1,y1=[int(v) for v in a];sx,sy=[int(v) for v in room['spawn']]
        if footprint[y0:y1+1,x0:x1+1].all():continue
        ys=sorted({y0,y1+1,*[int(p[1]) for p in polygon if y0<p[1]<y1+1]})
        best=None
        for top in [y for y in ys if y<=sy]:
            for bottom in [y for y in ys if y>sy]:
                valid=(prefix[bottom]-prefix[top])==0
                if not valid[sx]:continue
                left=sx;right=sx+1
                while left>x0 and valid[left-1]:left-=1
                while right<x1+1 and valid[right]:right+=1
                score=(right-left)*(bottom-top)
                if best is None or score>best[0]:best=(score,[max(a[0],left),max(a[1],top),min(a[2],right),min(a[3],bottom)])
        if not best:raise ValueError('Room bounds need review: no rectangle inside footprint at '+room['id'])
        room['bounds']=best[1];room['boundaryEvidence'].append('Rectangle clipped to exact area footprint; no filled missing corners.')

def area_footprint(rgb,ocr,activation_path,evidence_output=None):
    """The area path's own outline (region, measured mask, polygon), shared by
    area scaling and by rebuilds that retain a published area-based scale."""
    activation=json.loads(Path(activation_path).read_text())
    if not activation['enabled']:raise ValueError('Area fallback disabled; 치수 필요')
    path=ROOT/activation['rules_path']
    if digest(path)!=activation['rules_sha256']:raise ValueError('Frozen area rules hash mismatch')
    rules=json.loads(path.read_text());from plan_region import settings_with_observations
    region=select_region(rgb,settings_with_observations(rules['region_selection'],ocr),ocr['words'])
    reject_paid_option(region,ocr['words'])
    x0,y0,x1,y1=region['box'];crop=rgb[y0:y1,x0:x1]
    local,local_poly=enclosed_footprint(crop,rules['footprint']);complete=footprint_completeness(crop,local,rules['completeness'],words=local_words(ocr['words'],region['box']))
    from footprint_excess import inspect
    excess=inspect(crop,local,local_words(ocr['words'],region['box']),rules.get('excess'))[0] if rules.get('excess',{}).get('enabled') else {'enabled':False,'accepted':True}
    if evidence_output is not None:
        save_footprint_evidence(rgb,region,local,local_poly,rules['completeness'],evidence_output,ocr['words'],rules.get('excess'))
    if not excess['accepted']:raise ValueError('공용부 섞임: '+json.dumps(excess,ensure_ascii=False))
    if not complete['accepted']:raise ValueError('치수 필요: incomplete footprint '+json.dumps(complete))
    # Trace orthogonal cell edges of the exact measured mask; do not prune
    # short outline runs (the WO-55 protrusion bug).
    poly=contour(local,offset=(x0,y0),epsilon=0)
    poly=[p for i,p in enumerate(poly) if (np.array(p)-poly[i-1])[0]*(np.array(poly[(i+1)%len(poly)])-p)[1] != (np.array(p)-poly[i-1])[1]*(np.array(poly[(i+1)%len(poly)])-p)[0]]
    mask=np.zeros(rgb.shape[:2],bool);mask[y0:y1,x0:x1]=local
    return activation,path,rules,region,local,poly,mask,complete,excess

def infer(plan,rgb,ocr,meta,activation_path,evidence_output=None):
    activation,path,rules,region,local,poly,mask,complete,excess=area_footprint(rgb,ocr,activation_path,evidence_output)
    area=exclusive_area(ocr['words'],meta.get('plan_documents',[]),meta.get('public_area_input'),meta.get('plan_identity'));pixels=int(local.sum())
    raw=math.sqrt(area['area_m2']/pixels);axes=[raw*rules['factors'][a] for a in ('x','z')]
    scale={'metersPerPixel':axes[0],'text':None,'pixelFrom':None,'pixelTo':None}
    audit={'method':'exclusive-area','status':'needs_review','selected':scale,'selected_axes':[None,None],
      'meters_per_pixel_axes':axes,'axis_verified':[False,False],'axis_methods':['area-calibrated']*2,
      'candidates':[],'independent_axis':[],'relative_axis_disagreement':abs(axes[1]/axes[0]-1),
      'missing_axis_assumption':'Both axes use the frozen area calibration, not independent measurements.',
      'area':area,'pixel_area':pixels,'raw_scale':raw,'completeness':complete,'excess':excess,'notice':NOTICE,
      'rules_path':activation['rules_path'],'rules_sha256':digest(path),'activation_sha256':digest(activation_path),
      'plan_sha256':digest(plan),'factors':rules['factors'],'frozen_tag':activation['frozen_tag']}
    return scale,audit,mask,poly,region
