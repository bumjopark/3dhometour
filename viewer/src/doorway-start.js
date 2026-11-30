import {canOccupy,moveWithCollisions,pointInFootprint} from './navigation.js';
import {inspectRoomBoundaries,roomPolygon,structuralRoom} from './room-boundaries.js';
import {centralViewClearance} from './automatic-view.js';
import rules from '../../configs/automation/draft-screening.json' with {type:'json'};

// A comparison-only camera rule. Use the same measured, swept door gaps as the
// publication screen; never infer a doorway from a missing wall.
export function applyDoorwayStarts(home,{start=null,additionalRoom=null}={}) {
  if(start!=='doorway'||!home.automation)return [];
  const audit=inspectRoomBoundaries(home,rules),reports=[];
  const clear=(a,b)=>{const p=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home);return Math.hypot(p.x-b.x,p.z-b.z)<1e-6;};
  for(const room of home.rooms.filter(r=>r.autoKind==='bedroom'||r.id===additionalRoom)) {
    const poly=roomPolygon(structuralRoom(home,room,rules)),old={x:room.spawn[0],z:room.spawn[1]};
    const inside=p=>pointInFootprint(p,poly)&&canOccupy(p,home);
    // A bounded room grid proves connection to the existing valid room start.
    const step=.15,x0=Math.min(...poly.map(p=>p[0])),z0=Math.min(...poly.map(p=>p[1]));
    const width=Math.ceil((Math.max(...poly.map(p=>p[0]))-x0)/step)+1,height=Math.ceil((Math.max(...poly.map(p=>p[1]))-z0)/step)+1;
    const points=[],visited=new Set(),queue=[];
    if(width*height>40000){reports.push({room:room.id,status:'held',reason:'Room grid exceeds bounded search'});continue;}
    for(let j=0;j<height;j++)for(let i=0;i<width;i++)points.push({x:x0+i*step,z:z0+j*step});
    const valid=points.map(inside);
    points.forEach((p,i)=>{if(valid[i]&&Math.hypot(p.x-old.x,p.z-old.z)<step*2&&clear(old,p)){visited.add(i);queue.push(i);}});
    for(let k=0;k<queue.length;k++){const i=queue[k],x=i%width,z=Math.floor(i/width);for(const [dx,dz] of [[1,0],[-1,0],[0,1],[0,-1]]){
      if(x+dx<0||x+dx>=width||z+dz<0||z+dz>=height)continue;
      const j=i+dx+dz*width;if(!visited.has(j)&&valid[j]&&clear(points[i],points[j])){visited.add(j);queue.push(j);}
    }}
    const connected=p=>queue.some(i=>Math.hypot(points[i].x-p.x,points[i].z-p.z)<step*2&&clear(points[i],p));
    const cx=poly.reduce((s,p)=>s+p[0],0)/poly.length,cz=poly.reduce((s,p)=>s+p[1],0)/poly.length;
    const corners=poly.map(([x,z])=>{const d=Math.hypot(cx-x,cz-z);return {x:x+(cx-x)*.35/d,z:z+(cz-z)*.35/d};}).filter(p=>pointInFootprint(p,poly));
    const choices=[];
    for(const gap of audit.door_gaps.filter(g=>g.rooms.includes(room.id)))for(const offset of [.35,.5,.65])for(const fraction of [.5,.35,.65])for(const sign of [-1,1]){
      const axis=gap.axis,t=gap.from[axis]+fraction*(gap.to[axis]-gap.from[axis]),f=gap.from[1-axis]+sign*offset;
      const p=axis===0?{x:t,z:f}:{x:f,z:t};if(!inside(p)||!connected(p))continue;
      const corner=[...corners].sort((a,b)=>Math.hypot(b.x-p.x,b.z-p.z)-Math.hypot(a.x-p.x,a.z-p.z))[0];if(!corner)continue;
      const yaw=Math.atan2(p.x-corner.x,p.z-corner.z),clearance=centralViewClearance(p,yaw,home);
      if(clearance.centre.distance<.5)continue;
      choices.push({x:p.x,z:p.z,yaw,pitch:-.08,corner,door:{from:gap.from,to:gap.to,source:gap.source},clearance,offset,score:clearance.sector.distance+Math.min(4,clearance.centre.distance)*.15-offset*.1});
    }
    choices.sort((a,b)=>b.score-a.score);
    if(!choices.length){reports.push({room:room.id,button:room.name,status:'held',reason:'No safe connected observed-door position with an inward view'});continue;}
    const selected=choices[0];room.spawn=[selected.x,selected.z];room.yaw=selected.yaw;room.pitch=selected.pitch;
    reports.push({room:room.id,button:room.name,status:'applied',selected,candidates:choices.length,navigation_radius_m:.22});
  }
  return reports;
}
