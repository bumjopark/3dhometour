#!/usr/bin/env python3
"""Separate visible room type from plan-conditioned identity and measured cuts."""
import argparse,collections,copy,datetime,json,math,re
from pathlib import Path
from auto_plan import dump,sha
from auto_video_sequence import assign_sequence,graph_distance
ROOT=Path(__file__).resolve().parents[1]
def fuse(coarse,context,topology,cuts,settings):
    if {s['id']:s['sha256'] for s in coarse['sources']}!={s['id']:s['sha256'] for s in context['sources']}:raise ValueError('Independent type / context source mismatch')
    if coarse['sample_seconds']!=context['sample_seconds']:raise ValueError('Sample grids differ')
    cutmap={s['id']:s for s in cuts['sources']}
    if any(cutmap[s['id']]['source_sha256']!=s['sha256'] or cutmap[s['id']]['status']!='completed' for s in coarse['sources']):raise ValueError('Cut evidence missing or source mismatch')
    other={(s['video'],s['seconds']):s for s in context['samples']};bykind=collections.defaultdict(list);graph=collections.defaultdict(set)
    for room in topology['labels']:bykind[room['kind']].append(room['id'])
    for a,b in topology['adjacency']['edges']:graph[a].add(b);graph[b].add(a)
    output=[];groups_audit=[];step=coarse['sample_seconds'];scope=settings.get('scene_scope',{})
    room_names={r['id']:r.get('name','') for r in topology['labels']}
    for source in coarse['sources']:
        sourcecuts=cutmap[source['id']]['cut_seconds'];frames=[]
        def crosses(a,b):return any(a<t<=b for t in sourcecuts)
        for sample in sorted((s for s in coarse['samples'] if s['video']==source['id']),key=lambda s:s['seconds']):
            c=sample['classification'];ctx=other.get((sample['video'],sample['seconds']),{}).get('classification',{});kind=c.get('room_type','unknown');confidence=c.get('confidence',0)
            if type(confidence) not in (float,int) or confidence<settings['minimum_type_confidence']:kind='unknown'
            scope_reason=None
            if scope.get('enabled'):
                if c.get('scene_scope') not in scope['allowed_scopes']:scope_reason='non-private-or-unknown-scene'
                elif c.get('shot_type') not in scope['allowed_shots']:scope_reason='not-a-room-view'
                if scope_reason:kind='unknown'
            proposal=ctx.get('room_id') if ctx.get('room_type')==kind and ctx.get('identity_basis') in ('geometry-and-transition','printed-label') else None
            frames.append({**copy.deepcopy(sample),'context_proposal':proposal,'classification':{'room_type':kind,'confidence':confidence,'room_id':None,'identity_basis':'uncertain','cut_before':bool(frames) and crosses(frames[-1]['seconds'],sample['seconds']),'visible_cues':c.get('visible_cues'),'printed_room_number':c.get('printed_room_number'),'scene_scope':c.get('scene_scope'),'shot_type':c.get('shot_type'),'scene_exclusion':scope_reason},'visual_cut_before':False})
        # A run ends on a type change, measured cut or a sustained contextual
        # identity change. No room identity is carried across an edited cut.
        groups=[]
        for i,frame in enumerate(frames):
            c=frame['classification'];split=not groups or c['room_type']!=groups[-1]['kind'] or c['cut_before']
            if groups and not split and frame['context_proposal'] and groups[-1]['proposal'] and frame['context_proposal']!=groups[-1]['proposal'] and i+1<len(frames) and frames[i+1]['context_proposal']==frame['context_proposal']:split=True
            if split:groups.append({'kind':c['room_type'],'indices':[],'proposal':frame['context_proposal'],'room':None})
            groups[-1]['indices'].append(i)
        for group in groups:
            options=bykind.get(group['kind'],[])
            if len(options)==1:group['room']=options[0];group['basis']='unique-type'
            # A caption's "first bedroom" can mean tour order. An independent
            # frame classifier cannot verify that it is the plan's room ID.
        for gi,group in enumerate(groups):
            options=bykind.get(group['kind'],[]);ii=group['indices'];lo=frames[ii[0]]['seconds'];hi=frames[ii[-1]]['seconds'];anchors=[]
            if not group['room'] and len(options)>1 and len(ii)>=2:
                for aj,anchor in enumerate(groups):
                    if aj==gi or not anchor['room'] or anchor.get('basis') not in ('unique-type','printed-label'):continue
                    if len(anchor['indices'])<settings['minimum_anchor_samples']:continue
                    at=frames[anchor['indices'][-1] if aj<gi else anchor['indices'][0]]['seconds'];near=lo if aj<gi else hi
                    if abs(at-near)>settings['anchor_horizon_seconds'] or crosses(min(at,near),max(at,near)):continue
                    anchors.append(anchor['room'])
                scores={rid:sum((graph_distance(graph,rid,a) if graph_distance(graph,rid,a) is not None else 100) for a in anchors) for rid in options}
                ranked=sorted(scores,key=lambda rid:scores[rid]);votes=collections.Counter(frames[i]['context_proposal'] for i in ii if frames[i]['context_proposal'] in options);proposal,count=votes.most_common(1)[0] if votes else (None,0)
                if anchors and len(ranked)>1 and scores[ranked[1]]-scores[ranked[0]]>=settings['minimum_graph_margin'] and min(graph_distance(graph,ranked[0],a) or 100 for a in anchors)<=1:
                    # A context proposal that disagrees with unique graph order
                    # remains unresolved instead of being silently forced.
                    agreement=(proposal==ranked[0] and count/len(ii)>=settings['context_vote_fraction'])
                    if scope.get('enabled') and scope.get('require_repeated_context_agreement'):
                        if agreement:group.update(room=ranked[0],basis='geometry-and-transition')
                        else:group['identity_hold']='Repeated identity lacks independent context agreement'
                    elif proposal is None or proposal==ranked[0] or count/len(ii)<settings['context_vote_fraction']:group.update(room=ranked[0],basis='geometry-and-transition')
                group.update(anchor_rooms=anchors,graph_scores=scores,context_votes=dict(votes))
            if group['room'] and len(options)>1 and scope.get('enabled') and scope.get('caption_conflict_veto'):
                numbers=set()
                for i in ii:
                    c=frames[i]['classification'];n=c.get('printed_room_number')
                    if type(n) is int:numbers.add(n)
                    # Caption numbers are a contradiction veto, never an ID
                    # assignment: a spoken 'small room2' may mean tour order.
                    numbers.update(int(n) for n in re.findall(r'(?:침실|방|욕실|발코니)\s*([1-9])(?!\d|\s*개)',str(c.get('visible_cues') or '')))
                target={int(n) for n in re.findall(r'\d+',room_names[group['room']])}
                if numbers and target and numbers!=target:
                    group.update(room=None,basis='uncertain',identity_hold='Visible room-number caption conflicts with inferred plan identity',caption_numbers=sorted(numbers))
            for i in ii:
                c=frames[i]['classification'];c['room_id']=group['room'];c['identity_basis']=group.get('basis','uncertain')
                # Unsupported repeated identities remain explicitly unknown.
                if not group['room'] and len(options)>1:c['room_id']=None
            groups_audit.append({'video':source['id'],'start':lo,'end':hi,**group})
        output.extend(frames)
    return {**coarse,'method':'independent-type-temporal-plan','samples':output,'groups':groups_audit,'context_sha256':None,'cuts':{'threshold':cuts['threshold'],'sample_fps':cuts['sample_fps']},'scope':'Independent visible type first; repeated identity constrained by plan-neighbor order and quarter-second scene evidence.'}

def run(a):
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);top=json.loads((a.run/'topology.json').read_text());coarse=json.loads(a.coarse.read_text());context=json.loads((a.run/'video-classification/report.json').read_text());cuts=json.loads(a.cuts.read_text());settings=json.loads(a.settings.read_text());rules=json.loads(a.rules.read_text())
    evidence=fuse(coarse,context,top,cuts,settings);evidence['context_sha256']=sha(a.run/'video-classification/report.json');dump(out/'fused-evidence.json',evidence);dump(out/'topology.json',top);params={**rules['video'],'anchor_window_samples':math.ceil(settings['anchor_horizon_seconds']/coarse['sample_seconds'])}
    kinds={r['id']:r['kind'] for r in top['labels']};pseudo={'rooms':[{**r,'autoKind':kinds[r['id']]} for r in top['rooms']]};audit=assign_sequence(pseudo,evidence,top,params)
    # A video is identical to its reference ID, but may contain several units.
    # Relative identity alone must never unlock exterior pixel pooling.
    for video in pseudo['videos']:
        video['sameUnit']='unknown';video['unitContinuousVerified']=False
    dump(out/'video-assignment.json',audit);dump(out/'assignments.json',pseudo)
    dump(out/'prediction-frozen.json',{'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'assignments_sha256':sha(out/'assignments.json'),'topology_sha256':sha(out/'topology.json'),'rules_sha256':sha(a.rules),'fusion_settings_sha256':sha(a.settings),'coarse_evidence_sha256':sha(a.coarse),'context_evidence_sha256':evidence['context_sha256'],'cuts_sha256':sha(a.cuts),'reference_home_read':False,'code':{n:sha(ROOT/n) for n in ['scripts/auto_video_fusion.py','scripts/auto_video_sequence.py','scripts/auto_plan.py']}});dump(out/'report.json',{'status':'evidence-only-completed','metric_home_created':False,'intervals':len(pseudo['roomVideo']),'operator_decisions':[]});print(json.dumps({'intervals':len(pseudo['roomVideo'])}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--coarse',type=Path,required=True);p.add_argument('--cuts',type=Path,required=True);p.add_argument('--settings',type=Path,default=ROOT/'configs/automation/sequence-fusion.json');p.add_argument('--rules',type=Path,default=ROOT/'configs/automation/default-rules.json');p.add_argument('--output',type=Path,required=True);run(p.parse_args())
