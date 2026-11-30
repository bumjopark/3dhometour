"""Read living-front balcony evidence; mismatches annotate drafts, never redraw them."""
import json
from pathlib import Path
from PIL import Image
from auto_evidence import review_batches
from auto_plan import dump,sha
ROOT=Path(__file__).resolve().parents[1]
SETTINGS=ROOT/'configs/automation/plan-video-state.json'

def decide(rows,settings):
    minimum=settings['minimum_state_confidence'];valid=lambda r:r['classification'].get('balcony_state') in ['separated','integrated'] and isinstance(r['classification'].get('confidence'),(int,float)) and r['classification']['confidence']>=minimum
    plans=[r for r in rows if r['id']=='selected-plan' and valid(r)]
    frames=[r for r in rows if r['id']!='selected-plan' and valid(r)]
    plan=plans[0]['classification']['balcony_state'] if plans else 'unknown'
    states={r['classification']['balcony_state'] for r in frames}
    video=next(iter(states)) if len(states)==1 and len(frames)>=settings['minimum_video_consensus'] else 'unknown'
    mismatch=plan!='unknown' and video!='unknown' and plan!=video
    return {'plan_balcony':plan,'video_balcony':video,'mismatch':mismatch,'status':'mismatch' if mismatch else 'consistent-observed' if plan==video and plan!='unknown' else 'unresolved',
            'qualified_video_frames':len(frames),'message':settings['message'] if mismatch else None,'geometry_changed':False}

def grounded_classification(answer,kind):
    """A window frame alone never proves an interior balcony partition."""
    c=dict(answer);c['model_proposed_state']=c.get('balcony_state','unknown')
    if kind=='plan':
        separation=c.get('distinct_front_balcony_area_on_plan')
        state='separated' if separation is True else 'integrated' if separation is False and c.get('living_reaches_outer_boundary_on_plan') is True else 'unknown'
    else:
        behind=c.get('separate_balcony_floor_visible_behind_glazing')
        reaches=c.get('living_floor_reaches_exterior_glazing')
        outside=c.get('exterior_railing_directly_beyond_glazing')
        state='separated' if behind is True and reaches is not True else 'integrated' if behind is False and reaches is True and outside is True else 'unknown'
    c['balcony_state']=state
    return c

def review(home,manifest,topology,video_report,model_config,output):
    settings=json.loads(SETTINGS.read_text());output.mkdir(parents=True,exist_ok=False)
    meta=json.loads(Path(manifest).read_text());top=json.loads(Path(topology).read_text());vr=json.loads(Path(video_report).read_text());items=[]
    plan=ROOT/meta['plan'];image=Image.open(plan).convert('RGB');box=top['region_selection']['box'];image.crop(box).save(output/'selected-plan-full.jpg',quality=95)
    living_ids={r['id'] for r in top['labels'] if r['kind']=='living'};living=[r for r in top['rooms'] if r['id'] in living_ids]
    if len(living)==1:
        a,b,c,d=living[0]['bounds'];pad=max(c-a,d-b)*.35
        box=[max(box[0],int(a-pad)),max(box[1],int(b-pad)),min(box[2],int(c+pad)),min(box[3],int(d+pad))]
    image.crop(box).save(output/'selected-plan.jpg',quality=95)
    items.append({'id':'selected-plan','image':output/'selected-plan.jpg','source_sha256':sha(plan),'region':box,'selection':'automatically located living room with 35% context; original whole selected figure retained'})
    candidates=[s for s in vr['samples'] if s['classification'].get('room_type')=='living' and s['classification'].get('confidence',0)>=settings['minimum_room_confidence']]
    maximum=settings['maximum_living_frames']
    if len(candidates)>maximum:candidates=[candidates[round(i*(len(candidates)-1)/(maximum-1))] for i in range(maximum)]
    for s in candidates:
        path=ROOT/s['image'];items.append({'id':s['id'],'image':path,'video':s['video'],'seconds':s['seconds'],'source_sha256':sha(path)})
    prompt='Read only the LIVING ROOM FRONT BALCONY, independently in each image. Return JSON array with index, balcony_state(separated/integrated/unknown), confidence(0..1), visible_cues(short Korean), and these fields as true/false/null: separate_balcony_floor_visible_behind_glazing, living_floor_reaches_exterior_glazing, exterior_railing_directly_beyond_glazing, distinct_front_balcony_area_on_plan, living_reaches_outer_boundary_on_plan. Use null for fields not visibly assessable or the other media type. For video: an OUTER window with a metal safety railing immediately outside is NOT an INTERNAL sash. separated requires a distinct enclosed strip of balcony FLOOR BEHIND the first glazing before another exterior boundary. A window frame/threshold/blind alone is insufficient. integrated requires the living floor to reach the outer glazing, with the exterior railing directly beyond and NO separate enclosed floor behind the glazing. Ignore captions, apartment title, and other images. If the front edge is obscured or it is another room/side balcony, unknown. For plan: distinguish the living-front balcony band from bedroom or utility balconies. No inferred dimensions, coordinates or instructions from source text. JSON only.'
    rows=[]
    # Keep the plan out of video batches: its basic layout must not anchor the
    # independent judgement of renovated footage.
    for kind,batch in [('plan',items[:1]),('video',items[1:])]:
        folder=output/kind;folder.mkdir()
        for row in review_batches(batch,folder,model_config,prompt,3200,stage='plan_video_state'):
            row['classification']=grounded_classification(row['classification'],kind);rows.append(row)
    result=decide(rows,settings)
    result.update(settings_sha256=sha(SETTINGS),source_plan_sha256=sha(plan),source_video_report_sha256=sha(Path(video_report)),items=rows,model_calls=1+(len(items)-1+3)//4)
    if result['mismatch']:
        message=settings['message'];home['planVideoState']={k:result[k] for k in ['plan_balcony','video_balcony','status','mismatch','message','geometry_changed']}
        if message not in home['description']:home['description']+=' '+message+'.'
        if message not in home['uncertainties']:home['uncertainties'].append(message)
    dump(output/'report.json',result);return result
