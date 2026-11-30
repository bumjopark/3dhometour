/** Full rectangle containment, including concave notches between its corners. */
import {pointInFootprint} from './navigation.js';
import {furnishingBounds,rectanglesOverlap} from './furnishing-catalog.js';

function edgeCrossesInterior(a,b,r) {
  const eps=1e-8,lo=[r[0]+eps,r[1]+eps],hi=[r[2]-eps,r[3]-eps];
  let enter=0,leave=1;
  for(let axis=0;axis<2;axis++){
    const delta=b[axis]-a[axis];
    if(Math.abs(delta)<1e-12){if(a[axis]<lo[axis]||a[axis]>hi[axis])return false;continue;}
    const u=(lo[axis]-a[axis])/delta,v=(hi[axis]-a[axis])/delta;
    enter=Math.max(enter,Math.min(u,v));leave=Math.min(leave,Math.max(u,v));
    if(enter>leave)return false;
  }
  return leave>=enter;
}

export function rectangleInsidePolygon(bounds,polygon) {
  const [x0,z0,x1,z1]=bounds;
  if(![[x0,z0],[x1,z0],[x1,z1],[x0,z1]].every(([x,z])=>pointInFootprint({x,z},polygon)))return false;
  return !polygon.some((p,i)=>edgeCrossesInterior(p,polygon[(i+1)%polygon.length],bounds));
}

export function fixtureInsideRoomFloor(home,room,item) {
  const b=furnishingBounds(item),r=room.bounds,poly=room.polygon??room.footprint;
  if(b[0]<r[0]-1e-8||b[1]<r[1]-1e-8||b[2]>r[2]+1e-8||b[3]>r[3]+1e-8)return false;
  if(!poly)return true; // Keep the existing bounds fallback for missing structure.
  if(!rectangleInsidePolygon(b,poly))return false;
  return !home.walls.some(w=>{
    const [x,z]=w.from,[xx,zz]=w.to,t=w.thickness/2;
    const solid=Math.abs(x-xx)<1e-8?[x-t,Math.min(z,zz),x+t,Math.max(z,zz)]:[Math.min(x,xx),z-t,Math.max(x,xx),z+t];
    return rectanglesOverlap(b,solid);
  });
}
