import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {canOccupy,moveWithCollisions,roomAt} from '../viewer/src/navigation.js';
import {exteriorWindows} from '../viewer/src/exterior-photos.js';
const [config,output]=process.argv.slice(2);if(existsSync(output))throw Error('Keep prior result');
const cfg=JSON.parse(readFileSync(config)),step=.1,report={config,config_sha256:createHash('sha256').update(readFileSync(config)).digest('hex'),script_sha256:createHash('sha256').update(readFileSync(import.meta.filename)).digest('hex'),homes:[],status:'passed'};
for(const [id,photo] of Object.entries(cfg.homes)) {
 const raw=readFileSync('viewer/public/homes/'+id+'.json'),home=JSON.parse(raw),f=home.floor;
 const windows=exteriorWindows(home,photo);
 const row={id,home_sha256:createHash('sha256').update(raw).digest('hex'),windows:[],gridStep:step,scope:'Grid angle samples plus continuous full-sphere coverage bound; unseen directions use illustrative city/sky'};report.homes.push(row);
 const width=Math.floor((f.maxX-f.minX)/step)+1,height=Math.floor((f.maxZ-f.minZ)/step)+1,points=Array.from({length:width*height},(_,i)=>({x:f.minX+(i%width)*step,z:f.minZ+Math.floor(i/width)*step}));
 const valid=points.map(p=>canOccupy(p,home)),safe=points.map((p,i)=>valid[i]&&canOccupy(p,home,.26));
 const close=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z)<1e-5;
 const clear=(a,b)=>close(moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home),b);
 const links=new Map();
 function neighbors(i) {if(links.has(i))return links.get(i);const x=i%width,z=Math.floor(i/width),a=[];
  for(const [dx,dz]of [[1,0],[-1,0],[0,1],[0,-1]]){const xx=x+dx,zz=z+dz,j=zz*width+xx;if(xx>=0&&xx<width&&zz>=0&&zz<height&&safe[j]&&clear(points[i],points[j]))a.push(j);}links.set(i,a);return a;}
 function near(p){return points.map((q,i)=>({i,d:Math.hypot(q.x-p.x,q.z-p.z)})).filter(r=>safe[r.i]&&r.d<.3&&clear(p,points[r.i])).sort((a,b)=>a.d-b.d).map(r=>r.i);}
 function path(start,end) {
  if(clear(start,end))return [start,end];
  const seeds=near(start),dest=new Set(near(end)),q=[...seeds],parent=new Int32Array(points.length).fill(-2);for(const i of seeds)parent[i]=-1;
  let found;
  for(let head=0;head<q.length;head++){const i=q[head];if(dest.has(i)){found=i;break;}for(const j of neighbors(i))if(parent[j]===-2){parent[j]=i;q.push(j);}}
  if(found===undefined)return null;
  const raw=[end];for(let i=found;i!==-1;i=parent[i])raw.push(points[i]);raw.push(start);raw.reverse();
  const simplified=[raw[0]];let i=0;while(i<raw.length-1){let j=raw.length-1;while(j>i+1&&!clear(raw[i],raw[j]))j--;simplified.push(raw[j]);i=j;}return simplified;
 }
 for(const win of windows) {
  const a=win.rotationY||0,n=[Math.sin(a),Math.cos(a)],t=[Math.cos(a),-Math.sin(a)],eye=f.y+home.eyeHeight;
  const angles=[],elevations=[];
  for(let i=0;i<points.length;i++)if(valid[i]){const p=points[i],distance=(p.x-win.position[0])*n[0]+(p.z-win.position[2])*n[1];if(distance<=0)continue;
   for(const side of [-1,1]){const dx=win.position[0]+t[0]*side*win.size[0]/2-p.x,dz=win.position[2]+t[1]*side*win.size[0]/2-p.z;angles.push(Math.atan2(dx*t[0]+dz*t[1],distance));
    for(const up of [-1,1])elevations.push(Math.atan2(win.position[1]+up*win.size[1]/2-eye,Math.hypot(dx,dz)));}}
  const anchor=photo.photos[win.id]?.anchor ?? [win.position[0],win.position[2]];
  const maxDistance=Math.max(...[[f.minX,f.minZ],[f.minX,f.maxZ],[f.maxX,f.minZ],[f.maxX,f.maxZ]].map(([x,z])=>Math.hypot(x-anchor[0],z-anchor[1])));
  const room=home.rooms.find(r=>r.id===(photo.windowRooms?.[win.id] ?? (win.photoMask?'living':win.id.replace('-plan-window',''))))||roomAt({x:win.position[0]+n[0],z:win.position[2]+n[1]},home)||[...home.rooms].sort((a,b)=>Math.hypot(a.spawn[0]-win.position[0],a.spawn[1]-win.position[2])-Math.hypot(b.spawn[0]-win.position[0],b.spawn[1]-win.position[2]))[0];
  const w={id:win.id,position:win.position,size:win.size,rotationY:a,room:room.id,photo:!!photo.photos[win.id],angleDegrees:[Math.min(...angles)*180/Math.PI,Math.max(...angles)*180/Math.PI],verticalDegrees:[Math.min(...elevations)*180/Math.PI,Math.max(...elevations)*180/Math.PI],continuousCoverage:{allFloorCornersInsideSphere:maxDistance<cfg.radius,maxFloorDistance:maxDistance,radius:cfg.radius,fallbackSphereRadius:75},views:[]};row.windows.push(w);
  if(cfg.measureClosestApproach){
   const nearby=points.map((p,i)=>({p,i,d:(p.x-win.position[0])*n[0]+(p.z-win.position[2])*n[1],l:Math.abs((p.x-win.position[0])*t[0]+(p.z-win.position[2])*t[1])}))
    .filter(v=>safe[v.i]&&v.d>0&&v.l<=win.size[0]/2&&roomAt(v.p,home)?.id===room.id).sort((a,b)=>a.d-b.d);
   let closest=null;for(const v of nearby){if(path({x:room.spawn[0],z:room.spawn[1]},v.p)){closest={position:v.p,normalDistance:v.d};break;}}
   w.closestApproach={...closest,gridStep:step,planningRadius:.26,physicalRadius:.22,scope:'Closest reachable sampled position aligned with the aperture; unchanged furniture/collisions, not a continuous analytic optimum'};
  }
  const used=[];
  for(const [name,distance,side] of [['one-metre',1,0],['half-metre',.5,0],['oblique',.5,win.size[0]*.3]]) {
   const desired={x:win.position[0]+n[0]*distance+t[0]*side,z:win.position[2]+n[1]*distance+t[1]*side};
   const normalError=p=>Math.abs((p.x-win.position[0])*n[0]+(p.z-win.position[2])*n[1]-distance);
   // A bed can block the centre of a window while its side remains reachable.
   // Preserve the requested normal distance before minimising lateral movement.
   // The .07m planning margin leaves room for one real .105m walking step;
   // actual captures still use the unchanged frozen .20m distance gate.
   const candidates=[desired,...points.filter((p,i)=>safe[i]&&Math.hypot(p.x-desired.x,p.z-desired.z)<2.5)].filter(p=>canOccupy(p,home)&&roomAt(p,home)?.id===room.id&&used.every(q=>Math.hypot(p.x-q.x,p.z-q.z)>.25)).sort((a,b)=>(Number(normalError(a)>.07)-Number(normalError(b)>.07)) || (normalError(a)>.07 ? normalError(a)-normalError(b) : 0) || Math.hypot(a.x-desired.x,a.z-desired.z)-Math.hypot(b.x-desired.x,b.z-desired.z));
   let route,target;for(const p of candidates){route=path({x:room.spawn[0],z:room.spawn[1]},p);if(route){target=p;break;}}
   if(target)used.push(target);
   w.views.push({name,desired,target,path:route,reachable:!!route,requested_distance:distance,planned_normal_distance:target?(target.x-win.position[0])*n[0]+(target.z-win.position[2])*n[1]:null,
     target_adjustment:target?Math.hypot(target.x-desired.x,target.z-desired.z):null});if(!route)report.status='partial';
  }
 }
}
writeFileSync(output,JSON.stringify(report,null,2)+'\n');console.log(report.status,report.homes.map(h=>[h.id,h.windows.length,h.windows.flatMap(w=>w.views).filter(v=>v.reachable).length]));
