#!/usr/bin/env node
/** Collision-aware flood fill; prove a swept path from the exact start to every room spawn. */
import {readFileSync,writeFileSync,existsSync,mkdirSync}from'node:fs';
import {dirname}from'node:path';
import {canOccupy,moveWithCollisions}from'../viewer/src/navigation.js';
import {validateHome}from'../viewer/src/validate-home.js';
import {chooseRoomWalkTarget}from'../viewer/src/room-walk-target.js';
const args=process.argv.slice(2),[input,output]=args;if(!input||!output)throw Error('Usage: home.json NEW-report.json [--planning-radius METERS]');if(existsSync(output))throw Error('Output exists');
const planningRadius=args.includes('--planning-radius')?Number(args[args.indexOf('--planning-radius')+1]):.22;
if(!Number.isFinite(planningRadius)||planningRadius<.22||planningRadius>.5)throw Error('Planning radius must be .22..0.5 metres');
const preferredClearance=args.includes('--prefer-clearance')?Number(args[args.indexOf('--prefer-clearance')+1]):planningRadius;
const clearancePenalty=args.includes('--clearance-penalty')?Number(args[args.indexOf('--clearance-penalty')+1]):4;
if(!Number.isFinite(preferredClearance)||preferredClearance<planningRadius||preferredClearance>.5||!Number.isFinite(clearancePenalty)||clearancePenalty<0)throw Error('Invalid preferred clearance');
const home=validateHome(JSON.parse(readFileSync(input))),step=.1;
const w=Math.floor((home.floor.maxX-home.floor.minX)/step)+1,h=Math.floor((home.floor.maxZ-home.floor.minZ)/step)+1;
const valid=new Uint8Array(w*h),visited=new Uint8Array(w*h),parent=new Int32Array(w*h).fill(-1);
const point=i=>({x:home.floor.minX+i%w*step,z:home.floor.minZ+Math.floor(i/w)*step}),close=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z)<1e-6;
const clear=(a,b)=>{
  const buffered=canOccupy(a,home,planningRadius)&&canOccupy(b,home,planningRadius);
  // Exact room spawns are fixed evidence. Short connectors may use the actual
  // camera radius; long shortcuts must retain the configured route clearance.
  if(!buffered&&Math.hypot(b.x-a.x,b.z-a.z)>.5)return false;
  return close(moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home,buffered?planningRadius:.22),b);
};
for(let i=0;i<valid.length;i++)valid[i]=+canOccupy(point(i),home,planningRadius);
function neighbors(t){return Array.from(valid.keys()).filter(i=>valid[i]&&Math.hypot(point(i).x-t.x,point(i).z-t.z)<=step*(planningRadius>.22?4:2)).sort((a,b)=>Math.hypot(point(a).x-t.x,point(a).z-t.z)-Math.hypot(point(b).x-t.x,point(b).z-t.z));}
const gridEdges=new Map();
function edgeClear(i,j){const key=Math.min(i,j)+':'+Math.max(i,j);if(!gridEdges.has(key))gridEdges.set(key,clear(point(i),point(j)));return gridEdges.get(key);}
const seeds=neighbors(home.start).filter(i=>clear(home.start,point(i)));if(!seeds.length)throw Error('No grid connection from exact start');
const queue=[...seeds];for(const i of queue)visited[i]=1;
for(let head=0;head<queue.length;head++){const i=queue[head];for(const[dx,dz]of[[1,0],[-1,0],[0,1],[0,-1]]){const x=i%w+dx,z=Math.floor(i/w)+dz;if(x<0||x>=w||z<0||z>=h)continue;const j=z*w+x;if(!valid[j]||visited[j]||!edgeClear(i,j))continue;visited[j]=1;parent[j]=i;queue.push(j);}}
const reachablePoints=queue.map(point);
const rooms=home.rooms.map(r=>{const selection=chooseRoomWalkTarget(r,home,reachablePoints),t=selection?.target,
 i=t?neighbors(t).find(i=>visited[i]&&clear(point(i),t)):undefined;let path=[];
 if(i!==undefined){let j=i;while(j!==-1){path.push(point(j));j=parent[j];}path.reverse();path=[{x:home.start.x,z:home.start.z},...path,t];}
 return {id:r.id,reachable:i!==undefined,targetSelection:selection,meters:path.slice(1).reduce((s,p,i)=>s+Math.hypot(p.x-path[i].x,p.z-path[i].z),0),path};});
// Reuse cached grid edges for nearest-room tours, avoiding detours via the
// original start. Every shortcut still passes the production swept collider.
const edgeCache=new Map();
function edges(i){
  if(edgeCache.has(i))return edgeCache.get(i);
  const out=[];
  for(const [dx,dz]of [[1,0],[-1,0],[0,1],[0,-1]]){
    const x=i%w+dx,z=Math.floor(i/w)+dz,j=z*w+x;
    if(x>=0&&x<w&&z>=0&&z<h&&valid[j]&&edgeClear(i,j))out.push(j);
  }
  edgeCache.set(i,out);return out;
}
// Clearance is a route preference, not a smaller camera or a removed obstacle.
// Narrow original doors remain traversable with the real22cm collider.
const margins=Array.from(valid,(v,i)=>{
  if(!v)return 0;
  for(let radius=preferredClearance;radius>planningRadius+.001;radius-=.02)if(canOccupy(point(i),home,radius))return radius;
  return planningRadius;
});
function preferredTree(starts){
  const par=new Int32Array(w*h).fill(-1),cost=new Float64Array(w*h).fill(Infinity),heap=[];
  const push=(i,c)=>{let k=heap.length;heap.push([i,c]);while(k){const p=(k-1)>>1;if(heap[p][1]<=c)break;heap[k]=heap[p];k=p;}heap[k]=[i,c];};
  const pop=()=>{const first=heap[0],last=heap.pop();if(heap.length){let k=0;while(k*2+1<heap.length){let c=k*2+1;if(c+1<heap.length&&heap[c+1][1]<heap[c][1])c++;if(heap[c][1]>=last[1])break;heap[k]=heap[c];k=c;}heap[k]=last;}return first;};
  for(const i of starts){cost[i]=0;push(i,0);}
  while(heap.length){const [i,at]=pop();if(at!==cost[i])continue;for(const j of edges(i)){
    const penalty=clearancePenalty*(preferredClearance-Math.min(margins[i],margins[j]))/Math.max(.01,preferredClearance-planningRadius);
    const next=at+step*(1+penalty);if(next<cost[j]){cost[j]=next;par[j]=i;push(j,next);}
  }}return {par,cost};
}
function length(path){return path.slice(1).reduce((s,p,i)=>s+Math.hypot(p.x-path[i].x,p.z-path[i].z),0);}
function shortcut(a,b){
  if(!clear(a,b))return false;
  if(preferredClearance<=planningRadius||Math.hypot(b.x-a.x,b.z-a.z)<=.5)return true;
  return canOccupy(a,home,preferredClearance)&&canOccupy(b,home,preferredClearance)&&close(moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home,preferredClearance),b);
}
function simplify(path){if(!path.length)return [];const out=[path[0]];let i=0;while(i<path.length-1){let j=path.length-1;while(j>i+1&&!shortcut(path[i],path[j]))j--;out.push(path[j]);i=j;}return out;}
const walks=[],remaining=rooms.filter(r=>r.reachable).map(r=>({id:r.id,target:r.path.at(-1)}));let previous={x:home.start.x,z:home.start.z};
while(remaining.length){
  const starts=neighbors(previous).filter(i=>clear(previous,point(i))),q=[...starts];
  let par,distances;
  if(preferredClearance>planningRadius){const tree=preferredTree(starts);par=tree.par;distances=tree.cost;}
  else{par=new Int32Array(w*h).fill(-1);distances=new Int32Array(w*h).fill(-1);
    for(const i of starts)distances[i]=0;
    for(let head=0;head<q.length;head++)for(const j of edges(q[head]))if(distances[j]<0){distances[j]=distances[q[head]]+1;par[j]=q[head];q.push(j);}}
  const candidates=remaining.map(r=>{
    const indices=neighbors(r.target).filter(i=>Number.isFinite(distances[i])&&distances[i]>=0&&clear(point(i),r.target));
    indices.sort((a,b)=>distances[a]-distances[b]);return {...r,index:indices[0],distance:distances[indices[0]]};
  }).sort((a,b)=>a.distance-b.distance);
  const next=candidates[0],raw=[next.target];let j=next.index;
  if(j===undefined)throw Error('Tour lost a proven room connection');
  while(j!==-1){raw.push(point(j));j=par[j];}raw.push(previous);raw.reverse();
  const path=simplify(raw);walks.push({room:next.id,path,meters:length(path)});
  previous=next.target;remaining.splice(remaining.findIndex(r=>r.id===next.id),1);
}
const result={home:home.id,gridStep:step,cameraRadius:.22,planningRadius,preferredClearance,clearancePenalty,endpointConnectorRadius:.22,maximumEndpointConnectorMeters:.5,reachableCells:queue.length,rooms,walks,walkMeters:walks.reduce((s,w)=>s+w.meters,0),passed:rooms.every(r=>r.reachable),scope:'Swept collision paths with examples. Optional clearance-weighted routes keep long shortcuts buffered and retain short narrow-door segments with the real22cm collider. Real keyboard walking remains a separate mandatory check.'};mkdirSync(dirname(output),{recursive:true});writeFileSync(output,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({...result,walks:walks.map(({path,...r})=>r),rooms:rooms.map(({path,...r})=>r)}));if(!result.passed)process.exitCode=1;
