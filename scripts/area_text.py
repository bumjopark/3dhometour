"""Read labeled area rows and check their arithmetic, without inferring a value."""
import re
from decimal import Decimal
import numpy as np

AREA_LABEL=re.compile(r'(?:주거전용|주거공용|기타공용|전용|공용|공급|분양|계약|서비스)면적')

def area_label(text):
    compact=re.sub(r'\s','',text)
    return len(compact)<=100 and bool(AREA_LABEL.match(compact.lstrip('·:|[]()')))

def split_area_words(words):
    """Split inline columns using printed labels, never arithmetic guesses.

    Approximate character boxes only associate OCR observations. Original text
    and character ranges remain in every split fragment for auditing.
    """
    result=[]
    for word in words:
        text=re.sub(r'\s','',word['text']);labels=list(AREA_LABEL.finditer(text))
        prefix=text[:labels[0].start()] if labels else ''
        # Prose mentioning both exclusive and contract area is not a table.
        # Only a short symbol/type prefix may precede the first inline label.
        if len(labels)<2 or len(text)>220 or len(prefix)>8 or re.search(r'[가-힣a-z]',prefix):
            result.append(word);continue
        p=np.asarray(word['polygon'],float);a,b=p.min(0);c,d=p.max(0)
        for i,label in enumerate(labels):
            start=label.start();end=labels[i+1].start() if i+1<len(labels) else len(text)
            x=a+(c-a)*start/len(text);xx=a+(c-a)*end/len(text)
            result.append({**word,'text':text[start:end],'polygon':[[x,b],[xx,b],[xx,d],[x,d]],
                           'inline_source_text':word['text'],'inline_character_range':[start,end]})
    return result


def kind(text):
    text=re.sub(r'\s','',text)
    if len(text)>100:return None
    if re.search(r'(?:주거)?전용(?:면적)?',text):return 'exclusive'
    if re.search(r'주거공용|^공용면적',text):return 'common'
    if re.search(r'공급면적|분양면적',text):return 'supply'


def number(text):
    # O/o inside a decimal numeral is a character normalization, not an
    # arithmetic-derived correction. Never replace a digit to force a sum.
    text=re.sub(r'(?<=\d)[Oo](?=[\dmM㎡\s:.\x27]|$)','0',text)
    text=re.sub(r'(?<=\d)[Oo](?=\d)','0',text)
    return re.findall(r'(?<![\d.])(\d{2,3}\.\d{2,4})(?!\d)',text)


def extra_kind(text):
    """기타공용·계약 rows, read only to correct one misread value (never for kind())."""
    text=re.sub(r'\s','',text)
    if len(text)>100:return None
    if re.search(r'기타공용(?:면적)?',text):return 'other'
    if re.search(r'계약면적',text):return 'contract'


RANGES={'exclusive':lambda v:80<=v<90,'common':lambda v:0<v<80,'supply':lambda v:80<v<200,
        'other':lambda v:0<v<120,'contract':lambda v:100<v<250}


def row_values(words,label,k):
    p=np.asarray(label['polygon']);a,b=p.min(0);c,d=p.max(0);h=max(1,d-b)
    same=[]
    for w in words:
        q=np.asarray(w['polygon']);x,y=q.mean(0)
        # A numeric crop retry may overlap a label+value OCR box. Allow
        # those observations inside the same column, as well as to its right.
        overlap_number=(not area_label(w['text']) and bool(number(w['text'])) and a<=x<=c)
        if w is label or ((overlap_number or 0<=q[:,0].min()-c<=max(120,3*(c-a))) and abs(y-(b+d)/2)<=h*.65):same.append(w)
    # Stop at the next labeled column: never steal another area's value.
    stop=min([np.asarray(w['polygon'])[:,0].min() for w in same if w is not label and area_label(w['text'])]+[float('inf')])
    candidates=[]
    for w in same:
        if w is not label and np.asarray(w['polygon'])[:,0].mean()>=stop:continue
        if w.get('confidence',0)<.5:continue
        for value in number(w['text']):
            if not RANGES[k](Decimal(value)):continue
            candidates.append({'value':value,'label':label,'word':w})
    return candidates


def decimals(*values):
    return max(len(v.split('.')[1]) if '.' in v else 0 for v in values)


def single_corrections(values,extra,tolerance):
    """Two printed relations: supply = exclusive + common, contract = supply + other.
    Return every way to change exactly ONE of exclusive/common/supply so that both hold."""
    e,c,s=(Decimal(values[k][0]) for k in ('exclusive','common','supply'))
    star=Decimal(extra['contract'][0])-Decimal(extra['other'][0]);tol=Decimal(str(tolerance))
    places=decimals(values['exclusive'][0],values['common'][0],values['supply'][0],extra['contract'][0],extra['other'][0])
    fmt=lambda v:f'{v:.{places}f}'
    out=[]
    if abs(s-star)<=tol:
        for k,new,old in (('exclusive',star-c,e),('common',star-e,c)):
            # WO-155: a value outside the 84-type range is still another way to satisfy both
            # relations. It is never applied, but it makes a single fix ambiguous (reread instead),
            # so a misread non-84 exclusive area cannot "correct" the common value.
            if new>0 and abs(new-old)>tol:out.append({'field':k,'ocr':values[k][0],'corrected':fmt(new),**({} if RANGES[k](new) else {'outside_range':True})})
    elif abs(e+c-star)<=tol and RANGES['supply'](star):
        out.append({'field':'supply','ocr':values['supply'][0],'corrected':fmt(star)})
    return out,fmt(star)


def read_table(words, tolerance=.01):
    words=split_area_words(words)
    rows={k:[] for k in ('exclusive','common','supply')}
    labels_present=set()
    for label in words:
        k=kind(label['text'])
        if not k:continue
        labels_present.add(k)
        rows[k].extend(row_values(words,label,k))
    values={k:sorted({r['value'] for r in v},key=Decimal) for k,v in rows.items()}
    unique={k:float(v[0]) if len(v)==1 else None for k,v in values.items()}
    complete=all(len(v)==1 for v in values.values())
    residual=float(abs(Decimal(values['exclusive'][0])+Decimal(values['common'][0])-Decimal(values['supply'][0]))) if complete else None
    ambiguous=any(len(v)>1 for v in values.values())
    unreadable=len(labels_present)==3 and not complete
    accepted=not ambiguous and not unreadable and (not complete or residual<=tolerance+1e-12)
    result={'status':('통과' if accepted else '면적 글자 확인 필요') if complete or ambiguous or unreadable else '합 검사 불가',
            'accepted':accepted,'complete':complete,'values_m2':unique,'residual_m2':residual,'tolerance_m2':tolerance,
            'observations':rows,'labels_present':sorted(labels_present),'operator_area_values':0}
    if complete and not accepted and not ambiguous:
        # WO-144: only when the sum fails. Exactly one misread value, pinned by two
        # independent printed relations, is corrected; two or more answers need a reread.
        extra_rows={'other':[],'contract':[]}
        for label in words:
            k=extra_kind(label['text'])
            if k:extra_rows[k].extend(row_values(words,label,k))
        extra={k:sorted({r['value'] for r in v},key=Decimal) for k,v in extra_rows.items()}
        if all(len(v)==1 for v in extra.values()):
            fixes,star=single_corrections(values,extra,tolerance)
            relation={'supply_from_contract_minus_other':star,'contract':extra['contract'][0],'other':extra['other'][0]}
            if len(fixes)==1 and fixes[0].get('outside_range'):
                result['correction_outside_range']={**fixes[0],'relations':relation}
            elif len(fixes)==1:
                fix=fixes[0];corrected={**{k:values[k][0] for k in values},fix['field']:fix['corrected']}
                result.update(status='통과(값 하나 고침)',accepted=True,values_m2={k:float(v) for k,v in corrected.items()},
                              residual_m2=float(abs(Decimal(corrected['exclusive'])+Decimal(corrected['common'])-Decimal(corrected['supply']))),
                              area_text_correction={**fix,'relations':relation,'method':'two-printed-relations'})
            elif len(fixes)>1:
                result['correction_candidates']=[{**f,'relations':relation,'words':[r['word'] for r in rows[f['field']] if r['value']==f['ocr']]} for f in fixes]
    return result


def table_crop(words,size):
    labels=[w for w in split_area_words(words) if area_label(w['text'])]
    if not labels:return None
    p=np.concatenate([np.asarray(w['polygon']) for w in labels]);a,b=p.min(0);c,d=p.max(0)
    h=float(np.median([np.ptp(np.asarray(w['polygon']),axis=0)[1] for w in labels]))
    # Labels plus their immediate numeric columns. Cropping coordinates are
    # derived solely from OCR, and retained in retry evidence.
    nearby=[w for w in words if b-h<=np.asarray(w['polygon'])[:,1].mean()<=d+h and
            a<=np.asarray(w['polygon'])[:,0].mean()<=c+max(180,(c-a)*2) and number(w['text'])]
    if nearby:p=np.concatenate([p,*[np.asarray(w['polygon']) for w in nearby]])
    a,b=p.min(0);c,d=p.max(0)
    return [max(0,int(a-h)),max(0,int(b-h)),min(size[0],int(c+2*h)),min(size[1],int(d+h))]
