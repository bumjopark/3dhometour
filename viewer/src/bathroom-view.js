/** A reachable doorway-side view of sanitary fixtures, using generated geometry only. */
import {canOccupy,moveWithCollisions} from './navigation.js';
import {furnishingBounds,FURNISHING_CATALOG} from './furnishing-catalog.js';

const distance=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z);
const clear=(home,a,b,r)=>distance(moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home,r),b)<1e-6;
function intersection(a,b,box) {
  let lo=0,hi=1;
  for(const [x,d,min,max] of [[a.x,b.x-a.x,box[0],box[2]],[a.z,b.z-a.z,box[1],box[3]]]) {
    if(Math.abs(d)<1e-10){if(x<min||x>max)return null;continue;}
    const u=(min-x)/d,v=(max-x)/d;lo=Math.max(lo,Math.min(u,v));hi=Math.min(hi,Math.max(u,v));
    if(lo>hi)return null;
  }
  return [lo,hi];
}
export function fixtureVisible(home,position,target,height) {
  const solids=home.walls.map(w=>({bounds:Math.abs(w.from[0]-w.to[0])<1e-8?
    [w.from[0]-w.thickness/2,Math.min(w.from[1],w.to[1]),w.from[0]+w.thickness/2,Math.max(w.from[1],w.to[1])]:
    [Math.min(w.from[0],w.to[0]),w.from[1]-w.thickness/2,Math.max(w.from[0],w.to[0]),w.from[1]+w.thickness/2],height:w.height}));
  solids.push(...home.furnishings.filter(f=>f.id!==target.id).map(f=>({bounds:furnishingBounds(f),height:FURNISHING_CATALOG[f.kind].size[1]})));
  return !solids.some(s=>{const t=intersection(position,target,s.bounds);return t&&t[0]<.999&&Math.min(...t.map(v=>home.eyeHeight+(height-home.eyeHeight)*v))<s.height;});
}
export function applyBathroomViews(home,gaps,settings,preserve=()=>true) {
  if(!settings?.enabled)return [];
  const step=settings.grid_step,radius=settings.camera_radius,f=home.floor;
  const w=Math.floor((f.maxX-f.minX)/step)+1,h=Math.floor((f.maxZ-f.minZ)/step)+1;
  const points=Array.from({length:w*h},(_,i)=>({x:f.minX+i%w*step,z:f.minZ+Math.floor(i/w)*step}));
  const valid=points.map(p=>canOccupy(p,home,radius)),seen=new Uint8Array(points.length),queue=[];
  for(let i=0;i<points.length;i++)if(valid[i]&&distance(points[i],home.start)<step*2&&clear(home,home.start,points[i],radius)){queue.push(i);seen[i]=1;}
  for(let k=0;k<queue.length;k++)for(const [dx,dz] of [[1,0],[-1,0],[0,1],[0,-1]]){
    const i=queue[k],x=i%w+dx,z=Math.floor(i/w)+dz,j=z*w+x;
    if(x<0||x>=w||z<0||z>=h||seen[j]||!valid[j]||!clear(home,points[i],points[j],radius))continue;
    seen[j]=1;queue.push(j);
  }
  return home.rooms.filter(r=>r.autoKind==='bath').map(room=>{
    const before={spawn:room.spawn,yaw:room.yaw,pitch:room.pitch};
    const fixtures=home.furnishings.filter(f=>f.room===room.id);
    const target=fixtures.find(f=>['bathtub','shower','shower-compact'].includes(f.kind))??fixtures.find(f=>f.kind==='toilet');
    if(!target)return {room:room.id,status:'held',reason:'No water fixture or toilet'};
    const height=target.kind.startsWith('shower')?1:.55;
    const near=gaps.filter(g=>g.position.x>=room.bounds[0]-.25&&g.position.x<=room.bounds[2]+.25&&g.position.z>=room.bounds[1]-.25&&g.position.z<=room.bounds[3]+.25);
    const candidates=queue.map(i=>points[i]).filter(p=>p.x>room.bounds[0]&&p.x<room.bounds[2]&&p.z>room.bounds[1]&&p.z<room.bounds[3])
      .filter(p=>distance(p,target)>=settings.minimum_target_distance&&fixtureVisible(home,p,target,height))
      .map(p=>{const d=distance(p,target),entry=near.length?Math.min(...near.map(g=>distance(p,g.position))):distance(p,{x:room.spawn[0],z:room.spawn[1]});
        return {...p,d,entry,score:Math.min(d,settings.preferred_target_distance)-settings.entry_weight*entry};})
      .sort((a,b)=>b.score-a.score||a.x-b.x||a.z-b.z);
    if(!candidates.length)return {room:room.id,status:'held',reason:'No reachable unobstructed fixture view',before};
    let selected=null,rejectedByRouteGuard=0;
    for(const candidate of candidates){
      room.spawn=[candidate.x,candidate.z];room.yaw=Math.atan2(candidate.x-target.x,candidate.z-target.z);
      room.pitch=Math.max(-.75,Math.atan2(height-home.eyeHeight,candidate.d));
      if(preserve()){selected=candidate;break;}
      Object.assign(room,before);rejectedByRouteGuard++;
    }
    if(!selected)return {room:room.id,status:'held',reason:'Fixture view must preserve the caller walking routes and valid starts',before,rejectedByRouteGuard};
    return {room:room.id,status:'changed',target:target.id,targetKind:target.kind,before,after:{spawn:room.spawn,yaw:room.yaw,pitch:room.pitch},selected,candidates:candidates.length,rejectedByRouteGuard};
  });
}
