/** Preserve proven room connections even when the initial entrance is isolated. */
import {canOccupy,moveWithCollisions} from './navigation.js';

export function roomConnections(home,{step=.15,radius=.22}={}) {
 if(!Number.isFinite(step)||step<=0||!Number.isFinite(radius)||radius<.22)throw Error('Positive grid step and at least22cm physical clearance required');
 const floor=home.floor,w=Math.floor((floor.maxX-floor.minX)/step)+1,h=Math.floor((floor.maxZ-floor.minZ)/step)+1;
 const points=Array.from({length:w*h},(_,i)=>({x:floor.minX+i%w*step,z:floor.minZ+Math.floor(i/w)*step}));
 const valid=points.map(p=>canOccupy(p,home,radius)),component=new Int32Array(points.length).fill(-1);
 const clear=(a,b)=>{const reached=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home,radius);return Math.hypot(reached.x-b.x,reached.z-b.z)<1e-6;};
 let count=0;
 for(let start=0;start<points.length;start++){
  if(!valid[start]||component[start]>=0)continue;
  const id=count++,queue=[start];component[start]=id;
  for(let k=0;k<queue.length;k++){
   const i=queue[k],x=i%w,z=Math.floor(i/w);
   for(const [dx,dz] of [[1,0],[-1,0],[0,1],[0,-1]]){
    const xx=x+dx,zz=z+dz,j=zz*w+xx;
    if(xx<0||xx>=w||zz<0||zz>=h||!valid[j]||component[j]>=0||!clear(points[i],points[j]))continue;
    component[j]=id;queue.push(j);
   }
  }
 }
 const parents=Array.from({length:count},(_,i)=>i);
 const root=i=>{while(parents[i]!==i){parents[i]=parents[parents[i]];i=parents[i];}return i;};
 const join=(a,b)=>{a=root(a);b=root(b);if(a!==b)parents[Math.max(a,b)]=Math.min(a,b);};
 const connections=target=>{
  if(!canOccupy(target,home,radius))return [];
  const ids=[];
  for(let i=0;i<points.length;i++)if(valid[i]&&Math.hypot(points[i].x-target.x,points[i].z-target.z)<step*1.5&&clear(points[i],target))ids.push(component[i]);
  return [...new Set(ids)];
 };
 const targets=home.rooms.map(room=>({id:room.id,button_name:room.name??room.id,components:connections({x:room.spawn[0],z:room.spawn[1]})}));
 // An exact room target can safely join grid islands through short, swept
 // connectors. No relocation, wall removal or smaller camera is involved.
 for(const r of targets)for(const id of r.components.slice(1))join(r.components[0],id);
 const grouped=new Map();
 const rooms=targets.map(r=>{
  const id=r.components.length?root(r.components[0]):null;
  if(id!==null){if(!grouped.has(id))grouped.set(id,[]);grouped.get(id).push(r.id);}
  return {id:r.id,button_name:r.button_name,component:id,valid_target:id!==null};
 });
 const groups=[...grouped.values()].map(ids=>ids.sort()).sort((a,b)=>a.join('|').localeCompare(b.join('|')));
 const reachableRoots=new Set(connections(home.start).map(root));
 return {radius,step,groups,rooms,reachable:rooms.map(r=>({id:r.id,reachable:r.component!==null&&reachableRoots.has(r.component)}))};
}

export function preservesRoomConnections(before,after) {
 if(before.radius!==after.radius||before.step!==after.step)throw Error('Connection snapshots must use identical grid and radius');
 return before.groups.every(group=>after.groups.some(current=>group.every(id=>current.includes(id))));
}
