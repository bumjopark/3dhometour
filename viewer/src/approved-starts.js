import {applyDoorwayStarts} from './doorway-start.js';
import approvals from '../../configs/visual/doorway-start.json' with {type:'json'};
import frozen from '../../configs/visual/approved-start-poses.json' with {type:'json'};
import {canOccupy} from './navigation.js';
export function applyFixedApprovedStarts(home,settings=frozen) {
  if(!home.automation)return [];
  const reports=[];
  for(const approval of settings.poses.filter(p=>p.home===home.id)){
    const room=home.rooms.find(r=>r.id===approval.room),p=approval.required_pose;
    if(!room||!canOccupy(p.position,home))throw Error('Approved start blocked: '+approval.room+' ('+approval.button+')');
    room.spawn=[p.position.x,p.position.z];room.yaw=p.yaw;room.pitch=p.pitch;
    reports.push({room:room.id,button:room.name,status:'applied',basis:'frozen-approved-pose',selected:{x:p.position.x,z:p.position.z,yaw:p.yaw,pitch:p.pitch}});
  }
  return reports;
}
// Explicit doorway comparisons remain rule-computed. Default approved starts
// use the saved required_pose, so changing furniture cannot shift an approval.
export function applyApprovedDoorwayStarts(home,{start=null,additionalRoom=null}={},settings=approvals) {
  if(start==='doorway')return applyDoorwayStarts(home,{start,additionalRoom});
  if(start!==null||!home.automation)return [];
  if(frozen.poses.some(p=>p.home===home.id))return applyFixedApprovedStarts(home);
  const allowed=settings.approved_rooms[home.id]||[];
  if(!allowed.length)return [];
  const candidate=structuredClone(home),reports=applyDoorwayStarts(candidate,{start:'doorway'}).filter(r=>allowed.includes(r.room));
  for(const report of reports.filter(r=>r.status==='applied')){
    const source=candidate.rooms.find(r=>r.id===report.room),target=home.rooms.find(r=>r.id===report.room);
    for(const key of ['spawn','yaw','pitch'])target[key]=source[key];
  }
  return reports;
}
