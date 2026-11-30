"""One observed frame per facade, after the unchanged exterior/privacy pipeline."""
import datetime,hashlib,json,math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageDraw

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def score_frame(image,mask):
    clean=mask>0;count=int(clean.sum())
    lap=cv2.Laplacian(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),cv2.CV_32F)
    sharpness=math.sqrt(max(0,float(lap[clean].var()))) if count else 0.
    return {'clean_pixels':count,'sharpness':sharpness,'score':float(count*sharpness),'examined_pixels':[image.shape[1],image.shape[0]]}

def diagnostic_table(job,report,minimum=1000):
    rows=[]
    for face in sorted({w['facade'] for w in job['windows']}):
        windows=[w for w in job['windows'] if w['facade']==face];rooms={w['room'] for w in windows if w.get('room')}
        intervals=[s for s in job['segments'] if s['room'] in rooms]
        scanned=[f for v in report['videos'] for f in v['frames'] if f.get('facade')==face]
        checked=[f for v in report['videos'] for f in v.get('selected',[]) if f.get('facade')==face]
        usable=[f for f in checked if f.get('clean_pixels',0)>=minimum]
        if usable:reason=None
        elif not intervals and not scanned:reason='영상 배정 없음'
        elif any(f.get('raw_mask_pixels',0)>=minimum for f in checked):reason='개인정보 제거 뒤 부족'
        else:reason='마스크 비어 있음'
        rows.append({'facade':face,'windows':[w['id'] for w in windows],'window_rooms':sorted(rooms),'assigned_intervals':intervals,
          'scan_frames_with_direction':len(scanned),'native_frames_examined':len(checked),'clean_frames_at_least_1000px':len(usable),
          'reason':reason,'reason_note':'Native/privacy examination is the unchanged temporal/room-bin pool, at most 48 frames per facade/video; not every scan frame receives native privacy examination.',
          'direction_truth_verified':False,'assignment_review':'Automatic proposal; wrong assignment requires independent diagnostic evidence, not a guessed label.'})
    return rows

def finish(folder,job,report):
    policy=job['single_photo_policy'];minimum=policy['candidate_pool']['minimum_clean_pixels']
    if not job.get('comparison_only') or policy['promotion']['automatic'] or minimum!=1000:raise ValueError('Comparison-only frozen single-photo policy required')
    diagnosis={'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'rows':diagnostic_table(job,report,minimum),
      'policy_sha256':job['single_photo_policy_sha256'],'source_pools_sha256':sha(folder/'report.json'),'candidate_assets_created':False,
      'source_unit_status':{v['id']:v.get('sameUnit','unknown') for v in job['videos']}}
    dump(folder/'diagnosis-frozen.json',diagnosis)
    report['diagnosis']={'path':'diagnosis-frozen.json','sha256':sha(folder/'diagnosis-frozen.json')}
    pools=report['facades'];report['source_pools']=pools;report['facades']=[]
    by_video={v['id']:v for v in job['videos']};contact=[]
    for row in diagnosis['rows']:
        face=row['facade'];candidates=[]
        for pool in pools:
            if pool['facade']!=face:continue
            if pool.get('sameUnit') is False:raise ValueError('Confirmed different-unit video reached comparison selection')
            for source in pool['sources']:
                im=cv2.imread(str(folder/source['frame']));mask=cv2.imread(str(folder/source['clean_mask']),0)
                if im is None or mask is None or im.shape[:2]!=mask.shape:raise ValueError('Missing or mismatched masked frame')
                metrics=score_frame(im,mask)
                if metrics['clean_pixels']<minimum:continue
                candidates.append({'video':pool['video'],'source':source,'metrics':metrics})
        candidates.sort(key=lambda c:(-c['metrics']['score'],c['video'],c['source']['seconds']))
        for c in candidates[:3]:contact.append((face,c['video'],c['source']['seconds'],folder/c['source']['frame'],folder/c['source']['clean_mask']))
        if not candidates:
            report['facades'].append({'facade':face,'status':'unobserved','reason':row['reason'],'examined':row});continue
        selected=candidates[0];source=selected['source'];video=by_video[selected['video']]
        image=cv2.imread(str(folder/source['frame']));mask=cv2.imread(str(folder/source['clean_mask']),0)
        ys,xs=np.nonzero(mask);x0,x1=int(xs.min()),int(xs.max()+1);y0,y1=int(ys.min()),int(ys.max()+1)
        alpha=np.clip(cv2.distanceTransform((mask>0).astype(np.uint8),cv2.DIST_L2,3)/job['settings'].get('internal_mask_feather_pixels',8),0,1)
        rgb=cv2.cvtColor(image,cv2.COLOR_BGR2RGB);rgb[mask==0]=0
        rgba=np.dstack((rgb,np.rint(alpha*255).astype(np.uint8)))[y0:y1,x0:x1]
        dest=folder/(face+'-single-photo.webp');Image.fromarray(rgba).save(dest,'WEBP',quality=job['settings']['webp_quality'],method=6)
        focal_tan=math.tan(math.radians(policy['projection']['assumed_vertical_fov_degrees']/2));height=image.shape[0]
        asset={'facade':face,'status':'completed','file':dest.name,'sha256':sha(dest),'bytes':dest.stat().st_size,'pixels':[x1-x0,y1-y0],
          'video':selected['video'],'youtubeId':video['youtubeId'],'sameUnit':video.get('sameUnit','unknown'),
          'unitContinuousVerified':video.get('unitContinuousVerified',False),'source_seconds':source['seconds'],'source':source,
          'metrics':selected['metrics'],'ranked_candidates':[{'video':c['video'],'seconds':c['source']['seconds'],**c['metrics']} for c in candidates],
          'crop_pixels':[x0,y0,x1,y1],'tanHorizontal':focal_tan*(x1-x0)/height,'tanVertical':focal_tan*(y1-y0)/height,
          'horizonUV':policy['projection']['horizon_uv'],'horizon_status':policy['projection']['horizon_status'],
          'selection_policy_sha256':job['single_photo_policy_sha256'],'diagnosis_sha256':report['diagnosis']['sha256'],
          'comparison_only':True,'automatic_promotion':False,'unobserved_rgb_zeroed':True,'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
        report['facades'].append(asset)
    # Private diagnostic contact sheet. It is never a public texture or rating image.
    if not contact:
        for v in report['videos']:
            for e in v.get('diagnostic_samples',[])[:4]:contact.append(('unassigned',v['id'],e['seconds'],folder/e['frame'],None))
    count=max(1,len(contact));sheet=Image.new('RGB',(960,math.ceil(count/3)*220),'#eee');draw=ImageDraw.Draw(sheet)
    for i,(face,video,seconds,path,mask_path) in enumerate(contact):
        im=Image.open(path).convert('RGB');im.thumbnail((312,182));x=i%3*320;y=i//3*220;sheet.paste(im,(x+4,y+30));draw.text((x+5,y+7),f'{face} / {video} / {seconds:.0f}s',fill='black')
    if not contact:draw.text((12,30),'No decoded diagnostic frames',fill='black')
    sheet.save(folder/'contact-private.jpg',quality=88)
    report['single_photo']={'comparison_only':True,'selection_policy_sha256':job['single_photo_policy_sha256'],'candidate_faces':sum(f['status']=='completed' for f in report['facades']),'contact_sheet':'contact-private.jpg','diagnostic_rows':diagnosis['rows']}
    return report

def stage(output,job,analysis):
    assets=output/'assets';assets.mkdir()
    result={'home':job['home_id'],'status':'comparison-only','photos':{},'facades':{},'windows':job['windows'],'windowRooms':{w['id']:w['room'] for w in job['windows'] if w.get('room')},
      'groundBelowFloor':job['groundBelowFloor'],'comparison_only':True,'automatic_promotion':False,'manual_dependencies':[],
      'selection_policy_sha256':job['single_photo_policy_sha256'],'diagnosis':analysis.get('diagnosis'),'bytes':0}
    for face in sorted({w['facade'] for w in job['windows']}):
        wins=[w for w in job['windows'] if w['facade']==face];source=next((f for f in analysis['facades'] if f['facade']==face and f['status']=='completed'),None)
        if source is None:
            reason=next((f.get('reason') for f in analysis['facades'] if f['facade']==face), 'No eligible examined source')
            result['facades'][face]={'status':'unobserved','windows':[w['id'] for w in wins],'reason':reason};continue
        raw=output/'result/analysis'/source['file'];digest=sha(raw)
        if digest!=source['sha256']:raise ValueError('Single photo digest mismatch')
        name=job['home_name']+'-'+face+'-'+digest[:12]+'.webp';dest=assets/name;dest.write_bytes(raw.read_bytes())
        anchor=[sum(w['position'][i] for w in wins)/len(wins) for i in [0,2]]
        spec={k:source[k] for k in ['tanHorizontal','tanVertical','horizonUV','sameUnit']}
        spec.update(url='/visual/outside/'+name,source='https://www.youtube.com/watch?v='+source['youtubeId'],sourceSeconds=[source['source_seconds']],
                    anchor=anchor,radius=job['single_photo_policy']['projection']['radius_m'],feather=job['settings']['mask_feather_fraction'],comparisonOnly=True)
        for w in wins:result['photos'][w['id']]=dict(spec)
        result['facades'][face]={'status':'candidate','windows':[w['id'] for w in wins],'asset':spec['url'],'sha256':digest,'source':spec['source'],
          'sourceSeconds':spec['sourceSeconds'],'sameUnit':source['sameUnit'],'metrics':source['metrics'],'bytes':dest.stat().st_size,'promotion':{'passed':False,'reason':'User blind comparison pending'}}
        result['bytes']+=dest.stat().st_size
    result['budget_pass']=result['bytes']<=job['policy']['budgets']['per_home_exterior_bytes_max'];dump(output/'candidate.json',result);return result
