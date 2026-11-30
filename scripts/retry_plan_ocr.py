#!/usr/bin/env python3
"""Immutable GPU OCR retry on an automatically selected source crop."""
import argparse,json,shutil,uuid
from pathlib import Path
import numpy as np
from PIL import Image
from auto_plan import sha,dump
from area_text import table_crop
from plan_region import select_region

ROOT=Path(__file__).resolve().parents[1]

from gpu_runner import CROP_LIMITS, submit_job

def ensure_area_text(plan,ocr,output,settings,model_config=None):
    from area_text import read_table,split_area_words
    initial=read_table(ocr['words'],settings.get('tolerance_m2',.01))
    def missing_exclusive(table):
        return (settings.get('retry_missing_exclusive_label_value',False)
                and 'exclusive' in table['labels_present']
                and table['values_m2']['exclusive'] is None)
    if initial['accepted'] and not missing_exclusive(initial):
        return ocr,{'initial':initial,'retry':False,'final':initial}
    inline=any('inline_source_text' in w for w in split_area_words(ocr['words']))
    # English-only recognition assigns a low whole-line confidence to Korean
    # inline labels even when their numerals are correct. Read that table as a
    # multilingual line; keep numeric-only retries for ordinary separate cells.
    languages=settings.get('inline_table_languages',['ko','en']) if inline else ['en']
    path=retry(plan,ocr,output,scale=settings.get('retry_scale',4),languages=languages,normalize_contrast=True)
    updated=json.loads(path.read_text());final=read_table(updated['words'],settings.get('tolerance_m2',.01))
    audit={'initial':initial,'retry':True,'retry_path':str(path),'final':final}
    row_settings=settings.get('source_row_review',{})
    if model_config and row_settings.get('enabled') and (not final['accepted'] or missing_exclusive(final) or (len(initial['labels_present'])==3 and not final['complete'])):
        dump(Path(output)/'area-sum-ocr.json',audit)
        from area_source_rows import review
        corrected=review(plan,updated,Path(output)/'source-rows',model_config,row_settings)
        updated=json.loads(corrected.read_text());final=read_table(updated['words'],settings.get('tolerance_m2',.01))
        audit.update(final=final,effective_ocr_path=str(corrected),source_row_review=str(Path(output)/'source-rows/report.json'))
    if model_config and not final['accepted'] and len(final.get('correction_candidates',[]))>1:
        # WO-144: two printed relations leave more than one single-value fix;
        # only a reread of the printed digits may pick one (never arithmetic alone).
        from area_value_reread import reread
        corrected,reread_report=reread(plan,updated,final['correction_candidates'],Path(output)/'value-reread',model_config)
        audit['value_reread']={'result':reread_report['result'],'report':str(Path(output)/'value-reread/report.json')}
        if corrected:
            updated=json.loads(corrected.read_text());final=read_table(updated['words'],settings.get('tolerance_m2',.01))
            audit.update(final=final,effective_ocr_path=str(corrected))
    dump(Path(output)/'area-sum.json',audit)
    if not final['accepted'] or (len(initial['labels_present'])==3 and not final['complete']):
        raise ValueError('면적 글자 확인 필요: 확대 OCR 뒤에도 면적 합 불일치 또는 항목 유실')
    return updated,audit

def merge_crop(old_words,observations,box,numeric_only,evidence):
    fresh=[]
    for w in observations:
        if numeric_only and (w.get('confidence',0)<.5 or not __import__('re').search(r'\d{2,3}[.,]\d{2,4}',w['text'])):continue
        fresh.append({**w,'polygon':[[x+box[0],y+box[1]] for x,y in w['polygon']],'recognition':'automatic-crop-gpu-ocr','crop_evidence':evidence})
    words=[]
    for w in old_words:
        x,y=np.asarray(w['polygon']).mean(0)
        inside=box[0]<=x<=box[2] and box[1]<=y<=box[3]
        if numeric_only:
            from area_text import kind,number
            covered=any(abs(np.asarray(v['polygon'])[:,1].mean()-y)<=max(3,np.ptp(np.asarray(w['polygon']),axis=0)[1]) and
                        abs(np.asarray(v['polygon'])[:,0].mean()-x)<=max(10,np.ptp(np.asarray(w['polygon']),axis=0)[0]) for v in fresh)
            inside=inside and bool(number(w['text'])) and not kind(w['text']) and covered
        if not inside:words.append(w)
    words+=fresh
    return words

def retry(plan,ocr,output,mode='area',scale=6,languages=None,normalize_contrast=False):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    if ocr['plan_sha256']!=sha(plan):raise ValueError('OCR source mismatch')
    im=Image.open(plan).convert('RGB')
    if mode=='area':box=table_crop(ocr['words'],im.size)
    else:
        rules=json.loads((ROOT/'configs/automation/area-scale-rules.json').read_text())
        from plan_region import settings_with_observations
        box=select_region(np.asarray(im),settings_with_observations(rules['region_selection'],ocr),ocr['words'])['box']
    if box is None:raise ValueError('No automatic crop evidence')
    job=output/'input';job.mkdir();im.crop(box).save(job/'plan.jpg',quality=100,subsampling=0)
    shutil.copy2(ROOT/'deploy/gpu/run-plan-ocr-job.py',job/'worker.py')
    jid='crop-ocr-'+uuid.uuid4().hex
    params={'image_scale':scale,'languages':languages or ['ko','en'],'normalize_contrast':normalize_contrast}
    dump(job/'job.json',{'id':jid,'kind':'plan-ocr','plan_sha256':sha(job/'plan.jpg'),'params':params})
    dump(output/'crop.json',{'mode':mode,'box':box,'image_scale':scale,'plan_sha256':sha(plan),'ocr_sha256':__import__('hashlib').sha256(json.dumps(ocr,sort_keys=True).encode()).hexdigest(),'code_sha256':sha(Path(__file__)),'operator_coordinates':0})
    submit_job(job,jid,output/'result',CROP_LIMITS)
    result=json.loads((output/'result/result.json').read_text())
    if result['status']!='completed':raise RuntimeError('GPU crop OCR failed')
    words=merge_crop(ocr['words'],json.loads((output/'result/ocr.json').read_text())['words'],box,languages==['en'],str(output/'crop.json'))
    updated={**ocr,'words':words,'crop_retry':{'mode':mode,'evidence':str(output/'crop.json'),'job':jid}}
    dump(output/'ocr.json',updated);return output/'ocr.json'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--ocr',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--mode',choices=['area','rooms'],default='area');p.add_argument('--scale',type=float,default=6);a=p.parse_args()
    print(retry(a.plan,json.loads(a.ocr.read_text()),a.output,a.mode,a.scale))
