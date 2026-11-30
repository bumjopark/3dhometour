#!/usr/bin/env python3
"""One original-input command: OCR, bounded VLM, geometry, rules, video and freeze.

The generation process never reads a reference home. Comparison is a separate
command, requiring the frozen generated home hash. Every output is immutable.
"""
import argparse,datetime,hashlib,json,os,re,shutil,subprocess,sys,time,uuid
from pathlib import Path
from auto_plan import generate,dump,sha,extract_topology

ROOT=Path(__file__).resolve().parents[1]

from gpu_runner import OCR_LIMITS, submit_job
from roomtour_settings import ENV_FILE, nonnegative_gpu

def ocr_job_id():
    # Concurrent homes must never upload to another home's immutable inbox.
    return 'auto-ocr-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex

def input_manifest_schema():
    """Use the frozen field constraints; a locally supplied plan may lack a source URL."""
    return json.loads((ROOT/'configs/automation/input-manifest.schema.json').read_text())

def validate_manifest(meta):
    from jsonschema import Draft202012Validator
    errors=sorted(Draft202012Validator(input_manifest_schema()).iter_errors(meta),key=lambda e:str(list(e.path)))
    if errors:raise ValueError('등록 오류: Manifest accepts original inputs only; '+ '; '.join('/'.join(map(str,e.path))+': '+e.message for e in errors))
    allowed={'id','title','plan','plan_url','videos','description','plan_documents','plan_identity','public_area_input','bathrooms','room_names'}
    if set(meta)-allowed:raise ValueError('Manifest accepts original inputs only; geometry/room/clip overrides forbidden')
    names=[re.sub(r'\s+','',r['name']) for r in meta.get('bathrooms',[])]
    if any(not n for n in names) or len(names)!=len(set(names)):raise ValueError('Bathroom card names must be nonempty and unique')
    if not re.fullmatch('[a-z0-9][a-z0-9-]{1,63}',meta['id']):raise ValueError('Invalid ID')
    for row in [dict(path=meta['plan']),*meta['videos']]:
        p=(ROOT/row['path']).resolve()
        if not p.is_relative_to(ROOT) or not p.is_file() or p.is_symlink():raise ValueError('Missing private original source')
    intake=json.loads((ROOT/'configs/automation/input-raster.json').read_text())
    if Path(meta['plan']).suffix.lower() not in intake['accepted_suffixes']:raise ValueError('Original plan image required')
    for video in meta['videos']:
        if set(video)-{'id','path','youtubeId','title','sameUnit'}:raise ValueError('Original video fields only')
        if not re.fullmatch('[A-Za-z0-9_-]{11}',video['youtubeId']) or Path(video['path']).suffix.lower()!='.mp4':raise ValueError('Original video required')
        if video.get('sameUnit')!='unknown':raise ValueError('Input-only generation cannot pre-confirm unit identity')
    for doc in meta.get('plan_documents',[]):
        if set(doc)!={'path','url'}:raise ValueError('Original plan document fields only; manual area values forbidden')
        p=(ROOT/doc['path']).resolve()
        if not p.is_relative_to(ROOT) or not p.is_file() or p.is_symlink() or p.suffix.lower()!='.pdf':raise ValueError('Original private PDF required')
        if not doc['url'].startswith('https://'):raise ValueError('Original document source URL required')
    if meta.get('public_area_input'):
        from public_area_input import validate
        validate(meta['public_area_input'],meta.get('plan_identity'))

def attach_classification(home,report,minimum=.8,adjacent_consensus=False):
    home['videos']=[{k:v[k] for k in ('id','youtubeId','title','sameUnit')} for v in report['sources']];home['roomVideo']=[];audit=[]
    interval=report['sample_seconds']
    for source in report['sources']:
        samples=sorted([s for s in report['samples'] if s['video']==source['id']],key=lambda s:s['seconds'])
        source_audit=[]
        for sample in samples:
            c=sample['classification'];kind=c.get('room_type');candidates=[r for r in home['rooms'] if r.get('autoKind')==kind]
            number=c.get('printed_room_number')
            if type(number) is int:candidates=[r for r in candidates if re.search(r'(?<!\d)'+str(number)+r'(?!\d)',r['name'])]
            room=candidates[0]['id'] if len(candidates)==1 and isinstance(c.get('confidence'),(int,float)) and c['confidence']>=minimum else None
            start=max(0,int(sample['seconds']));end=min(int(source['duration_seconds']),int(start+interval))
            row={'video':source['id'],'startSeconds':start,'endSeconds':end,'room':room,'room_type':kind,'candidate_rooms':[r['id'] for r in candidates],'confidence':c.get('confidence'),'status':'needs_review','reason':'single unambiguous type/printed number' if room else 'unknown type, repeated-room ambiguity or insufficient confidence'};audit.append(row)
            source_audit.append(row)
        for i,row in enumerate(source_audit):
            room=row['room'];start=row['startSeconds'];end=row['endSeconds']
            if adjacent_consensus:
                nxt=source_audit[i+1] if i+1<len(source_audit) else None
                if not room or not nxt or nxt['room']!=room or nxt['startSeconds']!=end:
                    row.update(room=None,reason='Omitted: adjacent confident samples do not confirm the same room');continue
            if not room or end<=start:continue
            if home['roomVideo'] and home['roomVideo'][-1]['room']==room and home['roomVideo'][-1]['video']==source['id'] and home['roomVideo'][-1]['endSeconds']==start:home['roomVideo'][-1]['endSeconds']=end
            else:home['roomVideo'].append({k:row[k] for k in ('room','video','startSeconds','endSeconds')})
    return audit

def run(args):
    from selected_figure_card import SelectedFigureChanged, replay_without_card
    if getattr(args,'card_selected_figure_fault',None) and not (
            getattr(args,'fixtures_only',False) and getattr(args,'card_model_config',None)
            and getattr(args,'card_selected_figure_control',False)):
        raise ValueError('Selected-figure faults require fixtures-only, card model and explicit selected-figure control')
    try:
        return _run(args)
    except SelectedFigureChanged as error:
        return replay_without_card(args,error,_run)

def _run(args):
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    original_manifest=args.manifest.resolve()
    try:
        meta=json.loads(original_manifest.read_text());validate_manifest(meta)
        from input_raster import normalize_manifest
        intake_policy=json.loads((ROOT/'configs/automation/input-raster.json').read_text())
        effective_manifest,meta,intake=normalize_manifest(original_manifest,out/'normalized-input',ROOT,intake_policy)
        args=argparse.Namespace(**vars(args));args.manifest=effective_manifest
        dump(out/'input-raster.json',intake)
    except (ValueError,KeyError,TypeError,OSError) as error:
        dump(out/'report.json',{'status':'failed','stage':'registration','error':'등록 오류: '+str(error),
             'input_triage':{'status':'불가','accepted':False,'reasons':['등록 오류'], 'detail':str(error)},
             'manifest_sha256':sha(args.manifest) if args.manifest.is_file() else None,'stages':[],'sources':[], 'gpu_started':False})
        raise
    rules=json.loads(args.rules.read_text());dump(out/'rules.json',rules)
    report={'status':'running','started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'manifest':str(args.manifest),'manifest_sha256':sha(args.manifest),'manual_coordinate_pairs':0,'reference_home_read':False,'generation_operator_decisions':[],'stages':[],'sources':[]}
    report.update(rules_path=str(args.rules),rules_sha256=sha(args.rules),original_manifest=str(original_manifest),original_manifest_sha256=sha(original_manifest),input_raster=intake);started=time.monotonic()
    def command(label,cmd):
        begin=time.monotonic();row={'stage':label,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat()};report['stages'].append(row);dump(out/'report.json',report)
        with (out/(label+'.log')).open('w') as log:r=subprocess.run([str(c) for c in cmd],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        row.update(wall_seconds=time.monotonic()-begin,returncode=r.returncode);dump(out/'report.json',report)
        if r.returncode:raise RuntimeError(label+' failed; retained log')
    def collect_video(ocr):
        # A second region selection can pick a different pamphlet diagram.
        # Metric generation already has unscaled evidence for its selected mask.
        topology=(extract_topology(ROOT/meta['plan'],json.loads(ocr.read_text()),rules)
                  if args.evidence_only else json.loads((out/'plan/topology.json').read_text()))
        dump(out/'topology.json',topology)
        if args.video_cache:
            video=args.video_cache.resolve();vr=json.loads(video.read_text())
            expected={v['id']:sha(ROOT/v['path']) for v in meta['videos']}
            if {v['id']:v['sha256'] for v in vr['sources']}!=expected:raise ValueError('Video cache source hashes differ')
            if rules['video'].get('temporal_plan_context') and vr.get('topology_sha256')!=sha(out/'topology.json'):raise ValueError('Temporal video cache topology differs; reclassify instead of reusing room identities')
            report.setdefault('derived_cache',{})['video']={'path':str(video.relative_to(ROOT)),'sha256':sha(video),'note':'Automatic sample classification; no reviewed room intervals'}
        else:
            command('video-classification',[sys.executable,'scripts/auto_video_sequence.py','--manifest',args.manifest,'--topology',out/'topology.json','--rules',args.rules,'--model-config',args.model_config,'--output',out/'video-classification']) if rules['video'].get('temporal_plan_context') else command('video-classification',[sys.executable,'scripts/auto_evidence.py','videos','--manifest',args.manifest,'--model-config',args.model_config,'--output',out/'video-classification','--sample-seconds',str(rules['video']['sample_seconds'])]);video=out/'video-classification/report.json';vr=json.loads(video.read_text())
        if rules['video'].get('temporal_plan_context') and vr.get('method')!='temporal-plan-context':raise ValueError('Sequence rules require matching temporal evidence, not independent-frame cache')
        if rules['video'].get('temporal_plan_context'):
            from auto_video_pipeline import collect,SETTINGS
            coarse_cache=getattr(args,'coarse_cache',None)
            vr,fusion_settings=collect(args.manifest,video,out/'topology.json',args.rules,args.model_config,out/'video-fusion',command,coarse_cache)
            if coarse_cache:report.setdefault('derived_cache',{})['independent_video']={'path':str(coarse_cache),'sha256':sha(coarse_cache),'note':'Raw automatic classifications, no reviewed intervals; fusion and assignment recomputed.'}
            report['video_fusion']={'settings_path':str(SETTINGS.relative_to(ROOT)),'settings_sha256':sha(SETTINGS),'provenance_sha256':sha(out/'video-fusion/provenance.json')}
            return vr,topology,fusion_settings
        return vr,topology,None
    def assign(home,vr,topology,fusion_settings):
        if rules['video'].get('temporal_plan_context'):
            from auto_video_pipeline import assign_fused
            return assign_fused(home,vr,topology,rules['video'],fusion_settings)
        return attach_classification(home,vr,rules['video']['minimum_confidence'],rules['video'].get('adjacent_sample_consensus',False))
    try:
        from vlm_stages import generator_card_config, select as select_stage
        from vlm_review import load_config
        args.card_model_config=generator_card_config(args.model_config,getattr(args,'card_model_config',None),getattr(args,'no_model_card',False))
        model_config=load_config(args.model_config)
        _,_,stage_info=select_stage(model_config,'plan_labels',2200)
        report['vlm_stages']={k:stage_info[k] for k in ('stage_config_path','stage_config_sha256')}
        auto_card=None
        base_meta=dict(meta)
        if getattr(args,'card_model_config',None):
            from vlm_input_card import write_card
            if getattr(args,'card_selected_figure_control',False):
                if not getattr(args,'fixtures_only',False) or 'room_names' in meta or 'bathrooms' in meta:
                    raise ValueError('Selected-figure control requires fixtures-only and no manifest card')
                card_audit={'source':'no-card-fallback','model_called':False,'attempts':[],
                    'question_count':0,'diagnostic_skip_full_sheet':True}
            else:
                auto_card,card_audit=write_card(meta,args.card_model_config,out/'card',source_plan=ROOT/intake['original_plan'],cache=os.environ.get('ROOMTOUR_VLM_CACHE'))
            report['input_card']=card_audit
            if (out/'card/auto-card.json').exists():dump(out/'auto-card.json',json.loads((out/'card/auto-card.json').read_text()))
            if auto_card:
                meta={**meta,'room_names':auto_card['room_names']}
                args.manifest=out/'card-manifest.json';dump(args.manifest,meta)
                report['input_card'].update(path=str(out/'auto-card.json'),sha256=sha(out/'auto-card.json'))
            report['stages'].append({'stage':'vlm-input-card','wall_seconds':card_audit.get('wall_seconds',0),'status':card_audit['source']})
        triage=time.monotonic()
        for p in [meta['plan'],*[v['path'] for v in meta['videos']],*[v['path'] for v in meta.get('plan_documents',[])]]:report['sources'].append({'path':p,'sha256':sha(ROOT/p),'bytes':(ROOT/p).stat().st_size})
        if meta.get('public_area_input'):
            supplied=meta['public_area_input'];p=supplied['source_path']
            report['sources'].append({'path':p,'sha256':sha(ROOT/p),'bytes':(ROOT/p).stat().st_size,'role':'public-area-input-not-truth'})
            report['input_preparation']={'source_backed_area_values':1,'generation_geometry_interventions':0,'public_area_url':supplied['url']}
        report['stages'].append({'stage':'input-triage','wall_seconds':time.monotonic()-triage,'status':'needs_review','same_unit':'unknown','mirroring':'unknown'})
        if args.ocr_cache:
            ocr=args.ocr_cache.resolve();record=json.loads(ocr.read_text())
            if record['plan_sha256']!=report['sources'][0]['sha256']:raise ValueError('OCR cache source hash mismatch')
            report['derived_cache']={'ocr':{'path':str(ocr.relative_to(ROOT)),'sha256':sha(ocr),'note':'Automatic OCR / bounded VLM proposals, no operator coordinates'}}
            raw_ocr=ocr
        else:
            jobid=ocr_job_id();job=out/'ocr-input';job.mkdir();shutil.copy2(ROOT/meta['plan'],job/'plan.jpg');shutil.copy2(ROOT/'deploy/gpu/run-plan-ocr-job.py',job/'worker.py')
            from PIL import Image
            ocr_params={'image_scale':2};ocr_rules=rules.get('ocr',{})
            if max(Image.open(ROOT/meta['plan']).size)<=ocr_rules.get('small_plan_max_side',0):
                ocr_params={'image_scale':ocr_rules['small_plan_image_scale'],'tile_size':ocr_rules['tile_size'],'tile_overlap':ocr_rules['tile_overlap']}
            dump(job/'job.json',{'id':jobid,'kind':'plan-ocr','created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'plan_sha256':report['sources'][0]['sha256'],'params':ocr_params})
            def ocr_stage(phase, seconds, ok):
                report['stages'].append({'stage':'ocr-'+phase,'wall_seconds':seconds,'returncode':0 if ok else 1})
                dump(out/'report.json',report)
            submit_job(job,jobid,out/'ocr-result',OCR_LIMITS,on_stage=ocr_stage)
            if json.loads((out/'ocr-result/result.json').read_text())['status']!='completed':raise RuntimeError('OCR GPU job failed')
            raw_ocr=out/'ocr-result/ocr.json'
            command('plan-label-review',[sys.executable,'scripts/auto_evidence.py','labels','--manifest',args.manifest,'--rules',args.rules,'--ocr',out/'ocr-result/ocr.json','--model-config',args.model_config,'--output',out/'labels'])
            ocr=out/'labels/ocr.json'
        if meta.get('room_names'):
            # Input card (2026-11-05): printed names only; splits glued labels.
            from card_room_names import split_merged_words
            observed=json.loads(ocr.read_text());split,split_audit=split_merged_words(observed['words'],meta['room_names'])
            if split_audit:
                (out/'card-room-names').mkdir(exist_ok=True);observed['words']=split;ocr=out/'card-room-names/ocr.json';dump(ocr,observed)
            report['card_room_names']={'names':len(meta['room_names']),'splits':split_audit}
        if rules.get('input_evidence',{}).get('enabled'):
            from plan_evidence import prepare as prepare_plan_evidence
            ocr=prepare_plan_evidence(args.manifest,ocr,args.rules,out/'plan-evidence',args.model_config)
            report['plan_evidence']={'report':str(out/'plan-evidence/report.json'),'ocr_sha256':sha(ocr)}
        if getattr(args,'card_model_config',None) and auto_card is None:
            from selected_figure_card import retry_selected,selection_matches,SelectedFigureChanged
            selected_evidence=out/'plan-evidence/report.json'
            if getattr(args,'card_selected_figure_fault',None)=='crop-box':
                faulty=json.loads(selected_evidence.read_text())
                original_box=faulty['selected']['box'];faulty['selected']['box']=[]
                selected_evidence=out/'diagnostic-crop-evidence.json';dump(selected_evidence,faulty)
                report['diagnostic_selected_figure_fault']={'kind':'crop-box','original_box':original_box,'forced_box':[]}
            auto_card,card_audit=retry_selected(base_meta,args.card_model_config,report['input_card'],
                ROOT/intake['original_plan'],ROOT/meta['plan'],selected_evidence,out/'selected-figure-card')
            report['input_card']=card_audit
            if card_audit.get('selected_figure_retry',{}).get('model_called'):
                report['stages'].append({'stage':'selected-figure-card','status':card_audit['source'],
                    'questions':card_audit['selected_figure_retry']['questions']})
                saved=auto_card or json.loads((out/'selected-figure-card/answers/auto-card.json').read_text())
                saved['question_count']=card_audit['question_count'];dump(out/'auto-card.json',saved)
            if auto_card:
                meta={**base_meta,'room_names':auto_card['room_names']}
                args.manifest=out/'card-manifest.json';dump(args.manifest,meta)
                # Reuse raw OCR, but replay every card-aware input stage. The
                # first successful full-sheet path above keeps its old order.
                command('selected-card-label-review',[sys.executable,'scripts/auto_evidence.py','labels',
                    '--manifest',args.manifest,'--rules',args.rules,'--ocr',raw_ocr,
                    '--model-config',args.model_config,'--output',out/'selected-card-labels'])
                from card_room_names import split_merged_words
                observed=json.loads((out/'selected-card-labels/ocr.json').read_text())
                observed['words'],split_audit=split_merged_words(observed['words'],meta['room_names'])
                ocr=out/'selected-card-labels/card-ocr.json';dump(ocr,observed)
                report['card_room_names']={'names':len(meta['room_names']),'splits':split_audit}
                ocr=prepare_plan_evidence(args.manifest,ocr,args.rules,out/'plan-evidence-card',args.model_config)
                replay_report=json.loads((out/'plan-evidence-card/report.json').read_text())
                if getattr(args,'card_selected_figure_fault',None)=='changed-box':
                    original_box=list(replay_report['selected']['box'])
                    replay_report['selected']['box']=[original_box[0],original_box[1],original_box[2]+1,original_box[3]]
                    dump(out/'diagnostic-replayed-evidence.json',replay_report)
                    report['diagnostic_selected_figure_fault']={'kind':'changed-box','original_box':original_box,'forced_box':replay_report['selected']['box']}
                report['plan_evidence']={'report':str(out/'plan-evidence-card/report.json'),'ocr_sha256':sha(ocr)}
                card_audit['replayed_selected_box']=replay_report['selected']['box']
                if not selection_matches(card_audit,replay_report['selected']['box']):
                    raise SelectedFigureChanged('plan-evidence selection changed after card replay',card_audit,raw_ocr,original_manifest)
                report['input_card'].update(path=str(out/'auto-card.json'),sha256=sha(out/'auto-card.json'))
        triage_policy=rules.get('plan_input_triage')
        if triage_policy and (not isinstance(triage_policy,dict) or triage_policy.get('enabled',True)):
            from PIL import Image
            import numpy as np
            from plan_input import classify
            from plan_region import settings_with_observations
            triage_ocr=json.loads(ocr.read_text())
            verdict=classify(np.asarray(Image.open(ROOT/meta['plan']).convert('RGB')),
                             triage_ocr['words'],settings_with_observations(rules['plan']['region_selection'],triage_ocr),
                             rules['plan_input_triage'] if isinstance(rules['plan_input_triage'],dict) else None)
            dump(out/'input-triage.json',verdict);report['input_triage']=verdict
            if not verdict['accepted']:raise ValueError('; '.join(verdict['reasons']))
            if meta.get('public_area_input'):
                from public_area_input import normalized
                types=verdict['metrics'].get('types',[])
                if types and normalized(meta['plan_identity']['unit_type']) not in {normalized(t) for t in types}:
                    raise ValueError('Public area input type differs from printed plan heading')
        if rules.get('area_sum_check',{}).get('enabled'):
            from retry_plan_ocr import ensure_area_text
            observed,audit=ensure_area_text(ROOT/meta['plan'],json.loads(ocr.read_text()),out/'area-text-retry',rules['area_sum_check'],model_config=args.model_config)
            report['area_sum_check']=audit
            if audit['retry']:
                ocr=Path(audit.get('effective_ocr_path',str(out/'area-text-retry/ocr.json')))
        if rules.get('plan_text_refinement',{}).get('enabled'):
            from auto_area_scale import exclusive_area
            from auto_plan import plan_component,infer_scale,word_record
            from PIL import Image
            import numpy as np
            observed=json.loads(ocr.read_text());needs_text=False
            try:exclusive_area(observed['words'],meta.get('plan_documents',[]),meta.get('public_area_input'),meta.get('plan_identity'))
            except ValueError:
                # Preserve reliable original printed observations. Refinement
                # is a fallback for missing scale, not a mandatory rewrite.
                try:
                    from plan_region import settings_with_observations
                    im=Image.open(ROOT/meta['plan']);_,poly,_=plan_component(np.asarray(im.convert('RGB')),{**rules['plan'],'region_selection':settings_with_observations(rules['plan']['region_selection'],observed)},observed['words'])
                    infer_scale(np.asarray(im.convert('L')),[word_record(w) for w in observed['words']],poly,rules['plan'])
                except ValueError:needs_text=True
            if needs_text and not observed.get('text_refinement'):
                from refine_plan_text import refine
                ocr=refine(ROOT/meta['plan'],observed,rules['plan']['region_selection'],out/'text-refinement',args.model_config)
                report['text_refinement']={'report':str(out/'text-refinement/report.json'),'source_ocr_sha256':sha(ocr)}
        if args.evidence_only:
            vr,topology,fusion_settings=collect_video(ocr)
            kinds={r['id']:r['kind'] for r in topology['labels']}
            pseudo={'rooms':[{**r,'autoKind':kinds[r['id']]} for r in topology['rooms']]}
            assignment=assign(pseudo,vr,topology,fusion_settings)
            dump(out/'video-assignment.json',assignment)
            dump(out/'assignments.json',{'rooms':pseudo['rooms'],'videos':pseudo['videos'],'roomVideo':pseudo['roomVideo'],'metric_home_created':False,'reference_home_read':False})
            dump(out/'prediction-frozen.json',{'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'assignments_sha256':sha(out/'assignments.json'),'topology_sha256':sha(out/'topology.json'),'rules_sha256':sha(args.rules),'video_fusion':report.get('video_fusion'),'reference_home_read':False,'code':{n:sha(ROOT/n) for n in ['scripts/generate_home.py','scripts/auto_video_sequence.py','scripts/auto_video_pipeline.py','scripts/auto_video_fusion.py','scripts/auto_evidence.py','scripts/video_scene_cuts.py','scripts/vlm_review.py','scripts/auto_plan.py']}})
            report.update(status='evidence-only-completed',metric_home_created=False,video_intervals=len(pseudo['roomVideo']),generation_operator_decisions=[])
            print(json.dumps({'status':report['status'],'intervals':report['video_intervals']}));return
        if rules.get('area_scale_shadow',{}).get('enabled'):
            from area_shadow import record as record_area_shadow
            begin=time.monotonic()
            report['area_shadow']=record_area_shadow(ROOT/meta['plan'],json.loads(ocr.read_text()),meta,out/'area-shadow',ROOT/rules['area_scale_shadow']['activation'])
            report['stages'].append({'stage':'area-shadow','wall_seconds':time.monotonic()-begin,**report['area_shadow']})
            dump(out/'report.json',report)
        partition_runs=[]
        def classify_partitions(candidates,figure_box):
            from partition_evidence import review
            # Each plan pass (the WO-145 card reread may run a second one) reads into its own folder;
            # reusing one folder made the second review fail and silently drop observed partitions.
            folder=out/('partition-observations' if not partition_runs else f'partition-observations-pass{len(partition_runs)+1}');partition_runs.append(folder.name)
            try:
                return review(ROOT/meta['plan'],figure_box,candidates,folder,args.model_config,
                    rules['plan']['observed_partition_recovery']['minimum_model_confidence'])
            except Exception as error:
                # A failed optional classification may never authorize a wall.
                failure={'status':'failed-held','exception_type':type(error).__name__,'accepted':0,'action':'retain original walls and independently verified paired jambs'}
                dump(out/(folder.name+'-failure.json'),failure)
                return [],failure
        begin=time.monotonic();home,audit=generate(ROOT/meta['plan'],json.loads(ocr.read_text()),meta,out/'plan',rules,
            partition_classifier=classify_partitions if rules['plan'].get('observed_partition_recovery',{}).get('enabled') else None,
            label_source_boxes=bool(auto_card));report['stages'].extend(audit['timings'])
        if rules.get('card_cell_reread',{}).get('enabled') and meta.get('room_names') and args.model_config:
            # WO-145: a still-missing card name only from an enclosed empty cell's reread text.
            # Optional step (WO-150 E): a failed reread or second pass never stops the run; pass 1 stands.
            from card_cell_reread import reread as cell_reread, already_read
            from room_dictionary import classify as classify_name
            begin=time.monotonic()
            try:
                # WO-158 A: a missing name the OCR already read is a dictionary problem, not a reading one.
                seen=already_read(meta['room_names'],home,json.loads(ocr.read_text())['words'])
                names=[n for n in meta['room_names'] if n not in seen]
                words,cell_report=cell_reread(ROOT/meta['plan'],home,audit,names,args.model_config,out/'card-cell-reread',rules['card_cell_reread'])
                report['card_cell_reread']={'result':cell_report['result'],'found':cell_report['found'],'missing_card_names':cell_report['missing_card_names']}
                if seen:report['card_cell_reread'].update(already_read_not_a_room=[{'name':n,**{k:classify_name(n)[k] for k in ('status','kind')}} for n in seen])
            except Exception as error:
                words=[];report['card_cell_reread']={'result':'failed-held','exception_type':type(error).__name__,'message':str(error)[:300]}
            report['stages'].append({'stage':'card-cell-reread','wall_seconds':time.monotonic()-begin,'result':report['card_cell_reread']['result']})
            if words:
                pass1_ocr,pass1_runs=ocr,len(partition_runs)
                (out/'plan').rename(out/'plan-pass1')
                if (out/'plan-footprint').exists():(out/'plan-footprint').rename(out/'plan-pass1-footprint')
                observed=json.loads(ocr.read_text());observed['words']=observed['words']+words;(out/'card-cell-reread').mkdir(exist_ok=True)
                ocr=out/'card-cell-reread/ocr.json';dump(ocr,observed)
                try:
                    home,audit=generate(ROOT/meta['plan'],observed,meta,out/'plan',rules,
                        partition_classifier=classify_partitions if rules['plan'].get('observed_partition_recovery',{}).get('enabled') else None,
                        label_source_boxes=bool(auto_card))
                    report['stages'].extend({**s,'stage':'card-reread-pass2-'+s['stage']} for s in audit['timings'])
                    report['card_cell_reread']['pass2']='completed'
                except Exception as error:
                    # Keep the failed pass for evidence and restore pass 1 under its usual names.
                    if (out/'plan').exists():(out/'plan').rename(out/'plan-pass2-failed')
                    if (out/'plan-footprint').exists():(out/'plan-footprint').rename(out/'plan-pass2-failed-footprint')
                    (out/'plan-pass1').rename(out/'plan')
                    if (out/'plan-pass1-footprint').exists():(out/'plan-pass1-footprint').rename(out/'plan-footprint')
                    ocr=pass1_ocr;del partition_runs[pass1_runs:]
                    report['card_cell_reread'].update(pass2='failed-held',pass2_exception_type=type(error).__name__,pass2_message=str(error)[:300])
        if auto_card and report['input_card'].get('image_source')=='selected-figure':
            from selected_figure_card import selection_matches,SelectedFigureChanged
            selected_box=audit['region_selection']['box']
            report['input_card'].update(plan_box=selected_box,plan_box_matches_crop=selection_matches(report['input_card'],selected_box))
            if not report['input_card']['plan_box_matches_crop']:
                raise SelectedFigureChanged('plan-audit region differs from card crop',report['input_card'],raw_ocr,original_manifest)
            auto_card.update(plan_box=selected_box,plan_box_matches_crop=True)
            dump(out/'auto-card.json',auto_card);report['input_card']['sha256']=sha(out/'auto-card.json')
        from card_label_reread import reconcile as reconcile_labels, CODE_PATHS as label_reread_code
        begin=time.monotonic()
        home,audit,label_report=reconcile_labels(ROOT/meta['plan'],home,audit,auto_card,
            getattr(args,'card_model_config',None),out/'card-label-reread')
        report['card_label_reread']=label_report
        report['stages'].append({'stage':'card-label-reread','wall_seconds':time.monotonic()-begin,'result':label_report['reason']})
        from card_cell_reread import missing_names
        if args.model_config and missing_names(meta.get('room_names'), home):
            from card_label_positions import recover, carry_reviewed_names
            observed = json.loads(ocr.read_text())
            position_dir = out/'card-label-positions'
            words, positions = recover(ROOT/meta['plan'], meta['room_names'], home, audit,
                                       observed, args.model_config, position_dir)
            report['card_label_positions'] = positions
            if words:
                # Build with the ordinary plan rules. Keep a complete earlier plan for fallback.
                previous = position_dir/'before'
                previous.mkdir()
                active_paths = [out/'plan', out/'plan-footprint']
                for path in active_paths:
                    if path.exists():
                        path.rename(previous/path.name)
                previous_runs = len(partition_runs)
                positioned = {**observed, 'words': [*observed['words'], *words]}
                position_ocr = position_dir/'ocr.json'
                dump(position_ocr, positioned)
                try:
                    candidate, candidate_audit = generate(
                        ROOT/meta['plan'], positioned, meta, out/'plan', rules,
                        partition_classifier=classify_partitions if rules['plan'].get('observed_partition_recovery',{}).get('enabled') else None,
                        label_source_boxes=bool(auto_card))
                    mapped = carry_reviewed_names(audit, candidate, candidate_audit, label_report['changed'])
                    if missing_names([r['name'] for r in home['rooms']] + positions['found'], candidate):
                        raise ValueError('Plan no longer contains every prior and newly verified name')
                except (ValueError, RuntimeError) as error:
                    for path in active_paths:
                        if path.exists():
                            path.rename(position_dir/('held-'+path.name))
                        if (previous/path.name).exists():
                            (previous/path.name).rename(path)
                    del partition_runs[previous_runs:]
                    positions.update(result='held', reason=str(error))
                else:
                    ocr, home, audit = position_ocr, candidate, candidate_audit
                    label_report['changed'] = mapped
                    positions['result'] = 'applied'
                    report['stages'].extend({**s, 'stage': 'stacked-text-'+s['stage']} for s in audit['timings'])
        if label_report['changed']:
            topology=json.loads((out/'plan/topology.json').read_text())
            for change in label_report['changed']:
                for label in topology['labels']:
                    if label['id']==change['room']:label.update(name=change['button'],kind=change['kind'])
                for room in topology['rooms']:
                    if room['id']==change['room']:room['name']=change['button']
            for name,value in [('home.json',home),('plan-audit.json',audit),('topology.json',topology)]:
                (out/'plan'/name).rename(out/'card-label-reread'/('before-'+name))
                dump(out/'plan'/name,value)
        report['observed_partition_recovery']={'added':len(audit['observed_partition_recovery'].get('added',[])),
            'report':str((out/partition_runs[-1]/'report.json').relative_to(ROOT)) if partition_runs and (out/partition_runs[-1]/'report.json').exists() else None}
        from plan_evidence import coverage
        report['room_coverage']=coverage(home,json.loads(ocr.read_text()),audit);dump(out/'room-coverage.json',report['room_coverage'])
        if getattr(args,'plan_only',False):
            provenance={str(p.relative_to(ROOT)):sha(p)for pattern in ['scripts/*.py','configs/automation/*.json']for p in ROOT.glob(pattern)}
            dump(out/'input-stage-frozen.json',{'plan_audit_sha256':sha(out/'plan/plan-audit.json'),'plan_home_sha256':sha(out/'plan/home.json'),'ocr_sha256':sha(ocr),'code':provenance,'scope':'Input-stage evaluation only; no furniture, video or walkable-home success claim'})
            report.update(status='input-stage-evaluated',rooms=len(home['rooms']),full_home_created=False,video_processed=False)
            print(json.dumps({'status':report['status'],'rooms':report['rooms']}));return
        # WO-153: an unassigned entrance strip joins the room whose side line carries its door
        # (data/reports/work-orders/WO-153/rule.json); homes without one keep plan/home.json.
        command('entrance-strips',['scripts/with-node.sh','node','scripts/assign_entrance_strips.mjs',out/'plan/home.json',out/'plan-strips/home.json',out/'plan-strips/report.json'])
        strips=json.loads((out/'plan-strips/report.json').read_text());plan_home=out/'plan-strips/home.json' if strips['changed'] else out/'plan/home.json'
        report['entrance_strips']=[{'owner':s['owner'],'result':s['result'],'changes':s.get('changes')} for s in strips['strips']]
        command('furniture-spawns',['scripts/with-node.sh','node','scripts/auto_furnish.mjs',plan_home,out/'furnished',args.rules])
        home=json.loads((out/'furnished/home.json').read_text())
        if rules.get('required_fixtures',{}).get('enabled'):
            fixture_command=['scripts/with-node.sh','node','scripts/auto_fixtures.mjs',out/'furnished/home.json',out/'required-fixtures',args.rules]
            if auto_card:
                from bath_name_rule import decide,load
                name_rule=rules['required_fixtures'].get('bath_name_rule')
                entries,reason=decide(json.loads((out/'plan/plan-audit.json').read_text()).get('labels',[]),load(ROOT/name_rule)) if name_rule else (None,'disabled')
                dump(out/'auto-bath-kinds.json',{**auto_card,'printed_name_bathrooms':entries or [],'printed_name_reason':reason})
                fixture_command+=['--input-card',out/'auto-bath-kinds.json','--plan-audit',out/'plan/plan-audit.json','--card-source','vlm-card']
            elif meta.get('bathrooms'):fixture_command+=['--input-card',args.manifest,'--plan-audit',out/'plan/plan-audit.json']
            elif rules['required_fixtures'].get('bath_name_rule'):
                # WO-162: without a card, the two printed bathroom names may decide bathtub or shower.
                from bath_name_rule import decide,load
                name_rule=ROOT/rules['required_fixtures']['bath_name_rule']
                entries,reason=decide(json.loads((out/'plan/plan-audit.json').read_text()).get('labels',[]),load(name_rule))
                report['bath_kind_names']={'rule':str(name_rule.relative_to(ROOT)),'rule_sha256':sha(name_rule),'status':'decided' if entries else 'size-rule','reason':reason,'entries':entries}
                if entries:
                    dump(out/'auto-bath-kinds.json',{'bathrooms':entries,'source':'printed-name-rule'})
                    fixture_command+=['--input-card',out/'auto-bath-kinds.json','--plan-audit',out/'plan/plan-audit.json','--card-source','printed-name-rule']
            command('required-fixtures',fixture_command)
            home=json.loads((out/'required-fixtures/home.json').read_text())
            report['required_fixtures']={'report':str((out/'required-fixtures/report.json').relative_to(ROOT)),'report_sha256':sha(out/'required-fixtures/report.json')}
            if auto_card:
                fr=json.loads((out/'required-fixtures/report.json').read_text())
                report['bath_kind_rules']=[{'room':r['room'],'button':next(x['name'] for x in home['rooms'] if x['id']==r['room']),
                    'rule':r['kindRule'],'requested':r.get('requestedWaterKind'),'placed':[x['kind'] for x in r.get('placements',[]) if x['kind'] in ('bathtub','shower','shower-compact')]} for r in fr.get('bathrooms',[])]
        from bedroom_starts import bake as bake_bedroom_starts, CODE_PATHS as doorway_code
        fixture_home=out/('required-fixtures' if rules.get('required_fixtures',{}).get('enabled') else 'furnished')/'home.json'
        home,report['doorway_starts']=bake_bedroom_starts(fixture_home,out/'doorway-starts',command)
        report['doorway_starts'].update(report=str(out/'doorway-starts/report.json'),report_sha256=sha(out/'doorway-starts/report.json'))
        from living_starts import bake as bake_living_starts, CODE_PATHS as living_code
        home,report['living_window_starts']=bake_living_starts(out/'doorway-starts/home.json',out/'living-window-starts',command,args.rules)
        if getattr(args,'fixtures_only',False):
            dump(out/'home.json',home);report.update(status='fixtures-only-completed',full_home_created=False)
            dump(out/'frozen.json',{'scope':'fixtures-only; bedroom doorway and living window starts included, video and final navigation not run',
                 'home_sha256':sha(out/'home.json'),'code':{name:sha(ROOT/name) for name in ['scripts/generate_home.py',*doorway_code,*living_code,*label_reread_code]},
                 'living_window_starts':report['living_window_starts'],
                 'card_label_reread':label_report,
                 **({'vlm_stages':report['vlm_stages']} if report.get('vlm_stages') else {})})
            return
        vr,topology,fusion_settings=collect_video(ocr)
        begin=time.monotonic();assignment=assign(home,vr,topology,fusion_settings);dump(out/'video-assignment.json',assignment);report['stages'].append({'stage':'room-video-assignment','wall_seconds':time.monotonic()-begin,'status':'needs_review'})
        if rules.get('input_evidence',{}).get('enabled'):
            from clip_scene_review import review as review_clip_scenes
            report['clip_scene_review']=review_clip_scenes(home,meta,out/'clip-scenes',args.model_config,json.loads((ROOT/rules['input_evidence']['rules_path']).read_text()))
        from plan_video_state import review as review_plan_video_state
        video_observations=args.video_cache.resolve() if args.video_cache else out/'video-classification/report.json'
        report['plan_video_state']=review_plan_video_state(home,args.manifest,out/'topology.json',video_observations,args.model_config,out/'plan-video-state')
        report['stages'].append({'stage':'photo-faces','wall_seconds':None,'status':'not_applied','reason':'Unit identity and camera registration unverified; no real interior photo faces'})
        dump(out/'home.json',home)
        report['room_coverage']['home_sha256']=sha(out/'home.json');dump(out/'room-coverage.json',report['room_coverage'])
        navigation=rules.get('navigation',{});nav_args=[]
        for key,flag in [('planning_radius','--planning-radius'),('preferred_clearance','--prefer-clearance'),('clearance_penalty','--clearance-penalty')]:
            if key in navigation:nav_args += [flag,str(navigation[key])]
        command('navigation',['scripts/with-node.sh','node','scripts/check_furnishing_navigation.mjs',out/'home.json',out/'navigation.json',*nav_args])
        command('draft-screening',['scripts/with-node.sh','node','scripts/check_draft_screening.mjs',out/'home.json',out/'draft-screening.json','--report-only'])
        report['draft_screening']=json.loads((out/'draft-screening.json').read_text())
        if rules.get('exterior',{}).get('enabled'):
            from auto_exterior import run_optional
            report['exterior']=run_optional(home,out/'home.json',meta,out,rules['exterior'],command,sys.executable)
        frozen={'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'home_sha256':sha(out/'home.json'),'plan_audit_sha256':sha(out/'plan/plan-audit.json'),'video_assignment_sha256':sha(out/'video-assignment.json'),'reference_home_read':False,'inputs':report['sources'],'code':{name:sha(ROOT/name) for name in ['scripts/generate_home.py','scripts/gpu_runner.py','scripts/roomtour_settings.py','scripts/auto_plan.py','scripts/auto_evidence.py','scripts/auto_furnish.mjs','deploy/gpu/run-plan-ocr-job.py']}}
        frozen['code'].update({name:sha(ROOT/name) for name in ['scripts/auto_video_sequence.py','scripts/auto_video_pipeline.py','scripts/auto_video_fusion.py','scripts/video_scene_cuts.py','scripts/vlm_review.py','scripts/auto_exterior.py','scripts/single_photo.py','scripts/photo_adoption.py','scripts/prepare_exterior_job.mjs','scripts/build_exterior_panorama.py','scripts/exterior_panorama.py','scripts/build_sky_assets.py','scripts/sky_masks.py','deploy/gpu/run-sky-job.py','viewer/src/wall-appliances.js','viewer/src/automatic-view.js']})
        frozen['code']['viewer/src/living-furniture.js']=sha(ROOT/'viewer/src/living-furniture.js')
        frozen['code'].update({name:sha(ROOT/name) for name in doorway_code})
        frozen['doorway_starts']=report['doorway_starts']
        frozen['code'].update({name:sha(ROOT/name) for name in living_code})
        frozen['living_window_starts']=report['living_window_starts']
        frozen['code'].update({name:sha(ROOT/name) for name in label_reread_code})
        frozen['card_label_reread']=label_report
        for name in ['viewer/src/furniture-placement.js','viewer/src/wall-storage.js','viewer/src/room-footprint.js','viewer/src/storage-recovery.js','viewer/src/bathroom-recovery.js','viewer/src/approved-starts.js']:
            frozen['code'][name]=sha(ROOT/name)
        for name in ['scripts/area_source_rows.py','scripts/input_raster.py','scripts/source_background.py','scripts/plan_captions.py','configs/automation/input-raster.json']:
            frozen['code'][name]=sha(ROOT/name)
        for name in ['scripts/room_dictionary.py','scripts/room_inventory.py','scripts/room_names.py','configs/automation/room-label-dictionary.json']:
            frozen['code'][name]=sha(ROOT/name)
        frozen['code']['viewer/src/room-connectivity.js']=sha(ROOT/'viewer/src/room-connectivity.js')
        for name in ['scripts/partition_recovery.py','scripts/partition_evidence.py','scripts/source_doors.py']:
            frozen['code'][name]=sha(ROOT/name)
        for name in ['scripts/plan_video_state.py','scripts/check_draft_screening.mjs','scripts/check_furnishing_navigation.mjs','viewer/src/room-walk-target.js','viewer/src/draft-screening.js','viewer/src/room-boundaries.js','configs/automation/draft-screening.json','configs/automation/plan-video-state.json']:
            frozen['code'][name]=sha(ROOT/name)
        frozen['code']['scripts/auto_area_scale.py']=sha(ROOT/'scripts/auto_area_scale.py')
        frozen['code']['scripts/public_area_input.py']=sha(ROOT/'scripts/public_area_input.py')
        for name in ['scripts/plan_evidence.py','scripts/clip_scene_review.py','scripts/orthogonal_footprint.py','configs/automation/input-evidence.json','scripts/plan_region.py','scripts/plan_input.py','scripts/refine_plan_text.py','scripts/room_names.py','scripts/area_text.py','scripts/area_value_reread.py','scripts/card_room_names.py','scripts/card_cell_reread.py','scripts/room_cells.py','scripts/assign_entrance_strips.mjs','scripts/find_entrance_strips.mjs','scripts/retry_plan_ocr.py','scripts/footprint_excess.py','deploy/gpu/run-plan-ocr-job.py','configs/automation/input-manifest.schema.json']:
            frozen['code'][name]=sha(ROOT/name)
        if report.get('area_shadow'):
            frozen['area_shadow']=report['area_shadow'];frozen['code']['scripts/area_shadow.py']=sha(ROOT/'scripts/area_shadow.py')
        if rules.get('required_fixtures',{}).get('enabled'):
            for name in ['scripts/auto_fixtures.mjs','viewer/src/automatic-fixtures.js','viewer/src/bathroom-layout.js','viewer/src/bathroom-view.js']:
                frozen['code'][name]=sha(ROOT/name)
            if meta.get('bathrooms'):frozen['code']['viewer/src/bathroom-card.js']=sha(ROOT/'viewer/src/bathroom-card.js')
            elif report.get('bath_kind_names',{}).get('entries'):
                for name in ['viewer/src/bathroom-card.js','scripts/bath_name_rule.py']:frozen['code'][name]=sha(ROOT/name)
                frozen['bath_kind_names']=report['bath_kind_names']
            settings=rules['required_fixtures']['settings']
            frozen['required_fixtures']={'settings':settings,'settings_sha256':sha(ROOT/settings),**report['required_fixtures']}
        if rules.get('area_scale_activation'):
            activation=ROOT/rules['area_scale_activation'];a=json.loads(activation.read_text())
            frozen['area_scale']={'activation_path':rules['area_scale_activation'],'activation_sha256':sha(activation),'rules_path':a['rules_path'],'rules_sha256':sha(ROOT/a['rules_path'])}
        frozen['exterior']=report.get('exterior');frozen['rules_sha256']=sha(args.rules);frozen['video_fusion']=report.get('video_fusion')
        if getattr(args,'card_model_config',None):
            for name in ['scripts/vlm_input_card.py','scripts/selected_figure_card.py','configs/automation/selected-figure-card.json','configs/automation/vlm-input-card.json','configs/evaluation/vlm-card-writer-question.txt','viewer/src/bathroom-card.js','scripts/bath_name_rule.py','scripts/build_home_full.py','scripts/build_replay_log.py','viewer/src/build-replay.js']:
                frozen['code'][name]=sha(ROOT/name)
            frozen['input_card']=report['input_card']
        if report.get('vlm_stages'):
            frozen['vlm_stages']=report['vlm_stages']
            for name in ['scripts/vlm_stages.py','scripts/vlm_review.py','configs/automation/vlm-stages.json']:frozen['code'][name]=sha(ROOT/name)
        dump(out/'frozen.json',frozen);report.update(status='completed-needs-review',home_sha256=frozen['home_sha256'],rooms=len(home['rooms']),furnishings=len(home['furnishings']),windows=len(home.get('meshInterior',{}).get('fixtures',[])),video_intervals=len(home['roomVideo']))
    except Exception as e:report.update(status='failed',error=f'{type(e).__name__}: {e}');raise
    finally:report['wall_seconds']=time.monotonic()-started;dump(out/'report.json',report)
    print(json.dumps({k:report[k] for k in ['status','rooms','furnishings','windows','video_intervals','wall_seconds']}))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--model-config', default=str(ENV_FILE));p.add_argument('--vlm-cache',type=Path,help='Optional per-call VLM cache; empty folder for first-run evaluation');p.add_argument('--evidence-only',action='store_true',help='Unscaled topology and room-video proposals only; never a metric home');p.add_argument('--ocr-cache',type=Path);p.add_argument('--video-cache',type=Path);p.add_argument('--coarse-cache',type=Path,help='Source-hash-checked automatic raw frame classifications; recompute fusion and assignment');p.add_argument('--rules',type=Path,default=ROOT/'configs/automation/default-rules.json');p.add_argument('--plan-only',action='store_true',help='Evaluate identical normal input stages; stop before furniture/video, never claim a completed home');p.add_argument('--card-model-config',help='Optional separate OpenAI config for the original-plan input card');p.add_argument('--fixtures-only',action='store_true',help='Stop after fixture placement for a no-change control');p.add_argument('--card-selected-figure-control',action='store_true',help='Diagnostic fixtures-only control: skip full-sheet card questions');p.add_argument('--card-selected-figure-fault',choices=['crop-box','changed-box'],help='Diagnostic fixtures-only fault injection; never enabled normally');p.add_argument('--no-model-card',action='store_true',help='Diagnostic fixtures-only run without the default OpenAI input card');p.add_argument('--gpu',type=nonnegative_gpu);a=p.parse_args();
    if a.gpu is not None:os.environ['ROOMTOUR_GPU_DEVICES']=str(a.gpu)
    if a.no_model_card and (not a.fixtures_only or a.card_model_config):p.error('--no-model-card requires fixtures-only and no explicit card config')
    if a.plan_only and a.evidence_only:p.error('--plan-only and --evidence-only are mutually exclusive')
    if a.card_selected_figure_control and not (a.fixtures_only and a.card_model_config):p.error('Selected-figure control requires --fixtures-only and --card-model-config')
    if a.card_selected_figure_fault and not (a.fixtures_only and a.card_model_config and a.card_selected_figure_control):p.error('Selected-figure fault requires fixtures-only, card model and explicit selected-figure control')
    from vlm_review import configure_cache
    configure_cache(a.vlm_cache)
    run(a)

if __name__=='__main__':main()
