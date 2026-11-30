#!/usr/bin/env node
/** Deterministic rule furniture + collision-safe spawn proposals. No house IDs/coordinates. */
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {dirname} from 'node:path';
import {validateHome} from '../viewer/src/validate-home.js';
import {canOccupy,roomAt} from '../viewer/src/navigation.js';
import {roomConnections,preservesRoomConnections} from '../viewer/src/room-connectivity.js';
import {FURNISHING_CATALOG,furnishingBounds,rectanglesOverlap} from '../viewer/src/furnishing-catalog.js';
import {automaticView,applyAutomaticStart} from '../viewer/src/automatic-view.js';
import {furniturePlacementPoses} from '../viewer/src/furniture-placement.js';
import {livingFurnitureCandidates} from '../viewer/src/living-furniture.js';
import {fixtureInsideRoomFloor} from '../viewer/src/room-footprint.js';
import {recoverStorage} from '../viewer/src/storage-recovery.js';
const [input,output,rulesPath=new URL('../configs/automation/default-rules.json',import.meta.url)]=process.argv.slice(2);if(!input||!output||existsSync(output))throw Error('Usage: INPUT NEW-OUTPUT-DIRECTORY [RULES]');
const rulesBytes=readFileSync(rulesPath),parameters=JSON.parse(rulesBytes).furniture;
mkdirSync(output,{recursive:true});const raw=readFileSync(input),home=JSON.parse(raw),step=parameters.grid_step;
const navigationRadius=parameters.navigation_radius??.22;
if(!Number.isFinite(navigationRadius)||navigationRadius<.22||navigationRadius>.5)throw Error('Navigation radius must be .22..0.5 metres');
const audit={status:'needs_review',inputSha256:createHash('sha256').update(raw).digest('hex'),gridStep:step,manualCoordinatePairs:0,spawns:[],placements:[],omitted:[],rules:'Typical unbranded catalog sizes; wall/corner candidates; preserve all existing room-to-room connections, including components disconnected from the initial entrance. No observed furniture locations.'};
audit.parameters=parameters;audit.rulesSha256=createHash('sha256').update(rulesBytes).digest('hex');
const rules=parameters.by_room;
const w=Math.floor((home.floor.maxX-home.floor.minX)/step)+1,h=Math.floor((home.floor.maxZ-home.floor.minZ)/step)+1;
const point=i=>({x:home.floor.minX+i%w*step,z:home.floor.minZ+Math.floor(i/w)*step});
const inRoom=(p,r)=>p.x>=r.bounds[0]+parameters.spawn_clearance&&p.x<=r.bounds[2]-parameters.spawn_clearance&&p.z>=r.bounds[1]+parameters.spawn_clearance&&p.z<=r.bounds[3]-parameters.spawn_clearance;
const all=Array.from({length:w*h},(_,i)=>point(i));
home.furnishings=[];
for(const room of home.rooms){
 const old=[...room.spawn],candidates=all.filter(p=>inRoom(p,room)&&canOccupy(p,home,navigationRadius));
 candidates.sort((a,b)=>Math.hypot(a.x-old[0],a.z-old[1])-Math.hypot(b.x-old[0],b.z-old[1]));
 if(!candidates.length)throw Error('No safe spawn in automatically inferred room '+room.id);
 room.spawn=[candidates[0].x,candidates[0].z];audit.spawns.push({room:room.id,original:old,selected:room.spawn});
}
const start=home.rooms.find(r=>r.autoKind==='entry')||home.rooms.find(r=>r.autoKind==='living')||home.rooms[0];home.start={x:start.spawn[0],z:start.spawn[1],yaw:0};
const connectionSnapshot=radius=>roomConnections(home,{step,radius});
const connected=(radius=navigationRadius)=>connectionSnapshot(radius).reachable;
validateHome(home);
const beforeConnections=connectionSnapshot(navigationRadius),beforeActualConnections=connectionSnapshot(.22);
audit.beforeNavigation=beforeConnections.reachable;audit.beforeActualNavigation=beforeActualConnections.reachable;
audit.beforeConnectionGroups=beforeConnections.groups;audit.beforeActualConnectionGroups=beforeActualConnections.groups;
const preservesRoutes=()=>preservesRoomConnections(beforeConnections,connectionSnapshot(navigationRadius))&&preservesRoomConnections(beforeActualConnections,connectionSnapshot(.22));
for(const room of home.rooms){
 const [x0,z0,x1,z1]=room.bounds;
 if(room.autoKind==='living'&&parameters.living_pair){
  const proposals=livingFurnitureCandidates(home,room,parameters.living_pair);
  const row={room:room.id,paired:false,candidatePairs:proposals.pairs.length,candidateTelevisions:proposals.televisions.length,candidateWallSofas:proposals.sofas.length,rejected:{geometryOrSpawn:0,connectivity:0},rejectionReasons:{}};
  const attempt=anchors=>{
   const before=home.furnishings.length;
   const items=anchors.map((a,i)=>({...a.item,id:`auto-furniture-${before+i}`,source:'typical',evidence:{note:a.wall?`공통 거실 배치: 실제 벽 ${a.wall}에 뒷면 여유 ${a.backGap}m. 관측 배치 아님.`:'공통 거실 배치: TV를 마주 보는 예시 소파. 관측 배치 아님.'}}));
   home.furnishings.push(...items);
   try{validateHome(home);if(home.rooms.some(r=>!canOccupy({x:r.spawn[0],z:r.spawn[1]},home,navigationRadius)))throw Error('Spawn clearance')}
   catch(error){home.furnishings.splice(before);row.rejected.geometryOrSpawn++;row.rejectionReasons[error.message]=(row.rejectionReasons[error.message]??0)+1;return false}
   if(!preservesRoutes()){home.furnishings.splice(before);row.rejected.connectivity++;return false}
   audit.placements.push(...items);return true;
  };
  for(const pair of proposals.pairs)if(attempt([pair.tv,pair.sofa])){
   Object.assign(row,{paired:true,tvWall:pair.tv.wall,tvBackGap:pair.tv.backGap,sofaWall:pair.sofa.wall,sofaBackGap:pair.sofa.backGap,...pair.metrics});break;
  }
  if(!row.paired){
   for(const tv of proposals.televisions)if(attempt([tv])){Object.assign(row,{tvWall:tv.wall,tvBackGap:tv.backGap});break}
   const reason='No solid-wall TV / facing sofa pair within viewing-distance and window-clearance limits preserving room spawns and walking routes';
   audit.omitted.push({room:room.id,kind:'sofa',reason});
   if(!row.tvWall)audit.omitted.push({room:room.id,kind:'tv-console',reason:'No solid-wall TV anchor preserving window clearance, room spawns and walking routes'});
  }
  (audit.livingPairs??=[]).push(row);
 }
 for(const kind of rules[room.autoKind]||[]){
  if(room.autoKind==='living'&&parameters.living_pair&&['sofa','tv-console'].includes(kind))continue;
  let chosen=null;
  // Try wall-centre and corner positions in a deterministic orientation order.
  const anchored=parameters.wall_anchored_kinds?.includes(kind);
  const candidates=furniturePlacementPoses(home,room,kind,parameters).map(({wall,backGap,...pose})=>({id:`auto-furniture-${home.furnishings.length}`,room:room.id,kind,...pose,source:'typical',evidence:{note:anchored?`자동 예시 가전: 실제 벽선 ${wall}에 뒷면 여유 ${backGap}m. 관측 배치 아님.`:'방 종류와 크기·충돌 여유로 자동 규칙 배치한 예시입니다. 실제 가구 위치는 확인하지 않았습니다.'}}));
  for(const f of candidates){
   if(room.autoKind==='bath'&&!fixtureInsideRoomFloor(home,room,f))continue;
   home.furnishings.push(f);
   try{validateHome(home);if(home.rooms.some(r=>!canOccupy({x:r.spawn[0],z:r.spawn[1]},home,navigationRadius)))throw Error('Spawn clearance')}catch{home.furnishings.pop();continue}
   if(!preservesRoutes()){home.furnishings.pop();continue}
   chosen=f;break;
  }
  if(chosen)audit.placements.push(chosen);else audit.omitted.push({room:room.id,kind,reason:'No fitting candidate preserving valid room spawns and existing connectivity'});
 }
}
// Before omission, use the same ordered narrow/desk/bed recovery as retained homes.
const fixtureSettings=JSON.parse(readFileSync(JSON.parse(rulesBytes).required_fixtures?.settings??'configs/automation/required-fixtures.json'));
audit.storageRecovery=[];
for(const omitted of [...audit.omitted].filter(r=>r.kind==='wardrobe')){
 const item={id:'auto-storage-recovery-'+omitted.room+'-'+audit.storageRecovery.length,kind:'wardrobe',room:omitted.room,x:home.rooms.find(r=>r.id===omitted.room).spawn[0],z:home.rooms.find(r=>r.id===omitted.room).spawn[1],rotation:0,source:'typical',evidence:{note:'공통 옷장 복구 예시'}};
 const snapshot={furnishings:structuredClone(home.furnishings),rooms:structuredClone(home.rooms)};
 const recovered=recoverStorage(home,item,parameters,fixtureSettings);audit.storageRecovery.push(recovered);
 // A recovered wardrobe (or a desk/bed it moved) must not cut an existing
 // room-to-room route; otherwise undo this one recovery and keep the omission.
 // recoverStorage may also move room starts (ensureSafeRoomStarts), so undo those too.
 if(recovered.status==='placed'&&!preservesRoutes()){home.furnishings=snapshot.furnishings;for(const saved of snapshot.rooms){const room=home.rooms.find(r=>r.id===saved.id);for(const key of Object.keys(room))delete room[key];Object.assign(room,saved);}recovered.status='reverted-room-connection';continue;}
 if(recovered.status==='placed'){
  audit.omitted.splice(audit.omitted.indexOf(omitted),1);audit.placements.push(recovered.after);
  for(const moved of recovered.moved){const i=audit.placements.findIndex(f=>f.id===moved.id);if(i>=0)audit.placements[i]=moved.after;}
 }
}
audit.afterNavigation=connected();audit.allRoomsConnected=audit.afterNavigation.every(r=>r.reachable);
audit.views=[];
for(const room of home.rooms){
 let view=automaticView({x:room.spawn[0],z:room.spawn[1]},home,parameters.view);
 const original=[...room.spawn],minimum=parameters.minimum_view_distance??0;
 if(view.clearDistance<minimum){
  const candidates=all.filter(p=>inRoom(p,room)&&Math.hypot(p.x-original[0],p.z-original[1])<parameters.view_spawn_search_radius&&canOccupy(p,home,navigationRadius));
  candidates.sort((a,b)=>Math.hypot(a.x-original[0],a.z-original[1])-Math.hypot(b.x-original[0],b.z-original[1]));
  for(const p of candidates){
   const proposed=automaticView(p,home,parameters.view);if(proposed.clearDistance<minimum)continue;
   room.spawn=[p.x,p.z];if(!preservesRoutes()){room.spawn=original;continue;}
   view=proposed;break;
  }
 }
 room.yaw=view.yaw;room.pitch=view.pitch;audit.views.push({room:room.id,originalSpawn:original,selectedSpawn:room.spawn,minimumDistance:minimum,minimumMet:view.clearDistance>=minimum,...view,basis:'Longest sampled free floor ray; floor collision proxy, not eye-level or observed camera proof.'});
}
home.start={x:start.spawn[0],z:start.spawn[1],yaw:start.yaw,pitch:start.pitch};
if(parameters.start_view)audit.startView=applyAutomaticStart(home,parameters.start_view);
audit.afterNavigation=connected();audit.allRoomsConnected=audit.afterNavigation.every(r=>r.reachable);
audit.afterActualNavigation=connected(.22);audit.allRoomsActuallyConnected=audit.afterActualNavigation.every(r=>r.reachable);
audit.afterConnectionGroups=connectionSnapshot(navigationRadius).groups;
audit.afterActualConnectionGroups=connectionSnapshot(.22).groups;
audit.allExistingRoomConnectionsPreserved=preservesRoutes();
if(!audit.allExistingRoomConnectionsPreserved)throw Error('Furnishing or spawn selection broke a preexisting room connection');
home.furnishingProvenance={reconstructed:false,method:'automatic-room-type-clearance-rules',catalogSha256:createHash('sha256').update(readFileSync(new URL('../viewer/src/furnishing-catalog.js',import.meta.url))).digest('hex')};
validateHome(home);writeFileSync(output+'/home.json',JSON.stringify(home,null,2)+'\n');writeFileSync(output+'/report.json',JSON.stringify(audit,null,2)+'\n');
console.log(JSON.stringify({rooms:home.rooms.length,furnishings:home.furnishings.length,connected:audit.afterNavigation,omitted:audit.omitted}));
