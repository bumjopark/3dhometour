/** Ordered storage recovery; retained wall-supported cabinets are never moved. */
import {storageAnchors,storageWallSupport,storageRoomFit} from './wall-storage.js';
import {furniturePlacementPoses} from './furniture-placement.js';
import {furnishingBounds,rectanglesOverlap,FURNISHING_CATALOG} from './furnishing-catalog.js';
import {fixtureInsideRoomFloor} from './room-footprint.js';
import {fixtureGroundBounds} from './mesh-interior-spec.js';
import {wallGaps} from './automatic-fixtures.js';
import {doorClearance} from './bathroom-layout.js';
import {canOccupy,pointInFootprint} from './navigation.js';
import {roomConnections,preservesRoomConnections} from './room-connectivity.js';
import {validateHome} from './validate-home.js';
import {automaticView} from './automatic-view.js';
import {applyFixedApprovedStarts} from './approved-starts.js';

export const OBSTRUCTIONS=['wall_length','window','door','bed','desk','other_furniture','current_start','walking','other'];
const counts=()=>Object.fromEntries(OBSTRUCTIONS.map(k=>[k,0]));
const pose=f=>({x:f.x,z:f.z,rotation:f.rotation});
const restoreRooms=(home,snapshot)=>{for(const saved of snapshot){const room=home.rooms.find(r=>r.id===saved.id);for(const key of Object.keys(room))delete room[key];Object.assign(room,structuredClone(saved));}};
export function storageObstructions(home,room,f,settings,gaps,{checkStart=true}={}){
 const reasons=new Set(),ids=[],b=furnishingBounds(f),support=storageWallSupport(home,f,settings);
 if(!support.supported){
  const near=support.parallelWalls.filter(w=>w.gap>=-1e-6&&w.gap<=settings.maximum_back_gap+1e-6);
  if(near.some(w=>!w.fullWidth))reasons.add('wall_length');
  if(near.some(w=>w.glass))reasons.add('window');
  if(!reasons.size)reasons.add('other');
 }
 if(!storageRoomFit(home,room,f,settings).passed)reasons.add('other');
 for(const other of home.furnishings){if(other.id===f.id)continue;
  if(rectanglesOverlap(b,furnishingBounds(other))){reasons.add(other.kind.startsWith('bed-')?'bed':other.kind==='desk'?'desk':'other_furniture');ids.push(other.id);}}
 if(gaps.some(g=>rectanglesOverlap(b,doorClearance(g,.6))))reasons.add('door');
 if((home.exclusions??[]).some(e=>rectanglesOverlap(b,e.bounds))||(home.meshInterior?.fixtures??[]).some(g=>(g.material?.textureUrl||Object.keys(g.faces??{}).length||g.collision)&&rectanglesOverlap(b,fixtureGroundBounds(g))))reasons.add('other');
 if(checkStart){const saved=home.furnishings;home.furnishings=[...saved.filter(x=>x.id!==f.id),f];if(home.rooms.some(r=>!canOccupy({x:r.spawn[0],z:r.spawn[1]},home)))reasons.add('current_start');home.furnishings=saved;}
 return {reasons:[...reasons],ids};
}
// Broad wall samples make short walls and glazing visible in the audit instead
// of silently dropping them before the reason counters.
export function rawStorageAnchors(home,room,kind,settings){
 const [width,,depth]=FURNISHING_CATALOG[kind].size,out=[],seen=new Set();
 for(const w of home.walls){const dx=w.to[0]-w.from[0],dz=w.to[1]-w.from[1],len=Math.hypot(dx,dz);if(!len)continue;
  const tx=dx/len,tz=dz/len,positions=[len/2];for(let t=width/2+settings.wall_end_margin;t<=len-width/2-settings.wall_end_margin+1e-8;t+=settings.sample_step)positions.push(t);
  for(const t of positions)for(const sign of [-1,1]){const nx=-tz*sign,nz=tx*sign,offset=depth/2+w.thickness/2+settings.maximum_back_gap;
   const a={x:w.from[0]+tx*t+nx*offset,z:w.from[1]+tz*t+nz*offset,rotation:Math.atan2(nx,nz)};
   if(a.x<room.bounds[0]||a.x>room.bounds[2]||a.z<room.bounds[1]||a.z>room.bounds[3])continue;
   const key=Object.values(a).map(n=>n.toFixed(6)).join(':');if(!seen.has(key)){seen.add(key);out.push(a);}
  }
 }
 return out;
}
export function auditMissingStorage(home,item,parameters,fixtureSettings){
 const room=home.rooms.find(r=>r.id===item.room),gaps=wallGaps(home,fixtureSettings.door),totals=counts(),candidates=[];
 const baseline=roomConnections(home,{radius:.22,step:parameters.grid_step});
 for(const a of rawStorageAnchors(home,room,item.kind,parameters.storage)){
  const f={...item,...a},r=storageObstructions(home,room,f,parameters.storage,gaps);
  if(!r.reasons.length){home.furnishings.push(f);if(!preservesRoomConnections(baseline,roomConnections(home,{radius:.22,step:parameters.grid_step})))r.reasons.push('walking');home.furnishings.pop();}
  for(const reason of r.reasons)totals[reason]++;candidates.push({pose:a,...r});
 }
 return {room:room.id,button:room.name,id:item.id,kind:item.kind,candidate_count:candidates.length,counts:totals,candidates,multi_label:true,basis:'WO-123 final comparison; broad solid-wall samples including short walls and glass; current starts retained for diagnosis only'};
}

export function ensureSafeRoomStarts(home,parameters){
 const changes=[];
 for(const r of home.rooms){const old=[...r.spawn];if(canOccupy({x:old[0],z:old[1]},home))continue;
  const options=[],b=r.bounds,step=parameters.grid_step;
  for(let x=b[0]+.24;x<=b[2]-.24;x+=step)for(let z=b[1]+.24;z<=b[3]-.24;z+=step){const p={x,z};if((!r.polygon||pointInFootprint(p,r.polygon))&&canOccupy(p,home))options.push(p);}
  options.sort((a,b)=>Math.hypot(a.x-old[0],a.z-old[1])-Math.hypot(b.x-old[0],b.z-old[1]));
  if(!options.length)throw Error('No safe start '+r.id);
  const p=options[0],v=automaticView(p,home,parameters.view);r.spawn=[p.x,p.z];r.yaw=v.yaw;r.pitch=v.pitch;changes.push({room:r.id,button:r.name,before:old,after:r.spawn});
 }
 applyFixedApprovedStarts(home);return changes;
}

export function recoverStorage(home,item,parameters,fixtureSettings){
 const room=home.rooms.find(r=>r.id===item.room),gaps=wallGaps(home,fixtureSettings.door),baseline=roomConnections(home,{radius:.22,step:parameters.grid_step});
 const original=structuredClone(home),desks=home.furnishings.filter(f=>f.room===room.id&&f.kind==='desk'),beds=home.furnishings.filter(f=>f.room===room.id&&f.kind.startsWith('bed-'));
 const report={room:room.id,button:room.name,id:item.id,status:'omitted',stages:[],moved:[]};
 const anchors=Object.fromEntries([...new Set([item.kind,'wardrobe-narrow'])].map(kind=>[kind,storageAnchors(home,room,kind,parameters.storage).sort((a,b)=>Math.hypot(a.x-item.x,a.z-item.z)-Math.hypot(b.x-item.x,b.z-item.z))]));
 const alternatives=f=>furniturePlacementPoses(home,room,f.kind,parameters).map(a=>({...f,...a})).sort((a,b)=>Math.hypot(a.x-f.x,a.z-f.z)-Math.hypot(b.x-f.x,b.z-f.z));
 const reset=()=>{home.furnishings=structuredClone(original.furnishings);restoreRooms(home,original.rooms);};
 const attempt=(stage,kind,moves=[])=>{
  const row=report.stages.find(s=>s.stage===stage)??{stage,counts:counts(),tested:0};if(!report.stages.includes(row))report.stages.push(row);
  reset();for(const f of moves)home.furnishings[home.furnishings.findIndex(x=>x.id===f.id)]=f;
  try{validateHome(home);}catch{row.counts.other++;return false;}
  for(const a of anchors[kind]){
   row.tested++;const f={...item,kind,...pose(a),evidence:{...item.evidence,note:'공통 옷장 복구 순서 '+stage+'단계: 벽 지지·가구·문·보행 검증. 실제 관측 배치 아님.'}};
   const blocked=storageObstructions(home,room,f,parameters.storage,gaps,{checkStart:false});
   if(blocked.reasons.length){for(const reason of blocked.reasons)row.counts[reason]++;continue;}
   home.furnishings.push(f);const oldRooms=structuredClone(home.rooms);
   try{validateHome(home);ensureSafeRoomStarts(home,parameters);}catch{row.counts.current_start++;home.furnishings.pop();restoreRooms(home,oldRooms);continue;}
   if(!preservesRoomConnections(baseline,roomConnections(home,{radius:.22,step:parameters.grid_step}))){row.counts.walking++;home.furnishings.pop();restoreRooms(home,oldRooms);continue;}
   report.status='placed';report.stage=stage;report.after=f;report.moved=moves.filter(m=>JSON.stringify(pose(m))!==JSON.stringify(pose(original.furnishings.find(x=>x.id===m.id)))) .map(m=>({id:m.id,kind:m.kind,before:original.furnishings.find(x=>x.id===m.id),after:m}));return true;
  }return false;
 };
 if(attempt(1,item.kind)||attempt(2,'wardrobe-narrow'))return report;
 for(const desk of desks)for(const d of alternatives(desk))for(const kind of [item.kind,'wardrobe-narrow'])if(attempt(3,kind,[d]))return report;
 for(const bed of beds)for(const b of alternatives(bed)){
  for(const kind of [item.kind,'wardrobe-narrow'])if(attempt(4,kind,[b]))return report;
  for(const desk of desks)for(const d of alternatives(desk))for(const kind of [item.kind,'wardrobe-narrow'])if(attempt(4,kind,[b,d]))return report;
 }
 reset();report.reason='All ordered wardrobe/desk/bed candidates rejected; see stage obstruction counts';return report;
}
