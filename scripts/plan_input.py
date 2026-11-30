"""Input-only plan triage. No house identity, manual crop or metric truth."""
import re
import numpy as np
from plan_region import select_region


def classify(rgb, words, settings, policy=None):
    policy=policy or {}
    headings=[]
    for w in words:
        text=re.sub(r'\s|㎡|m²|m2', '', w['text'])
        match=re.fullmatch(r'(\d{2,3})([A-Z]\d?)?',text)
        if not match or not 50<=int(match[1])<=200 or w.get('confidence',0)<.6:
            continue
        p=np.asarray(w['polygon']);size=np.ptp(p,axis=0)
        if size[1]>size[0]*1.3:continue
        headings.append({'type':text,'base':match[1],'polygon':w['polygon'],'height_pixels':float(size[1])})
    # Small building numbers in a key map are not peer-sized unit headings.
    maximum_height=max((h['height_pixels'] for h in headings),default=0)
    minimum_height=maximum_height*policy.get('minimum_heading_height_ratio',.6)
    excluded=[h for h in headings if h['height_pixels']<minimum_height]
    headings=[h for h in headings if h['height_pixels']>=minimum_height]
    explicit={h['base'] for h in headings if re.search('[A-Z]',h['type'])}
    types=sorted({h['type'] for h in headings if h['base'] not in explicit or re.search('[A-Z]',h['type'])})
    region=select_region(rgb,settings,words,allow_rejection=True)
    candidates=region['candidates']
    largest=max(((c['box'][2]-c['box'][0])*(c['box'][3]-c['box'][1]) for c in candidates),default=0)
    substantial=[c for c in candidates if (c['box'][2]-c['box'][0])*(c['box'][3]-c['box'][1])>=largest*.4]
    # Admission concerns the chosen original 2D figure. A larger perspective
    # illustration elsewhere on the page cannot disqualify or authorize it.
    selected=region.get('selected') or {};supported=[selected] if selected.get('eligible',False) else []
    metrics={'type_count':len(types),'types':types,'type_observations':headings,
             'excluded_smaller_numeric_labels':excluded,'minimum_type_heading_height_pixels':minimum_height,
             'substantial_candidates':len(substantial),
             'axis_aligned_wall_ratio':selected.get('orthogonality'),
             'largest_illustration_axis_ratio':max((c['orthogonality'] for c in substantial),default=0),
             'shape_admission_basis':'Selected source figure, unchanged shape thresholds',
             'candidates':candidates}
    reasons=[]
    if len(types)>1:reasons.append('여러 타입이 한 장에 포함됨')
    if not supported:reasons.append('주 도형에서 축에 맞는 2D 벽 근거 부족 · 입체 배치도 의심')
    return {'status':'불가' if reasons else '일부','accepted':not reasons,
            'reasons':(['2D 단일 타입 평면도 필요']+reasons if reasons else
                       ['2D 도면 후보 확인 · 크기와 영상의 동일 세대 여부는 별도 판정']),
            'metrics':metrics,'region':region,'manual_coordinates':0}
