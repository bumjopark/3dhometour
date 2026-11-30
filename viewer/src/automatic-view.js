/** Pick a repeatable initial look direction from free geometry, not source footage. */
import {canOccupy} from './navigation.js';
import {moveWithCollisions} from './navigation.js';
import {furnishingBounds,FURNISHING_CATALOG} from './furnishing-catalog.js';
export function automaticView(position,home,{directions=32,maximum=8,step=.1}={}) {
  if(!Number.isInteger(directions)||directions<4||directions>128||!Number.isFinite(maximum)||maximum<1||maximum>20||!Number.isFinite(step)||step<.02||step>.2)throw Error('Invalid automatic view parameters');
  if(!canOccupy(position,home))throw Error('Automatic view requires a safe position');
  let best={yaw:0,pitch:-.04,clearDistance:0};
  for(let i=0;i<directions;i++){
    const yaw=i*2*Math.PI/directions;let distance=0;
    for(let d=step;d<=maximum;d+=step){
      if(!canOccupy({x:position.x-Math.sin(yaw)*d,z:position.z-Math.cos(yaw)*d},home))break;
      distance=d;
    }
    if(distance>best.clearDistance+1e-7)best={yaw,pitch:-.04,clearDistance:distance};
  }
  return best;
}

// Conservative ground projection: even low furniture can dominate the lower
// centre of a view. Unlike a single ray, clipping checks the entire 60° sector.
function viewSolids(home) {
  const solids=(home.walls??[]).map(w=>{
    const [x,z]=w.from,[u,v]=w.to,t=w.thickness/2;
    return {id:w.id,kind:'wall',bounds:Math.abs(x-u)<1e-8?[x-t,Math.min(z,v),x+t,Math.max(z,v)]:[Math.min(x,u),z-t,Math.max(x,u),z+t]};
  });
  for(const f of home.furnishings??[])solids.push({id:f.id,kind:f.kind,bounds:furnishingBounds(f)});
  for(const f of [...home.obstacles??[],...home.exclusions??[]])solids.push({id:f.id,kind:'obstacle',bounds:f.bounds});
  const f=home.floor,poly=f.footprint??[[f.minX,f.minZ],[f.maxX,f.minZ],[f.maxX,f.maxZ],[f.minX,f.maxZ]];
  for(let i=0;i<poly.length;i++)solids.push({id:'floor-edge-'+i,kind:'boundary',points:[poly[i],poly[(i+1)%poly.length]]});
  return solids;
}
function clip(poly,value) {
  const result=[];
  for(let i=0;i<poly.length;i++){
    const a=poly[i],b=poly[(i+1)%poly.length],va=value(a),vb=value(b);
    if(va>=-1e-9)result.push(a);
    if((va>=0)!==(vb>=0)){const t=va/(va-vb);result.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);}
  }
  return result;
}
function segmentDistance(a,b) {
  const dx=b[0]-a[0],dz=b[1]-a[1],den=dx*dx+dz*dz;
  const t=den?Math.max(0,Math.min(1,-(a[0]*dx+a[1]*dz)/den)):0;
  return Math.hypot(a[0]+dx*t,a[1]+dz*t);
}
function sector(position,yaw,solids,half,maximum) {
  const forward=[-Math.sin(yaw),-Math.cos(yaw)],right=[Math.cos(yaw),-Math.sin(yaw)],slope=Math.tan(half);
  let distance=maximum,hit=null;
  for(const solid of solids){
    const b=solid.bounds,points=solid.points??[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]];
    let p=points.map(([x,z])=>{x-=position.x;z-=position.z;return [x*right[0]+z*right[1],x*forward[0]+z*forward[1]];});
    p=clip(clip(clip(p,a=>a[1]),a=>a[1]*slope-a[0]),a=>a[1]*slope+a[0]);
    for(let i=0;i<p.length;i++){const d=segmentDistance(p[i],p[(i+1)%p.length]);if(d<distance){distance=d;hit={id:solid.id,kind:solid.kind};}}
  }
  return {distance,hit};
}
export function centralViewClearance(position,yaw,home,{sector_degrees=60,maximum=8}={}) {
  if(!Number.isFinite(sector_degrees)||sector_degrees<=0||sector_degrees>=180||!Number.isFinite(maximum)||maximum<=0)throw Error('Invalid view sector');
  const solids=viewSolids(home);
  return {sector:sector(position,yaw,solids,sector_degrees*Math.PI/360,maximum),centre:sector(position,yaw,solids,1e-7,maximum)};
}

function reachableRoomGrid(home,room,{grid_step:step,navigation_radius:radius,room_margin:margin}) {
  const original={x:room.spawn[0],z:room.spawn[1]},[x0,z0,x1,z1]=room.bounds;
  const width=Math.floor((x1-x0-2*margin)/step)+1,height=Math.floor((z1-z0-2*margin)/step)+1;
  if(width<=0||height<=0||width*height>100000)throw Error('No bounded living-room grid');
  const points=Array.from({length:width*height},(_,i)=>({x:x0+margin+(i%width)*step,z:z0+margin+Math.floor(i/width)*step}));
  const valid=points.map(p=>canOccupy(p,home,radius));
  const clear=(a,b)=>{const p=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home,radius);return Math.hypot(p.x-b.x,p.z-b.z)<1e-6;};
  const seeds=points.map((p,i)=>i).filter(i=>valid[i]&&Math.hypot(points[i].x-original.x,points[i].z-original.z)<=step*2&&clear(original,points[i]));
  const visited=new Set(seeds),queue=[...seeds];
  for(let k=0;k<queue.length;k++){const i=queue[k],x=i%width,z=Math.floor(i/width);for(const [dx,dz]of [[1,0],[-1,0],[0,1],[0,-1]]){
    if(x+dx<0||x+dx>=width||z+dz<0||z+dz>=height)continue;
    const j=(z+dz)*width+x+dx;if(!valid[j]||visited.has(j)||!clear(points[i],points[j]))continue;visited.add(j);queue.push(j);
  }}
  return {original,points,queue};
}

/** Comparison-only: point at an approved window from the farthest safe region. */
export function photoWindowStart(home,parameters,{roomId,window,clearance_slack=.3}={}) {
  if(!window||!(clearance_slack>=0&&clearance_slack<=.5))throw Error('Invalid photo window search');
  const room=home.rooms.find(r=>r.id===roomId);if(!room)throw Error('Unknown photo room');
  const {original,points,queue}=reachableRoomGrid(home,room,parameters),solids=viewSolids(home);
  const candidates=queue.map(i=>{
    const p=points[i],distance=Math.hypot(p.x-window.position[0],p.z-window.position[2]);
    const yaw=Math.atan2(p.x-window.position[0],p.z-window.position[2]);
    // The walking sector remains conservative. Visibility uses eye height, so
    // a low bed is not treated as an opaque floor-to-ceiling wall.
    const eyeSolids=solids.filter(s=>{const f=(home.furnishings??[]).find(f=>f.id===s.id);if(!f)return true;const m=FURNISHING_CATALOG[f.kind];return (m.elevation??0)+m.size[1]>=Math.min(home.eyeHeight,window.position[1]-home.floor.y);});
    const centre=sector(p,yaw,eyeSolids,1e-7,parameters.maximum);
    const fan=sector(p,yaw,solids,parameters.sector_degrees*Math.PI/360,parameters.maximum);
    return {...p,yaw,pitch:Math.atan2(window.position[1]-home.floor.y-home.eyeHeight,distance),distance,sector:fan,centre,travel:Math.hypot(p.x-original.x,p.z-original.z)};
  }).filter(p=>p.centre.distance>=p.distance-.2);
  if(!candidates.length)throw Error('No reachable point has a clear line to the window');
  const maximumPossible=Math.max(...candidates.map(p=>p.sector.distance));
  const minimum=Math.min(parameters.minimum_distance,maximumPossible-clearance_slack);
  if(minimum<=0)throw Error('No meaningful front clearance to photo window');
  const accepted=candidates.filter(p=>p.sector.distance>=minimum);
  accepted.sort((a,b)=>b.distance-a.distance||b.sector.distance-a.sector.distance||a.travel-b.travel);
  return {room:room.id,original:{...original,yaw:room.yaw,pitch:room.pitch},selected:accepted[0],reachableCandidates:queue.length,acceptedViews:accepted.length,
    parameters:{...parameters,minimum_distance:minimum,clearance_slack},maximumPossibleClearance:maximumPossible,
    maximumVisibleWindowDistance:Math.max(...candidates.map(p=>p.distance)),basis:'Connected collision-free grid; exact window-centre look; farthest visible point meeting min(3m, maximum central-sector clearance minus 0.3m). Comparison only.'};
}

/** Living-room-only search. A swept grid path preserves the old spawn's routes. */
export function automaticStart(home,parameters,{roomId=null,window=null}={}) {
  const {grid_step:step,directions,sector_degrees:angle,minimum_distance:minimum,maximum,navigation_radius:radius,room_margin:margin,pitch,centre_weight:centreWeight=.65}=parameters;
  if(!(step>=.1&&step<=.5&&Number.isInteger(directions)&&directions>=8&&directions<=128&&angle>0&&angle<180&&minimum>=1&&minimum<=maximum&&maximum<=20&&radius>=.22&&radius<=.5&&margin>=radius&&centreWeight>=0&&centreWeight<=1&&Number.isFinite(pitch)))throw Error('Invalid automatic start parameters');
  const room=home.rooms.find(r=>roomId?r.id===roomId:r.autoKind==='living');if(!room)throw Error('Automatic start requires a generated room');
  const {original,points,queue}=reachableRoomGrid(home,room,parameters);
  const solids=viewSolids(home);let best=null,accepted=0;
  for(const index of queue){const p=points[index];for(let i=0;i<directions;i++){
    const yaw=i*2*Math.PI/directions;
    // The window centre must lie in the central 60° view, independently of
    // screen aspect ratio. Keep the existing clearance and scoring unchanged.
    if(window) {
      const target=Math.atan2(p.x-window.position[0],p.z-window.position[2]);
      const delta=Math.atan2(Math.sin(target-yaw),Math.cos(target-yaw));
      if(Math.abs(delta)>angle*Math.PI/360)continue;
    }
    const fan=sector(p,yaw,solids,angle*Math.PI/360,maximum);
    if(fan.distance<minimum)continue;accepted++;
    const rays=[-.5,-.25,0,.25,.5].map(t=>sector(p,yaw+t*angle*Math.PI/180,solids,1e-7,maximum).distance);
    const mean=rays.reduce((a,b)=>a+b,0)/rays.length,score=centreWeight*rays[2]+(1-centreWeight)*mean,travel=Math.hypot(p.x-original.x,p.z-original.z);
    if(!best||score>best.score+1e-7||(Math.abs(score-best.score)<1e-7&&travel<best.travel))best={x:p.x,z:p.z,yaw,pitch,score,travel,sector:fan,centre:sector(p,yaw,solids,1e-7,maximum)};
  }}
  if(!best)throw Error('No living-room start meets central view clearance; requires review');
  return {room:room.id,original:{...original,yaw:room.yaw,pitch:room.pitch},selected:best,reachableCandidates:queue.length,acceptedViews:accepted,parameters,basis:'Continuous central sector of conservative furniture/wall ground projections, then centre-weighted long free direction; connected to original room spawn. Eye height unchanged.'};
}

export function applyAutomaticStart(home,parameters) {
  const report=automaticStart(home,parameters),r=home.rooms.find(r=>r.id===report.room),p=report.selected;
  r.spawn=[p.x,p.z];r.yaw=p.yaw;r.pitch=p.pitch;home.start={x:p.x,z:p.z,yaw:p.yaw,pitch:p.pitch};return report;
}
