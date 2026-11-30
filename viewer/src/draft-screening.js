/** Renderer-free checks for automatically generated drafts; never edits a home. */
import {furnishingBounds} from './furnishing-catalog.js';
import {canOccupy,moveWithCollisions} from './navigation.js';
import {centralViewClearance} from './automatic-view.js';
import {inspectRoomBoundaries} from './room-boundaries.js';
import settings from '../../configs/automation/draft-screening.json' with {type:'json'};
const contained=(a,b,e)=>a[0]>=b[0]-e&&a[1]>=b[1]-e&&a[2]<=b[2]+e&&a[3]<=b[3]+e;
export function screenDraft(home,rules=settings) {
 const furniture=[],openings=[],starts=[],errors=[];
 for(const item of home.furnishings??[]){
  const room=home.rooms.find(r=>r.id===item.room),box=furnishingBounds(item);
  const semantic=!rules.kitchen_fixture_kinds.includes(item.kind)||['kitchen','dining'].includes(room?.autoKind);
  const sanitary=!rules.bath_fixture_kinds.includes(item.kind)||room?.autoKind==='bath';
  const inside=!!room&&contained(box,room.bounds,rules.room_containment_tolerance_m);
  const row={id:item.id,kind:item.kind,room:item.room,bounds:box,inside_room:inside,kitchen_in_kitchen_or_dining:semantic,bath_in_bath:sanitary,passed:inside&&semantic&&sanitary};furniture.push(row);
  if(!row.passed)errors.push({type:'fixture-room',...row});
 }
 // Generated structural window/door frames span walls by design. Other solid
 // mesh fixtures must have an explicit owner or an unambiguous containing room.
 for(const item of home.meshInterior?.fixtures??[]){
  if(['window','living-window','door-frame'].includes(item.type)||item.collision===false)continue;
  const c=Math.abs(Math.cos(item.rotationY??0)),s=Math.abs(Math.sin(item.rotationY??0)),[w,,d]=item.size;
  const dx=(w*c+d*s)/2,dz=(w*s+d*c)/2,box=[item.position[0]-dx,item.position[2]-dz,item.position[0]+dx,item.position[2]+dz];
  const rooms=home.rooms.filter(r=>(!item.room||item.room===r.id)&&contained(box,r.bounds,rules.room_containment_tolerance_m));
  const row={id:item.id,kind:item.type,room:item.room??null,bounds:box,containing_rooms:rooms.map(r=>r.id),passed:rooms.length===1};furniture.push(row);
  if(!row.passed)errors.push({type:'mesh-fixture-room',...row});
 }
 for(const room of home.rooms){
  if(rules.version===1&&rules.closed_room_kinds.includes(room.autoKind)){
   const doors=(home.openings??[]).filter(o=>o.kind==='doorway'&&o.connects?.includes(room.id)).filter(o=>{
    const p={x:(o.from[0]+o.to[0])/2,z:(o.from[1]+o.to[1])/2},n=Math.abs(o.from[0]-o.to[0])<1e-6?{x:1,z:0}:{x:0,z:1};
    const b=room.bounds,edge=Math.min(Math.abs(p.x-b[0]),Math.abs(p.x-b[2]),Math.abs(p.z-b[1]),Math.abs(p.z-b[3]));
    if(edge>rules.opening_edge_tolerance_m)return false;
    const a={x:p.x-.25*n.x,z:p.z-.25*n.z},z={x:p.x+.25*n.x,z:p.z+.25*n.z};
    const arrived=moveWithCollisions(a,{x:z.x-a.x,z:z.z-a.z},home);
    return canOccupy(a,home)&&canOccupy(z,home)&&Math.hypot(arrived.x-z.x,arrived.z-z.z)<1e-6;
   });
   const row={room:room.id,kind:room.autoKind,door_openings:doors.map(o=>o.id),passed:doors.length>0};openings.push(row);if(!row.passed)errors.push({type:'missing-door-opening',...row});
  }
  const position={x:room.spawn[0],z:room.spawn[1]},view=centralViewClearance(position,room.yaw??home.start.yaw??0,home);
  const row={room:room.id,room_name:room.name??room.id,front_distance_m:view.centre.distance,hit:view.centre.hit,required_m:rules.front_clearance_m,passed:canOccupy(position,home)&&view.centre.distance>=rules.front_clearance_m};starts.push(row);if(!row.passed)errors.push({type:'blocked-room-start',...row});
 }
 const boundaries=rules.version>=2?inspectRoomBoundaries(home,rules):null;
 if(boundaries){openings.push(...boundaries.openings);for(const row of openings)if(!row.passed)errors.push({type:'missing-door-opening',...row});for(const row of boundaries.missing_walls)errors.push({type:'missing-shared-wall',...row});}
 return {version:rules.version,status:errors.length?'failed':'passed',passed:errors.length===0,home:home.id,furniture,openings,starts,errors,boundaries,
  scope:'Fixture ownership, observed shared-room walls, passable declared doors or measured door-size gaps, and half-metre centre clearance. No home edits. Not a plan accuracy or photorealism claim.'};
}

export function screenDraftVersionOne(home){return screenDraft(home,{...settings,version:1,closed_room_kinds:['bedroom','bath','dress','utility','alpha']});}
