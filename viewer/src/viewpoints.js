import { viewerFov } from './viewer-projection.js';

export const tourFov = (aspect, wide, nominal = 65) => wide ? 70 : viewerFov(aspect, nominal);

export function roomView(room) {
  return { x: room.spawn[0], z: room.spawn[1], yaw: room.yaw ?? 0, pitch: room.pitch ?? 0 };
}

// Fit the real floor outline and tall example furniture. A rectangle around
// an L-shaped plan contains an empty corner, so centering that rectangle wastes
// screen space. Solve camera distance and screen-plane offset together instead.
export function overviewView(floor, aspect, fov, height = 2.1) {
  const target = [(floor.minX + floor.maxX) / 2, floor.y + height / 2, (floor.minZ + floor.maxZ) / 2];
  const normalize = v => { const n = Math.hypot(...v); return v.map(x => x / n); };
  const back = normalize([-0.95, 1.1, 1.15]);
  const right = normalize([back[2], 0, -back[0]]);
  const up = [back[1]*right[2], back[2]*right[0]-back[0]*right[2], -back[1]*right[0]];
  const dot = (a,b) => a.reduce((s,x,i) => s+x*b[i],0);
  const tanV = Math.tan(fov * Math.PI / 360)/1.1, tanH = tanV * aspect;
  const outline = floor.footprint ?? [[floor.minX,floor.minZ],[floor.maxX,floor.minZ],[floor.maxX,floor.maxZ],[floor.minX,floor.maxZ]];
  const points = outline.flatMap(([x,z]) => [floor.y,floor.y+height].map(y => {
    const p=[x-target[0],y-target[1],z-target[2]];
    return [dot(p,right),dot(p,up),dot(p,back)];
  }));
  const span = (axis,tan) => [Math.max(...points.map(p=>p[axis]+tan*p[2])),Math.min(...points.map(p=>p[axis]-tan*p[2]))];
  const [maxH,minH]=span(0,tanH),[maxV,minV]=span(1,tanV);
  const distance=Math.max((maxH-minH)/(2*tanH),(maxV-minV)/(2*tanV),Math.max(...points.map(p=>p[2]))+.1);
  // Center the projected outline, rather than the world-space interval. Depth
  // makes those midpoints differ on the axis that is not limiting the fit.
  const center = (axis,tan,highBound,lowBound) => {
    let low=highBound-tan*distance,high=lowBound+tan*distance;
    for(let i=0;i<40;i++) {
      const mid=(low+high)/2,projected=points.map(p=>(p[axis]-mid)/(distance-p[2]));
      if(Math.max(...projected)+Math.min(...projected)>0)low=mid;else high=mid;
    }
    return (low+high)/2;
  };
  const offsetH=center(0,tanH,maxH,minH),offsetV=center(1,tanV,maxV,minV);
  const centered=target.map((x,i)=>x+right[i]*offsetH+up[i]*offsetV);
  return { target:centered, position:centered.map((x,i)=>x+back[i]*distance), distance };
}
