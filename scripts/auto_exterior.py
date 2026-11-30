"""Build an exterior job strictly from the new automatic home and raw videos."""
import json,subprocess
from pathlib import Path
from auto_plan import dump,sha

ROOT=Path(__file__).resolve().parents[1]

def eligible_sources(home,meta):
    confirmed={v['id'] for v in home['videos'] if v.get('sameUnit') is True and v.get('unitContinuousVerified') is True}
    eligible=[{**v,'sameUnit':True,'unitContinuousVerified':True} for v in meta['videos'] if v['id'] in confirmed]
    excluded=[{'id':v['id'],'youtubeId':v['youtubeId'],'reason':'Same-unit continuity has not been independently verified; relative self-identity is insufficient'} for v in meta['videos'] if v['id'] not in confirmed]
    return eligible,excluded

def prepare(home,home_path,meta,output,settings_path,comparison_policy=None):
    if output.exists():raise ValueError('Preserve prior automatic exterior inputs')
    if home.get('automation',{}).get('manualCoordinatePairs')!=0:raise ValueError('Automatic home required')
    settings=json.loads(settings_path.read_text())
    policy=ROOT/'configs/evaluation/wo-39-policy.json'
    lock=json.loads((ROOT/'data/reports/work-orders/WO-39/calibration/decision.json').read_text())
    if lock['policy_sha256']!=sha(policy):raise ValueError('Frozen WO-39 promotion policy changed')
    output.mkdir(parents=True)
    dump(output/'room-video.json',{'segments':home.get('roomVideo',[]),'source':'Automatic temporal-plan proposals only; no reviewed room labels','home_sha256':sha(home_path)})
    if comparison_policy:
        selection=json.loads(comparison_policy.read_text())
        if selection['processing_mode']!='single-photo' or selection['promotion']['automatic'] or selection['exterior_rules_sha256']!=sha(settings_path):raise ValueError('Frozen comparison-only photo policy mismatch')
        known={v['id']:v for v in home['videos']}
        eligible=[{**v,'sameUnit':known[v['id']].get('sameUnit','unknown'),'unitContinuousVerified':known[v['id']].get('unitContinuousVerified',False)} for v in meta['videos'] if v['id'] in known and known[v['id']].get('sameUnit') is not False]
        excluded=[{'id':v['id'],'youtubeId':v['youtubeId'],'reason':'Confirmed different unit or absent from generated video observations'} for v in meta['videos'] if v['id'] not in {e['id'] for e in eligible}]
    else:eligible,excluded=eligible_sources(home,meta)
    dump(output/'unit-eligibility.json',{'eligible_sources':[v['id'] for v in eligible],'excluded_sources':excluded,'reference_lookup_read':False})
    name=home['id'];cfg={'input_only':True,'policy':'configs/evaluation/wo-36-policy.json','freeze_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'quality_policy':'configs/evaluation/wo-39-policy.json','quality_policy_sha256':sha(policy),
        'promotion_enabled':lock['automatic_promotion_enabled'],'processing':settings['processing'],
        'settings_sha256':sha(settings_path),'homes':{name:{'home_path':str(home_path.relative_to(ROOT)),
            'room_video_config':str((output/'room-video.json').relative_to(ROOT)), 'videos':eligible,'excluded_video_sources':excluded,'prior_manual_dependencies':[]}}}
    if comparison_policy:
        cfg.update(processing_mode='single-photo',comparison_only=True,promotion_enabled=False,single_photo_policy=str(comparison_policy.relative_to(ROOT)),single_photo_policy_sha256=sha(comparison_policy))
    dump(output/'job-config.json',cfg)
    return output/'job-config.json'


def run_optional(home, home_path, meta, output, settings, command, python):
    """Exterior failure is evidence, never loss of a completed navigable home."""
    try:
        single = settings.get('mode') == 'single-photo'
        policy = ROOT/settings['selection_policy'] if single else None
        cfg = prepare(home, home_path, meta, output/'exterior-input', ROOT/settings['settings'], comparison_policy=policy)
        command('exterior',[python,'scripts/build_exterior_panorama.py','--config',cfg,'--home',home['id'],'--output',output/'exterior','--gpu',str(settings['gpu'])])
        candidate=output/'exterior/candidate.json'; exterior=json.loads(candidate.read_text())
        observed=sum(f['status']=='candidate' for f in exterior['facades'].values())
        result={'status':'candidate-needs-review' if observed else 'no-supported-photo' if single else 'no-supported-panorama',
            'candidate':str(candidate.relative_to(ROOT)),'candidate_sha256':sha(candidate),'observed_facades':observed,
            'quality_policy':str(policy.relative_to(ROOT)) if policy else 'configs/evaluation/wo-39-policy.json',
            'selection_policy_sha256':sha(policy) if policy else None,'query':'exterior=auto-photo' if single else 'exterior=panorama','automatic_promotion':False,'manual_geometry_read':False}
        if single and settings.get('adoption_policy'):
            from photo_adoption import assess,select_eligible_photos
            adoption_path=ROOT/settings['adoption_policy'];adoption_policy=json.loads(adoption_path.read_text())
            assessment=assess(home,exterior,output/'exterior/assets',adoption_policy)
            assessment.update(policy=str(adoption_path.relative_to(ROOT)),policy_sha256=sha(adoption_path),candidate_sha256=sha(candidate))
            dump(output/'exterior/adoption.json',assessment)
            accepted={r['face'] for r in assessment['rows'] if r['accepted']}
            filtered=select_eligible_photos(exterior,assessment,sha(adoption_path))
            dump(output/'exterior/accepted-candidate.json',filtered)
            result['adoption']={'report':str((output/'exterior/adoption.json').relative_to(ROOT)),
                'accepted_candidate':str((output/'exterior/accepted-candidate.json').relative_to(ROOT)),
                'eligible_facades':sorted(accepted),'example_facades':sorted(set(exterior['facades'])-accepted),
                'public_promotion':False,'generality_verified':False}
        if observed:
            try:
                command('clear-sky',[python,'scripts/build_sky_assets.py','--config',candidate,'--asset-root',output/'exterior/assets','--output',output/'clear-sky','--gpu',str(settings['gpu'])])
                sky=ROOT/'configs/visual/clear-sky-settings.json'
                result['sky_comparison']={'report':str((output/'clear-sky/report.json').relative_to(ROOT)),'settings':str(sky.relative_to(ROOT)),'settings_sha256':sha(sky),'query':'sky=clear','default_enabled':json.loads(sky.read_text())['enabled_by_default'],'rollback_query':'sky=original'}
            except (RuntimeError, ValueError, OSError) as error:
                result['sky_comparison']={'status':'failed-preserved','error':str(error)}
        return result
    except Exception as error:
        return {'status':'failed-preserved','error':str(error),'automatic_promotion':False,'fallback':'existing example exterior; home retained'}
