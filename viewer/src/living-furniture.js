import {applianceAnchors} from './wall-appliances.js';
import {FURNISHING_CATALOG, furnishingBounds, rectanglesOverlap} from './furnishing-catalog.js';

// Both catalog models face local +z. The rendered TV screen front is z=.0215.
export const TV_SCREEN_OFFSET = .0215;
const forward = f => [Math.sin(f.rotation), Math.cos(f.rotation)];

export function livingPairMetrics(tv, sofa) {
  const [nx,nz]=forward(tv), [sx,sz]=forward(sofa);
  const dx=sofa.x-tv.x, dz=sofa.z-tv.z;
  return {screenToSofaFront:dx*nx+dz*nz-TV_SCREEN_OFFSET-FURNISHING_CATALOG.sofa.size[2]/2,
    lateralOffset:Math.abs(dx*nz-dz*nx), facingDot:nx*sx+nz*sz};
}

export function clearsLivingWindows(home,item,clearance) {
  const b=furnishingBounds(item);
  return !(home.meshInterior?.fixtures??[]).filter(f=>['window','living-window'].includes(f.type)).some(f=>{
    const [x,,z]=f.position, [w,,d]=f.size, angle=f.rotationY??0;
    const c=Math.abs(Math.cos(angle)),s=Math.abs(Math.sin(angle));
    const tangent=w/2+.08, normal=d/2+clearance;
    return rectanglesOverlap(b,[x-c*tangent-s*normal,z-s*tangent-c*normal,x+c*tangent+s*normal,z+s*tangent+c*normal]);
  });
}

/** Keep the original room rectangle; a supporting wall does not enlarge it. */
export function livingCandidateInsideRoom(home,room,item) {
  const b=furnishingBounds(item),r=room.bounds;
  return b[0]>=r[0]-1e-7&&b[1]>=r[1]-1e-7&&b[2]<=r[2]+1e-7&&b[3]<=r[3]+1e-7;
}

/** Move a quarter-turn anchor only along its inward wall normal, never along the wall. */
export function insetLivingAnchor(room,anchor,maximumBackGap) {
  const {item}=anchor,[nx,nz]=forward(item),b=furnishingBounds(item),r=room.bounds;
  const shift=Math.max(0,nx>.5?r[0]-b[0]:nx<-.5?b[2]-r[2]:nz>.5?r[1]-b[1]:b[3]-r[3]);
  const backGap=anchor.backGap+shift;
  if(backGap>maximumBackGap)return null;
  if(shift===0)return anchor;
  return {...anchor,item:{...item,x:item.x+nx*shift,z:item.z+nz*shift},backGap};
}

/** Geometric proposals only. The caller must validate collisions, spawns and routes. */
export function livingFurnitureCandidates(home,room,settings) {
  const {wall_gap:gap,wall_end_margin:endMargin,window_clearance:clearance,
    minimum_distance:min,maximum_distance:max,target_distance:target,distance_step:step,
    maximum_lateral_offset:lateral,maximum_back_gap:maximumBackGap=gap}=settings;
  if(!(min>0&&max>=min&&step>0&&gap>=0&&clearance>=0&&Number.isFinite(maximumBackGap)&&maximumBackGap>=gap))throw Error('Invalid living pair settings');
  const item=(kind,p)=>({kind,room:room.id,x:p.x,z:p.z,rotation:p.rotation});
  const fits=f=>livingCandidateInsideRoom(home,room,f)&&clearsLivingWindows(home,f,clearance);
  const anchors=kind=>applianceAnchors(home,room,FURNISHING_CATALOG[kind].size,{gap,endMargin})
    .map(p=>insetLivingAnchor(room,{item:item(kind,p),wall:p.wall,backGap:p.backGap},maximumBackGap))
    .filter(p=>p&&fits(p.item));
  const televisions=anchors('tv-console'),sofas=anchors('sofa'),pairs=[];
  for(const tv of televisions){
    for(const sofa of sofas){
      const m=livingPairMetrics(tv.item,sofa.item);
      if(m.facingDot<-.999999&&m.lateralOffset<=lateral&&m.screenToSofaFront>=min-1e-7&&m.screenToSofaFront<=max+1e-7)
        pairs.push({tv,sofa,metrics:m,sofaWallBacked:true});
    }
    for(let distance=min;distance<=max+1e-7;distance+=step){
      const [nx,nz]=forward(tv.item),offset=TV_SCREEN_OFFSET+FURNISHING_CATALOG.sofa.size[2]/2+distance;
      const sofa={item:item('sofa',{x:tv.item.x+nx*offset,z:tv.item.z+nz*offset,rotation:tv.item.rotation+Math.PI}),wall:null,backGap:null};
      if(fits(sofa.item))pairs.push({tv,sofa,metrics:livingPairMetrics(tv.item,sofa.item),sofaWallBacked:false});
    }
  }
  pairs.sort((a,b)=>Number(b.sofaWallBacked)-Number(a.sofaWallBacked)||Math.abs(a.metrics.screenToSofaFront-target)-Math.abs(b.metrics.screenToSofaFront-target));
  return {pairs,televisions,sofas};
}
