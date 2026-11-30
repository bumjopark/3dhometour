#!/usr/bin/env python3
"""Area-only scale experiment: immutable prediction, then separate evaluation.

No fixture model, reference geometry, hand crop or printed lengths enter predict.
Calibration/evaluation consume separately recorded printed exterior chains.
"""
import argparse
import datetime
import json
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from auto_plan import dump, sha, main_component
from plan_region import select_region, enclosed_footprint, footprint_completeness, local_words

ROOT=Path(__file__).resolve().parents[1]

def load(path):
    return json.loads(Path(path).read_text())

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def infer(home, rules, folder):
    plan=Path(home['plan']);im=Image.open(plan).convert('RGB');rgb=np.asarray(im)
    row={'id':home['id'],'role':home.get('role'),'plan':str(plan),'plan_sha256':sha(plan),'created_at':now(),'printed_ground_truth_read':False}
    ocr=load(home['ocr_cache']) if home.get('ocr_cache') else {'words':[]}
    if home.get('ocr_cache') and ocr['plan_sha256']!=row['plan_sha256']:raise ValueError('OCR source mismatch')
    region=select_region(rgb,rules['region_selection'],ocr['words']);x0,y0,x1,y1=region['box'];crop=rgb[y0:y1,x0:x1]
    mask,poly=enclosed_footprint(crop,rules['footprint'])
    row.update(region_selection=region,polygon=[[x+x0,y+y0] for x,y in poly],pixel_area=int(mask.sum()),
               completeness=footprint_completeness(crop,mask,rules['completeness'],words=local_words(ocr['words'],region['box'])))
    if rules.get('excess',{}).get('enabled'):
        from footprint_excess import inspect
        from plan_region import save_footprint_evidence
        row['excess']=inspect(crop,mask,local_words(ocr['words'],region['box']),rules['excess'])[0]
        save_footprint_evidence(rgb,region,mask,poly,rules['completeness'],folder/'evidence',ocr['words'],rules['excess'])
    if home.get('exclusive_area_m2'):
        if not math.isfinite(home['exclusive_area_m2']) or home['exclusive_area_m2']<=0:raise ValueError('Invalid exclusive area')
        row['area_m2']=home['exclusive_area_m2'];row['raw_scale']=math.sqrt(row['area_m2']/row['pixel_area'])
        row['axes']={a:row['raw_scale']*rules['factors'][a] for a in ('x','z')} if rules.get('factors') else None
    if home.get('role')=='development':
        try:
            old,oldpoly=main_component(crop,{'remove_page_background':True,'page_background_tolerance':2,'page_background_minimum':180})
            row['previous_footprint']={'pixel_area':int(old.sum()),'completeness':footprint_completeness(crop,old,rules['completeness'])}
        except ValueError as e:row['previous_footprint']={'error':str(e)}
    rgba=Image.fromarray(crop).convert('RGBA');tint=Image.new('RGBA',rgba.size,(40,190,80,0));tint.putalpha(Image.fromarray((mask*65).astype('uint8')));rgba=Image.alpha_composite(rgba,tint)
    draw=ImageDraw.Draw(rgba);draw.line([tuple(p) for p in poly]+[tuple(poly[0])],fill='#d80020',width=3)
    rgba.convert('RGB').save(folder/'overlay.jpg',quality=93);Image.fromarray((mask*255).astype('uint8')).save(folder/'mask.png')
    row['overlay']=str(folder/'overlay.jpg');return row

def predict(inputs,rules_path,output):
    output.mkdir(parents=True,exist_ok=False);rules=load(rules_path);rows=[]
    for home in load(inputs)['homes']:
        folder=output/home['id'];folder.mkdir()
        try:row=infer(home,rules,folder)
        except (ValueError,KeyError,OSError) as e:row={'id':home['id'],'plan_sha256':sha(Path(home['plan'])),'error':str(e),'completeness':{'accepted':False,'status':'치수 필요'}}
        dump(folder/'prediction.json',row);rows.append(row);print(home['id'],row.get('pixel_area'),row.get('completeness'),flush=True)
    report={'created_at':now(),'inputs_sha256':sha(inputs),'rules_sha256':sha(rules_path),'code_hashes':{str(p):sha(ROOT/p) for p in ['scripts/area_scale.py','scripts/plan_region.py','scripts/auto_plan.py']},'printed_ground_truth_read':False,'rows':rows}
    dump(output/'predictions.json',report)
    font=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',20)
    sheet=Image.new('RGB',(1800,math.ceil(len(rows)/3)*480),'white');d=ImageDraw.Draw(sheet)
    for i,row in enumerate(rows):
        x=i%3*600;y=i//3*480;d.text((x+8,y+6),row['id'],fill='black',font=font)
        d.text((x+8,y+32),str(row.get('role',''))+' '+row['completeness']['status'],fill='black',font=font)
        if row.get('overlay'):
            tile=ImageOps.contain(Image.open(row['overlay']),(580,405));sheet.paste(tile,(x+10+(580-tile.width)//2,y+67+(405-tile.height)//2))
    sheet.save(output/'footprints.jpg',quality=94)
    return report

def chains(home):
    """Explicit reference chains; each declares whole-house or room-width scope."""
    return home['whole_axis_chains']

def evaluate_row(prediction,truth,factors=None):
    accepted=prediction['completeness']['accepted'] and prediction.get('excess',{}).get('accepted',True);axes={};individual=[]
    scales={a:prediction['raw_scale']*factors[a] for a in ('x','z')} if factors else prediction.get('axes')
    if scales:
        for axis,c in chains(truth).items():
            span=abs(c['points'][1][0 if axis=='x' else 1]-c['points'][0][0 if axis=='x' else 1]);total=sum(c['printed_parts_m'])
            whole=c.get('whole_house',True)
            length=span*scales[axis];axes[axis]={'printed_total_m':total,'pixel_span':span,'predicted_total_m':length,'error_percent':100*(length/total-1),'whole_house':whole,
                'reference_scope':c.get('reference_scope','whole_house' if whole else 'room_width'),
                'reference_label':c.get('reference_label','집 전체' if whole else '방 폭')}
        for dim in truth.get('dimensions',[]):
            i=0 if dim['axis']=='x' else 1;span=abs(dim['points'][1][i]-dim['points'][0][i]);individual.append(abs(span*scales[dim['axis']]/dim['printed_m']-1)*100)
    valid=bool(axes) and all(abs(v['error_percent'])<=10 for v in axes.values())
    return {'id':prediction['id'],'axes':axes,'unmeasured_axes':[a for a in ('x','z') if a not in chains(truth)],'completeness':prediction['completeness'],'status':('passed' if valid else 'silent_failure') if accepted else 'safe_rejection','maximum_individual_error_percent':max(individual) if individual else None}

def calibrate(predictions,truth):
    byid={h['id']:h for h in truth['homes']};rows=[]
    for p in predictions['rows']:
        if p['id'] not in byid or not p.get('raw_scale'):continue
        if p['plan_sha256']!=byid[p['id']]['plan_sha256']:raise ValueError('Training ground truth source mismatch')
        factors={}
        for a,c in chains(byid[p['id']]).items():
            i=0 if a=='x' else 1;span=abs(c['points'][1][i]-c['points'][0][i]);factors[a]=sum(c['printed_parts_m'])/span/p['raw_scale']
        rows.append({'id':p['id'],'axis_factors':factors})
    def fit(training,mode):
        if mode=='isotropic':
            factor=float(np.median([np.median(list(r['axis_factors'].values())) for r in training]));return {'x':factor,'z':factor}
        return {a:float(np.median([r['axis_factors'][a] for r in training if a in r['axis_factors']])) for a in ('x','z')}
    modes={}
    for mode in ('isotropic','independent'):
        loo=[]
        for p in predictions['rows']:
            if p['id'] in byid:loo.append(evaluate_row(p,byid[p['id']],fit([r for r in rows if r['id']!=p['id']],mode)))
        errors=[abs(v['error_percent']) for r in loo for v in r['axes'].values()]
        modes[mode]={'factors':fit(rows,mode),'leave_one_out':loo,'median_absolute_axis_error_percent':float(np.median(errors)),'maximum_absolute_axis_error_percent':max(errors),'silent_failures':sum(r['status']=='silent_failure' for r in loo)}
    # Minimize silent failures first, then median LOO error. Isotropic wins ties.
    chosen=min(modes,key=lambda m:(modes[m]['silent_failures'],modes[m]['median_absolute_axis_error_percent'],m!='isotropic'))
    return {'role':'development only','created_at':now(),'training':rows,'modes':modes,'chosen_mode':chosen,'factors':modes[chosen]['factors'],'predictions_sha256':None}

def evaluate(predictions,truth):
    byid={h['id']:h for h in truth['homes']};rows=[]
    for p in predictions['rows']:
        if p['id'] not in byid:raise ValueError('Missing evaluation truth')
        t=byid[p['id']]
        if p['plan_sha256']!=t['plan_sha256']:raise ValueError('Ground truth source mismatch')
        if not all(a in chains(t) and chains(t)[a].get('whole_house',True) for a in ('x','z')):raise ValueError('Fresh evaluation needs whole-house chains on both axes')
        rows.append(evaluate_row(p,t))
    passed=sum(r['status']=='passed' for r in rows);silent=sum(r['status']=='silent_failure' for r in rows)
    return {'created_at':now(),'rows':rows,'measured_passes':passed,'safe_rejections':sum(r['status']=='safe_rejection' for r in rows),'silent_failures':silent,'status':'accepted' if len(rows)==5 and passed>=3 and silent==0 else 'rejected'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['predict','calibrate','evaluate']);p.add_argument('--inputs',type=Path);p.add_argument('--rules',type=Path,default=ROOT/'configs/automation/area-scale-rules.json');p.add_argument('--predictions',type=Path);p.add_argument('--truth',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.mode=='predict':predict(a.inputs,a.rules,a.output)
    else:
        if a.output.exists():raise ValueError('Output already exists')
        result=(calibrate if a.mode=='calibrate' else evaluate)(load(a.predictions),load(a.truth));result.update(predictions_sha256=sha(a.predictions),truth_sha256=sha(a.truth));dump(a.output,result)
