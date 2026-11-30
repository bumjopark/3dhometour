/** Read-only geometry audit. Room polygons take precedence over rectangular cells. */
import {canOccupy,moveWithCollisions,pointInFootprint} from './navigation.js';
import {wallGaps} from './automatic-fixtures.js';
const EPS=1e-7;
export function roomPolygon(room){
  if(room.polygon?.length)return room.polygon;
  if(room.footprint?.length)return room.footprint;
  const [a,b,c,d]=room.bounds;return [[a,b],[c,b],[c,d],[a,d]];
}
/** Derive read-only room outlines from observed wall alignment and the floor.
 * Old generated homes have cells rather than room polygons. Their edges may
 * bisect a wall or a hall. Only snap to an observed parallel wall with support;
 * a missing wall has no evidence to snap to and remains a failing shared edge.
 */
export function structuralRoom(home,room,rules){
  if(room.polygon?.length||room.footprint?.length)return {...room,geometrySource:'explicit-polygon'};
  const b=[...room.bounds],adjustments=[];
  for(const index of [0,1,2,3]){
    const perp=index%2,axis=1-perp,lo=b[axis],hi=b[axis+2],fixed=room.bounds[index];
    const candidates=(home.walls??[]).filter(w=>(Math.abs(w.from[0]-w.to[0])<EPS?1:0)===axis).map(w=>{
      const overlap=Math.max(0,Math.min(hi,Math.max(w.from[axis],w.to[axis]))-Math.max(lo,Math.min(w.from[axis],w.to[axis])));
      return {wall:w.id,fixed:w.from[perp],distance:Math.abs(w.from[perp]-fixed),overlap};
    }).filter(w=>w.distance<=(rules.room_wall_snap_distance_m??.55)&&w.overlap>=Math.max(.3,(hi-lo)*(rules.room_wall_snap_support_fraction??.25))
      &&(index<2?w.fixed<room.spawn[perp]-.22:w.fixed>room.spawn[perp]+.22));
    candidates.sort((a,b)=>a.distance-b.distance||b.overlap-a.overlap);
    if(candidates.length){b[index]=candidates[0].fixed;adjustments.push({edge:index,from:fixed,to:b[index],wall:candidates[0].wall});}
  }
  // Clip the actual (possibly concave) floor, not its envelope, by the room.
  const f=home.floor;let poly=(f.footprint??[[f.minX,f.minZ],[f.maxX,f.minZ],[f.maxX,f.maxZ],[f.minX,f.maxZ]]).map(p=>[...p]);
  for(const [axis,limit,sign] of [[0,b[0],1],[0,b[2],-1],[1,b[1],1],[1,b[3],-1]]){
    const out=[];
    for(let i=0;i<poly.length;i++){
      const a=poly[i],c=poly[(i+1)%poly.length],ain=(a[axis]-limit)*sign>=-EPS,cin=(c[axis]-limit)*sign>=-EPS;
      if(ain)out.push(a);
      if(ain!==cin){const t=(limit-a[axis])/(c[axis]-a[axis]);out.push(a.map((v,j)=>j===axis?limit:v+t*(c[j]-v)));}
    }poly=out;
  }
  poly=poly.filter((p,i)=>{const q=poly[(i+1)%poly.length];return Math.hypot(p[0]-q[0],p[1]-q[1])>EPS;});
  return {...room,polygon:poly,geometrySource:'observed-wall-aligned-cell-intersected-with-floor',geometryAdjustments:adjustments};
}
const inside=(p,room,home)=>pointInFootprint(p,roomPolygon(room))&&pointInFootprint(p,home.floor.footprint);
function edges(room){
  const p=roomPolygon(room),signed=p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0);
  return p.map((a,i)=>{const b=p[(i+1)%p.length],axis=Math.abs(a[0]-b[0])<EPS?1:0;
    if(Math.abs(a[1-axis]-b[1-axis])>EPS)throw Error('Room audit requires orthogonal polygons');
    const sign=Math.sign(b[axis]-a[axis])*Math.sign(signed)*(axis===0?-1:1);
    return {axis,fixed:a[1-axis],lo:Math.min(a[axis],b[axis]),hi:Math.max(a[axis],b[axis]),outward:sign};});
}
function merge(intervals){
  const out=[];for(const v of intervals.sort((a,b)=>a[0]-b[0])){const last=out.at(-1);if(last&&v[0]<=last[1]+EPS)last[1]=Math.max(last[1],v[1]);else out.push([...v]);}return out;
}
function subtract(lo,hi,covered){
  const out=[];let p=lo;for(const [a,b] of merge(covered)){if(a>p+EPS)out.push([p,Math.min(hi,a)]);p=Math.max(p,b);if(p>=hi-EPS)break;}if(p<hi-EPS)out.push([p,hi]);return out.filter(([a,b])=>b>a+EPS);
}
const point=(axis,t,fixed)=>axis===0?{x:t,z:fixed}:{x:fixed,z:t};
function coveredByWalls(home,edge,tolerance){
  const out=[];for(const w of home.walls??[]){
    const a=Math.abs(w.from[0]-w.to[0])<EPS?1:0,h=w.thickness/2;
    if(a===edge.axis){if(Math.abs(w.from[1-a]-edge.fixed)>tolerance+h)continue;out.push([Math.min(w.from[a],w.to[a]),Math.max(w.from[a],w.to[a])]);}
    else if(edge.fixed>=Math.min(w.from[a],w.to[a])-tolerance&&edge.fixed<=Math.max(w.from[a],w.to[a])+tolerance)out.push([w.from[1-a]-h,w.from[1-a]+h]);
  }return out.map(([a,b])=>[Math.max(edge.lo,a),Math.min(edge.hi,b)]).filter(([a,b])=>b>a);
}
/** A swept, production-collider path must actually cross the observed opening. */
export function gapCrossing(home,gap,offset=.35){
  const axis=gap.axis,lo=gap.from[axis],hi=gap.to[axis],fixed=gap.from[1-axis];
  for(const f of [.5,.35,.65]){
    const t=lo+(hi-lo)*f,a=point(axis,t,fixed-offset),b=point(axis,t,fixed+offset);
    if(!canOccupy(a,home)||!canOccupy(b,home))continue;
    const reached=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home);
    if(Math.hypot(reached.x-b.x,reached.z-b.z)<EPS)return {from:a,to:b,radius_m:.22,passed:true};
  }return null;
}
function nearBoundary(gap,room,tolerance){
  const t=(gap.from[gap.axis]+gap.to[gap.axis])/2,f=gap.from[1-gap.axis];
  return [...edges(room),...(room.geometryAdjustments?.length?edges({...room,polygon:null,footprint:null}):[])].some(e=>e.axis===gap.axis&&Math.abs(e.fixed-f)<=tolerance&&t>=e.lo-EPS&&t<=e.hi+EPS);
}
export function inspectRoomBoundaries(home,rules){
  const auditRooms=home.rooms.map(r=>structuralRoom(home,r,rules));
  const shared=[],missing=[],doorGaps=[],closed=r=>rules.closed_room_kinds.includes(r.autoKind);
  for(let i=0;i<auditRooms.length;i++)for(const b of auditRooms.slice(i+1)){
    const a=auditRooms[i];if((!closed(a)&&!closed(b))||[a,b].some(r=>r.autoKind==='balcony'))continue;
    for(const ea of edges(a))for(const eb of edges(b)){
      if(ea.axis!==eb.axis||ea.outward===eb.outward||Math.abs(ea.fixed-eb.fixed)>rules.shared_boundary_tolerance_m)continue;
      // Reject edges facing away from one another, or deeply overlapping cells.
      if((eb.fixed-ea.fixed)*ea.outward < -EPS&&!a.geometryAdjustments?.length&&!b.geometryAdjustments?.length)continue;
      const lo=Math.max(ea.lo,eb.lo),hi=Math.min(ea.hi,eb.hi);if(hi-lo<rules.minimum_shared_length_m)continue;
      const edge={axis:ea.axis,fixed:(ea.fixed+eb.fixed)/2,lo,hi};
      const split=[lo,hi,...(home.floor.footprint??[]).map(p=>p[edge.axis]).filter(t=>t>lo&&t<hi)].sort((x,y)=>x-y);
      const floorIntervals=[];
      for(let j=1;j<split.length;j++){
        const l=split[j-1],h=split[j];if(h-l<EPS)continue;
        const mid=(l+h)/2,pa=point(edge.axis,mid,ea.fixed-ea.outward*.01),pb=point(edge.axis,mid,eb.fixed-eb.outward*.01);
        if(!inside(pa,a,home)||!inside(pb,b,home))continue;
        floorIntervals.push([l,h]);
      }
      for(const [l,h] of merge(floorIntervals)){
        const gaps=subtract(l,h,coveredByWalls(home,{...edge,lo:l,hi:h},Math.abs(ea.fixed-eb.fixed)/2+rules.wall_boundary_tolerance_m));
        for(const [start,end] of gaps){
          const from=edge.axis===0?[start,edge.fixed]:[edge.fixed,start],to=edge.axis===0?[end,edge.fixed]:[edge.fixed,end];
          const row={rooms:[a.id,b.id],room_names:[a.name??a.id,b.name??b.id],from,to,axis:edge.axis,width_m:end-start,polygon_sources:[a,b].map(r=>r.geometrySource),passed:end-start<=rules.maximum_missing_wall_gap_m+EPS};
          shared.push(row);if(!row.passed)missing.push(row);
          if(end-start>=rules.minimum_door_gap_m-EPS&&end-start<=rules.maximum_door_gap_m+EPS){const crossing=gapCrossing(home,row);if(crossing)doorGaps.push({...row,crossing,source:'shared-room-boundary'});}
        }
      }
    }
  }
  // Include genuine doors into an unlabeled hall; never infer a door from a
  // whole missing side of a room. Both flanks must be observed physical walls.
  for(const gap of wallGaps(home,{minimum_flank_length:.2,collinear_tolerance:.1,minimum_width:rules.minimum_door_gap_m,maximum_width:rules.maximum_door_gap_m})){
    const crossing=gapCrossing(home,gap);if(!crossing)continue;
    const rooms=auditRooms.filter(r=>closed(r)&&nearBoundary(gap,r,rules.opening_edge_tolerance_m));
    if(!rooms.length)continue;
    doorGaps.push({...gap,width_m:gap.width,rooms:rooms.map(r=>r.id),room_names:rooms.map(r=>r.name??r.id),crossing,source:'observed-wall-flanks'});
  }
  const openings=auditRooms.filter(closed).map(room=>{
    const declared=(home.openings??[]).filter(o=>o.kind==='doorway'&&o.connects?.includes(room.id)).filter(o=>{
      const axis=Math.abs(o.from[0]-o.to[0])<EPS?1:0;
      return nearBoundary({...o,axis},room,rules.opening_edge_tolerance_m)&&gapCrossing(home,{...o,axis});
    });
    const inferred=doorGaps.filter(g=>g.rooms.includes(room.id));
    return {room:room.id,room_name:room.name??room.id,kind:room.autoKind,door_openings:declared.map(o=>o.id),inferred_gaps:inferred,passed:declared.length+inferred.length>0};
  });
  return {shared_gaps:shared,missing_walls:missing,openings,door_gaps:doorGaps,room_polygons:auditRooms.map(r=>({room:r.id,room_name:r.name,polygon:r.polygon??r.footprint,source:r.geometrySource,adjustments:r.geometryAdjustments??[]})),room_geometry:'Explicit polygons where present; otherwise observed-wall aligned cells intersected with the real floor. Derived outlines are evidence-limited when source labels merge a hall or balcony. No home edits.'};
}
