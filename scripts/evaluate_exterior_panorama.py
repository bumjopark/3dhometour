#!/usr/bin/env python3
"""Private real-walk evaluation; absent evidence can never promote a home."""
import argparse,copy,hashlib,json,subprocess,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HOME_FIELDS=('home','photos','facades','groundBelowFloor','masks','additionalWindows','interiorWindowIds','windowRooms','skyTop','skyHorizon','groundColor','promotion')
FACE_FIELDS=('status','url','sha256','bytes','anchor','rotationY','windows','phiBounds','verticalBounds','radius','source','sameUnit','sourceSeconds','skyColor','groundColor','buildingColor','angularSpanDegrees','horizonStatus','measuredLayout','supportedAngularSpan','reason','colourFieldUrl','colourFieldSha256','colourFieldBytes','colourFieldDescription')
def read(p):return json.loads(Path(p).read_text())
def dump(p,d):Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def public_home(candidate):
    d={k:copy.deepcopy(candidate[k]) for k in HOME_FIELDS if k in candidate}
    d['facades']={k:{f:copy.deepcopy(v[f]) for f in FACE_FIELDS if f in v} for k,v in candidate['facades'].items()}
    for direction,face in candidate['facades'].items():
        if not face.get('illustrativeContext'):continue
        context=face['illustrativeContext'];fields=('angle','angularBounds','distance','width','topAboveEye','bottomAboveEye','depth','wallColor','windowColor','windowRows','windowColumns')
        d['facades'][direction]['illustrativeContext']={'measuredLayout':False,'buildings':[{key:copy.deepcopy(building[key]) for key in fields} for building in context.get('buildings',[])]}
    observed=[v for v in d['facades'].values() if v['status']=='candidate']
    if observed:d['city']={'wallColor':observed[0]['buildingColor']}
    return d

def audit_sources(home,candidate,analysis,experiment,output):
    """Keep original comparison frames private, including failed/no-photo windows."""
    home['auditSourceFrames']={};home['auditSourceSelections']={}
    for face in candidate['facades'].values():
        if face['status']=='candidate' and face.get('sourceFrames'):
            for window in face['windows']:
                home['auditSourceFrames'][window]=str((experiment/'result/analysis'/face['sourceFrames'][0]).relative_to(ROOT))
                home['auditSourceSelections'][window]={'scope':'Source frame used by this shared facade panorama','seconds':face['sourceSeconds'][0],'source':face['source']}
    job=read(experiment/'input/job.json');cache={}
    for window in candidate['windows']:
        if window['id'] in home['auditSourceFrames']:continue
        options=[(v,row) for v in analysis['videos'] for row in v['frames'] if window.get('room') in row.get('rooms',[])]
        if not options:continue
        primary=[item for item in options if item[0]['id']=='primary'];video,row=max(primary or options,key=lambda item:(item[1]['window_fraction'],item[1]['outdoor_fraction']))
        key=(video['id'],row['seconds']);source=next(v for v in job['videos'] if v['id']==video['id'])
        if key not in cache:
            from exterior_panorama import VideoReader
            import cv2
            from PIL import Image
            reader=VideoReader(experiment/'input'/source['input'],'ffmpeg')
            try:image=reader.frame(row['seconds'])
            finally:reader.close()
            if image is None:continue
            folder=output/'original-comparison-frames';folder.mkdir(exist_ok=True)
            path=folder/(video['id']+'-'+str(row['seconds']).replace('.','_')+'.jpg')
            image=Image.fromarray(cv2.cvtColor(image,cv2.COLOR_BGR2RGB));image.thumbnail((1280,1280));image.save(path,quality=94);cache[key]=path
        path=cache[key];home['auditSourceFrames'][window['id']]=str(path.relative_to(ROOT))
        home['auditSourceSelections'][window['id']]={'scope':'Representative frame with the largest detected window in the existing room interval; not a recovered exterior panorama','seconds':row['seconds'],'source':'https://www.youtube.com/watch?v='+video['youtubeId'],'source_video_sha256':video['sha256'],'frame_sha256':sha(path)}

def gates(candidate,analysis,walks,policy,review=None):
    cases=walks.get('cases',[]);captures=[s for c in cases for s in c.get('captures',[])]
    expected=len(candidate['windows'])*len(policy['capture_views'])
    expected_keys={(w['id'],v) for w in candidate['windows'] for v in policy['capture_views']}
    actual_keys={(c.get('window'),c.get('view',{}).get('name')) for c in cases}
    metrics=[s.get('seam') for s in captures]
    faces=[f for f in candidate['facades'].values() if f['status']=='candidate']
    values={
      'all_source_videos_scanned':analysis.get('all_videos_scanned') is True,
      'supported_photo_facade':any(f['supportedAngularSpan'] for f in faces),
      'all_window_views':len(cases)==expected and actual_keys==expected_keys and all(c.get('status')=='passed' for c in cases),
      'requested_distances':len(cases)==expected and all(c.get('requested_distance_pass') is True for c in cases),
      'both_sizes':len(captures)==expected*len(policy['sizes']) and all([s['size'] for s in c.get('captures',[])]==policy['sizes'] for c in cases),
      'numeric_seams':bool(metrics) and all(m and m.get('numeric_pass') is True for m in metrics),
      'render_and_walk':walks.get('status')=='passed' and not walks.get('errors'),
      'byte_budget':candidate['bytes']<=policy['budgets']['per_home_exterior_bytes_max'],
      'visual_review':None if not review else review.get('visible_photo_ends')==0 and review.get('visible_private_overlays')==0 and review.get('geometry_acceptable') is True,
    }
    return {'passed':all(v is True for v in values.values()),'criteria':values,'expected_views':expected,'captured_views':len(cases),
      'expected_captures':expected*len(policy['sizes']),'captures':len(captures),'numeric_seam_passes':sum(bool(m and m.get('numeric_pass')) for m in metrics),
      'visible_photo_ends':review.get('visible_photo_ends') if review else None,'visual_review':review,
      'reason':'; '.join(k+(' unmeasured' if v is None else ' failed') for k,v in values.items() if v is not True)}

def run(args):
    exp=args.experiment.resolve();out=args.output.resolve()
    if not exp.is_relative_to(ROOT/'data/experiments') or not out.is_relative_to(ROOT/'data/experiments') or out.exists():raise ValueError('New private output required')
    if args.window_limit is not None and args.window_limit<1:raise ValueError('Window limit must be positive')
    if args.baseline_experiment and not args.window_limit:raise ValueError('Prior-candidate controls are bounded diagnostics, not final publication evaluations')
    out.mkdir(parents=True);started=time.monotonic();report={'status':'running','experiment':str(exp.relative_to(ROOT)),'script_sha256':sha(Path(__file__)),'stages':[]}
    def save():dump(out/'report.json',report)
    def command(name,args):
        report['stages'].append(name);save()
        with (out/(name+'.log')).open('w') as stream:
            return subprocess.run(args,cwd=ROOT,text=True,stdout=stream,stderr=subprocess.STDOUT).returncode
    try:
        candidate=read(exp/'candidate.json');analysis=read(exp/'result/analysis/report.json');policy=read(ROOT/'configs/evaluation/wo-36-policy.json')
        report.update(candidate_sha256=sha(exp/'candidate.json'),analysis_sha256=sha(exp/'result/analysis/report.json'))
        if args.evaluation:
            evaluation=args.evaluation.resolve();previous=read(evaluation/'report.json');review=read(args.visual_review) if args.visual_review else None
            if previous.get('candidate_sha256')!=report['candidate_sha256']:raise ValueError('Candidate differs from captured experiment')
            if not review or review.get('candidate_sha256')!=report['candidate_sha256'] or review.get('walk_report_sha256')!=sha(evaluation/'walk/report.json'):raise ValueError('Review is not bound to these captures')
            gate=gates(candidate,analysis,read(evaluation/'walk/report.json'),policy,review);dump(out/'gate.json',gate)
            report.update(status='passed' if gate['passed'] else 'not_promoted',gate=gate,evaluation=str(evaluation.relative_to(ROOT)),public_default_changed=False)
            return
        cfg=read(ROOT/'configs/visual/exterior-panorama.json');cfg['homes']={candidate['home']:public_home(candidate)}
        render=out/'render-config.json';dump(render,cfg)
        audit=copy.deepcopy(cfg);home=audit['homes'][candidate['home']]
        audit_sources(home,candidate,analysis,exp,out)
        audit_path=out/'audit-config.json';dump(audit_path,audit)
        node=[str(ROOT/'scripts/with-node.sh'),'node']
        if command('plan',node+['scripts/plan_window_walks.mjs',str(audit_path),str(out/'plan.json')]):raise RuntimeError('Window plan failed')
        plan=read(out/'plan.json');plan.update(photo_config=str(audit_path.relative_to(ROOT)),seam_policy='configs/evaluation/wo-36-policy.json',
          local_origin='http://127.0.0.1:4180',sizes=policy['sizes'],params={'exterior':'facade-panorama','outside':'city','view':'walk'},compare_published=True,exterior_assets=str(exp/'assets'),skip_unobserved_diagnostics=True)
        baseline_args=[]
        if args.baseline_experiment:
            import os
            baseline=args.baseline_experiment.resolve()
            if not baseline.is_relative_to(ROOT/'data/experiments'):raise ValueError('Private baseline experiment required')
            previous=read(baseline/'candidate.json')
            if previous['home']!=candidate['home']:raise ValueError('Same-home control required')
            baseline_cfg=copy.deepcopy(cfg);baseline_cfg['homes']={candidate['home']:public_home(previous)}
            baseline_path=out/'baseline-render-config.json';dump(baseline_path,baseline_cfg)
            combined=out/'comparison-assets';combined.mkdir()
            for directory in [exp/'assets',baseline/'assets']:
                for source in directory.glob('*.webp'):
                    target=combined/source.name
                    if target.exists():
                        if sha(target)!=sha(source):raise ValueError('Control asset filename collision')
                    else:os.link(source,target)
            plan['exterior_assets']=str(combined)
            plan['comparison_baseline']={'kind':'previous-private-candidate','experiment':str(baseline.relative_to(ROOT)),'candidate_sha256':sha(baseline/'candidate.json'),'note':'The published_comparison image field contains this prior candidate, not the public default. Diagnostic comparison only.'}
            report['comparison_baseline']=plan['comparison_baseline']
            baseline_args=['--baseline-exterior-config',str(baseline_path)]
        if args.window_limit:plan['homes'][0]['windows']=plan['homes'][0]['windows'][:args.window_limit]
        dump(out/'plan.json',plan)
        if command('preview-build',node+['scripts/build_visual_preview.mjs',str(out/'preview'),'--panorama-config',str(render)]+baseline_args):raise RuntimeError('Preview build failed')
        import sys
        code=command('walk-captures',[str(ROOT/'scripts/with-node.sh'),sys.executable,'scripts/check_visual_preview.py','--config',str(out/'plan.json'),'--assets',str(out/'preview/assets'),'--output',str(out/'walk'),'--seconds','7200','--check','window-walk'])
        walks=read(out/'walk/report.json') if (out/'walk/report.json').exists() else {'status':'failed','cases':[],'error':'No walk report'}
        review=read(args.visual_review) if args.visual_review else None
        if review and (review.get('candidate_sha256')!=sha(exp/'candidate.json') or review.get('walk_report_sha256')!=sha(out/'walk/report.json')):raise ValueError('Visual review does not match the candidate and captures')
        gate=gates(candidate,analysis,walks,policy,review);dump(out/'gate.json',gate)
        report.update(status='passed' if gate['passed'] else 'not_promoted',gate=gate,walk_exit_code=code,render_config_sha256=sha(render),policy_sha256=sha(ROOT/'configs/evaluation/wo-36-policy.json'),public_default_changed=False)
    except BaseException as e:report.update(status='failed',error=repr(e));raise
    finally:report['wall_seconds']=time.monotonic()-started;save()
    print(json.dumps({'status':report['status'],'output':str(out)},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--experiment',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--visual-review',type=Path);p.add_argument('--evaluation',type=Path,help='Bind a later visual review to existing captures, preserving the original evaluation');p.add_argument('--window-limit',type=int);p.add_argument('--baseline-experiment',type=Path,help='Private prior candidate as a same-pose diagnostic control; do not label it as the public default');run(p.parse_args())
