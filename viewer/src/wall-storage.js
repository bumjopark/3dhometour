/** Whole rear-face support, using rendered catalog orientation (+z front). */
import {FURNISHING_CATALOG,furnishingBounds,rectanglesOverlap} from './furnishing-catalog.js';
import {applianceAnchors} from './wall-appliances.js';

export const STORAGE_KINDS = new Set(['wardrobe','wardrobe-narrow']);

/** Semantic room bounds may be inset from the supporting physical wall face. */
export function storageRoomFit(home,room,item,settings={}) {
 const b=furnishingBounds(item),r=room.bounds,centreInside=item.x>=r[0]&&item.x<=r[2]&&item.z>=r[1]&&item.z<=r[3];
 const wallOverlaps=home.walls.filter(w=>{
  const [x,z]=w.from,[xx,zz]=w.to,t=w.thickness/2;
  return rectanglesOverlap(b,Math.abs(x-xx)<1e-8?[x-t,Math.min(z,zz),x+t,Math.max(z,zz)]:[Math.min(x,xx),z-t,Math.max(x,xx),z+t]);
 }).map(w=>w.id);
 const roomOverlaps=(home.rooms??[]).filter(other=>other.id!==room.id&&rectanglesOverlap(b,other.bounds)).map(other=>({room:other.id,button:other.name}));
 const support=storageWallSupport(home,item,settings);
 return {passed:centreInside&&!wallOverlaps.length&&!roomOverlaps.length&&support.supported,centreInside,wallOverlaps,roomOverlaps,supported:support.supported,
  outsideRoomCm:[Math.max(0,r[0]-b[0]),Math.max(0,r[1]-b[1]),Math.max(0,b[2]-r[2]),Math.max(0,b[3]-r[3])].map(v=>v*100)};
}

export function storageWallSupport(home,f,{maximum_back_gap=.03,numeric_tolerance=1e-6}={}) {
 const cfg={maximum_back_gap},eps=numeric_tolerance;
 const windows=(home.meshInterior?.fixtures??[]).filter(f=>['window','living-window'].includes(f.type));
  const [width,height,depth]=FURNISHING_CATALOG[f.kind].size;
  const front=[Math.sin(f.rotation),Math.cos(f.rotation)],tangent=[Math.cos(f.rotation),-Math.sin(f.rotation)];
  const back=[f.x-front[0]*depth/2,f.z-front[1]*depth/2];
  const ends=[-1,1].map(sign=>[back[0]+sign*width/2*tangent[0],back[1]+sign*width/2*tangent[1]]);
  const walls=home.walls.map(w=>{
   const dx=w.to[0]-w.from[0],dz=w.to[1]-w.from[1],length=Math.hypot(dx,dz),tx=dx/length,tz=dz/length;
   const alignment=Math.abs(tx*tangent[0]+tz*tangent[1]);
   const projections=ends.map(p=>(p[0]-w.from[0])*tx+(p[1]-w.from[1])*tz).sort((a,b)=>a-b);
   const gap=(back[0]-w.from[0])*front[0]+(back[1]-w.from[1])*front[1]-w.thickness/2;
   const parallel=alignment>=1-eps,fullWidth=projections[0]>=-eps&&projections[1]<=length+eps&&length>=width-eps;
   const glass=windows.some(win=>{
    const vx=win.position[0]-w.from[0],vz=win.position[2]-w.from[1],along=vx*tx+vz*tz;
    return Math.abs(vx*tz-vz*tx)<.3&&along+win.size[0]/2>projections[0]&&along-win.size[0]/2<projections[1];
   });
   return {wall:w.id,from:w.from,to:w.to,length,thickness:w.thickness,height:w.height,alignment,gap,projections,
    coveredWidth:Math.max(0,Math.min(length,projections[1])-Math.max(0,projections[0])),parallel,fullWidth,glass,
    supported:parallel&&fullWidth&&gap>=-eps&&gap<=cfg.maximum_back_gap+eps&&w.height>=height-eps&&!glass};
  });
 return {width,height,depth,back,ends,supported:walls.some(w=>w.supported),supportingWalls:walls.filter(w=>w.supported),parallelWalls:walls.filter(w=>w.parallel).sort((a,b)=>Math.abs(a.gap)-Math.abs(b.gap))};
}

export function storageAnchors(home,room,kind,settings={}) {
 const size=FURNISHING_CATALOG[kind].size,gap=settings.maximum_back_gap??.03,endMargin=settings.wall_end_margin??.08,step=settings.sample_step??.12;
 const base=applianceAnchors(home,room,size,{gap,endMargin}),all=[...base];
 for(const a of base){
  const w=home.walls.find(w=>w.id===a.wall),length=Math.hypot(w.to[0]-w.from[0],w.to[1]-w.from[1]),tx=(w.to[0]-w.from[0])/length,tz=(w.to[1]-w.from[1])/length;
  for(let d=step;d<length;d+=step)for(const sign of [-1,1])all.push({...a,x:a.x+tx*d*sign,z:a.z+tz*d*sign});
 }
 const seen=new Set();return all.filter(a=>{
  const key=[a.x,a.z,a.rotation].map(n=>n.toFixed(6)).join(':');if(seen.has(key))return false;seen.add(key);
  const f={kind,...a},r=room.bounds;
  if(a.x<r[0]||a.x>r[2]||a.z<r[1]||a.z>r[3])return false;
  return storageRoomFit(home,room,f,settings).passed;
 });
}
