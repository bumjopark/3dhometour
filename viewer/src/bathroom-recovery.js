/** First retain an observed development layout with <=15cm fixture translations. */
import {furnishingBounds,rectanglesOverlap,FURNISHING_CATALOG} from './furnishing-catalog.js';
import {fixtureInsideRoomFloor} from './room-footprint.js';
import {validateHome} from './validate-home.js';
import {noteRejection} from './rejections.js';
import {fixtureGroundBounds} from './mesh-interior-spec.js';
export const WATER_KINDS=new Set(['shower','shower-compact','bathtub']);
export const BATH_KINDS=new Set(['toilet','basin',...WATER_KINDS]);

/** Width of the usable strip, rather than a single ray through its centre. */
export function toiletFrontSpace(home,toilet,{width=.4,depth=.45}={}){
 const dir=[Math.sin(toilet.rotation),Math.cos(toilet.rotation)],side=[dir[1],-dir[0]],half=FURNISHING_CATALOG.toilet.size[2]/2;
 const origin=[toilet.x+dir[0]*half,toilet.z+dir[1]*half];
 const world=(s,t)=>[origin[0]+side[0]*s+dir[0]*t,origin[1]+side[1]*s+dir[1]*t];
 const polygon=[world(-width/2,0),world(width/2,0),world(width/2,depth),world(-width/2,depth)];
 const solids=home.walls.map(w=>{const t=w.thickness/2,[x,z]=w.from,[xx,zz]=w.to;return {id:w.id,type:'wall',bounds:Math.abs(x-xx)<1e-8?[x-t,Math.min(z,zz),x+t,Math.max(z,zz)]:[Math.min(x,xx),z-t,Math.max(x,xx),z+t]};});
 for(const f of home.furnishings.filter(f=>f.id!==toilet.id))solids.push({id:f.id,type:f.kind,bounds:furnishingBounds(f)});
 for(const f of (home.meshInterior?.fixtures??[]).filter(f=>f.collision))solids.push({id:f.id,type:f.type,bounds:fixtureGroundBounds(f)});
 const clip=(points,axis,edge,sign)=>{
  const out=[];for(let i=0;i<points.length;i++){const a=points[i],b=points[(i+1)%points.length],da=(a[axis]-edge)*sign,db=(b[axis]-edge)*sign;
   if(da>=0)out.push(a);if((da>=0)!==(db>=0)){const t=da/(da-db);out.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);}
  }return out;
 };
 const obstacles=[];
 for(const solid of solids){const b=solid.bounds;
  let points=[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]].map(p=>{const dx=p[0]-origin[0],dz=p[1]-origin[1];return [dx*side[0]+dz*side[1],dx*dir[0]+dz*dir[1]];});
  points=clip(clip(clip(points,0,-width/2,1),0,width/2,-1),1,0,1);
  const area=Math.abs(points.reduce((s,a,i)=>{const b=points[(i+1)%points.length];return s+a[0]*b[1]-a[1]*b[0];},0))/2;
  if(area>1e-10)obstacles.push({...solid,distance:Math.max(0,Math.min(...points.map(p=>p[1])))});
 }
 obstacles.sort((a,b)=>a.distance-b.distance);const availableDepth=obstacles[0]?.distance??null,blockers=obstacles.filter(x=>x.distance<depth-1e-7);
 return {passed:blockers.length===0,width,requiredDepth:depth,availableDepth,polygon,origin,direction:dir,blockers,nearest:obstacles[0]??null,ray:toiletFrontClearance(home,toilet)};
}
export function nudgeBathroom(home,room,reference,settings,preserve){
 const before=home.furnishings,rooms=structuredClone(home.rooms),items=reference.filter(f=>f.room===room.id&&BATH_KINDS.has(f.kind));
 const restoreRooms=()=>{for(const prior of rooms)Object.assign(home.rooms.find(r=>r.id===prior.id),structuredClone(prior));};
 const report={room:room.id,button:room.name,status:'failed',method:'local-translations-first',maximum_translation:settings.nudge_maximum??.15,candidates:{},testedLayouts:0,attempts:[]};
 if(!items.some(f=>WATER_KINDS.has(f.kind))){report.reason='Reference has no water fixture';return report;}
 home.furnishings=before.filter(f=>!(f.room===room.id&&BATH_KINDS.has(f.kind)));
 const max=report.maximum_translation,step=settings.nudge_step??.03,options=[];
 for(const f of items){const proposals=[];
  const bounds=furnishingBounds(f),deltas=[new Set([0]),new Set([0])],poly=room.polygon??room.footprint??[];
  for(let axis=0;axis<2;axis++){
   for(let i=-Math.round(max/step);i<=Math.round(max/step);i++)deltas[axis].add(i*step);
   const edges=[room.bounds[axis],room.bounds[axis+2],...poly.map(p=>p[axis])];
   for(const w of home.walls)if(Math.abs(w.from[axis]-w.to[axis])<1e-8)edges.push(w.from[axis]-w.thickness/2,w.from[axis]+w.thickness/2);
   for(const edge of edges)for(const side of [axis,axis+2]){const delta=edge-bounds[side];if(Math.abs(delta)<=max+1e-9)deltas[axis].add(delta);}
  }
  for(const dx of deltas[0])for(const dz of deltas[1]){
   if(Math.hypot(dx,dz)>max+1e-9)continue;
   const n={...f,x:f.x+dx,z:f.z+dz};if(!fixtureInsideRoomFloor(home,room,n))continue;
   home.furnishings.push(n);try{validateHome(home);proposals.push(n);}catch(e){noteRejection('bathroom-recovery:proposal',e)}finally{home.furnishings.pop();}
  }
  proposals.sort((a,b)=>Math.hypot(a.x-f.x,a.z-f.z)-Math.hypot(b.x-f.x,b.z-f.z));report.candidates[f.id]=proposals.length;options.push(proposals);
 }
 const visit=(i,chosen)=>{
  if(i===items.length){report.testedLayouts++;home.furnishings.push(...chosen);let ok=false;try{ok=preserve();}catch(e){noteRejection('bathroom-recovery:route-check',e)}
   report.attempts.push({positions:chosen.map(f=>({id:f.id,x:f.x,z:f.z})),passed:ok});
   if(ok){report.status='placed';report.placements=chosen;return true;}
   home.furnishings.splice(-chosen.length);restoreRooms();return false;
  }
  for(const f of options[i])if(!chosen.some(g=>rectanglesOverlap(furnishingBounds(f),furnishingBounds(g)))&&visit(i+1,[...chosen,f]))return true;
  return false;
 };
 if(!visit(0,[])){home.furnishings=before;restoreRooms();report.reason='All <=15cm translations failed';}
 return report;
}
export function toiletFrontClearance(home,toilet){
 const size=FURNISHING_CATALOG.toilet.size,dir=[Math.sin(toilet.rotation),Math.cos(toilet.rotation)];
 const p=[toilet.x+dir[0]*size[2]/2,toilet.z+dir[1]*size[2]/2];
 const solids=home.walls.map(w=>{const t=w.thickness/2,[x,z]=w.from,[xx,zz]=w.to;return {id:w.id,bounds:Math.abs(x-xx)<1e-8?[x-t,Math.min(z,zz),x+t,Math.max(z,zz)]:[Math.min(x,xx),z-t,Math.max(x,xx),z+t]};});
 for(const f of home.furnishings.filter(f=>f.id!==toilet.id))solids.push({id:f.id,bounds:furnishingBounds(f)});
 let best={distance:null,hit:null};
 for(const s of solids){let lo=0,hi=Infinity;for(let a=0;a<2;a++){if(Math.abs(dir[a])<1e-8){if(p[a]<s.bounds[a]||p[a]>s.bounds[a+2]){hi=-1;break;}}else {const t0=(s.bounds[a]-p[a])/dir[a],t1=(s.bounds[a+2]-p[a])/dir[a];lo=Math.max(lo,Math.min(t0,t1));hi=Math.min(hi,Math.max(t0,t1));}}
  if(hi>=lo&&(best.distance===null||lo<best.distance))best={distance:lo,hit:s.id};
 }return {...best,under_045:best.distance!==null&&best.distance<.45,origin:p,direction:dir,definition:'Ray from centre of toilet front face in local +z direction to nearest wall/fixture footprint'};
}
