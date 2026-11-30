#!/usr/bin/env node
/** WO-153 A: find entrance strips that belong to no room (reading only).

A strip is the rectangle between one side of a closed room and a parallel observed
wall outside it, deeper than the usual bounds-to-wall offset and at most `maximum`
deep, that no room covers. It counts only when an observed door (walls on both
flanks, door width, crossable) lies on the extension of the room's perpendicular
side line and reaches into the strip. Every room the strip touches without a wall is
listed. Usage: find_entrance_strips.mjs HOME.json [HOME.json ...] > strips.json
*/
import {readFileSync} from 'node:fs';
import {gapCrossing} from '../viewer/src/room-boundaries.js';
import {wallGaps} from '../viewer/src/automatic-fixtures.js';
import rules from '../configs/automation/draft-screening.json' with {type:'json'};

export const STRIP={minimum_depth_m:.55,maximum_depth_m:1.0,minimum_length_m:.6,door_line_tolerance_m:rules.opening_edge_tolerance_m,door_end_tolerance_m:.15,wall_cover_open_below:.2};
const EPS=1e-7;
const span=(a,b)=>Math.max(0,Math.min(a[1],b[1])-Math.max(a[0],b[0]));
function wallCover(home,axis,fixed,lo,hi,tol=.15){
  // axis 0: horizontal line z=fixed over x in [lo,hi]; axis 1: vertical line x=fixed over z.
  const segs=(home.walls??[]).filter(w=>(Math.abs(w.from[0]-w.to[0])<EPS?1:0)===axis&&Math.abs(w.from[1-axis]-fixed)<=tol+(w.thickness??0)/2)
    .map(w=>[Math.max(lo,Math.min(w.from[axis],w.to[axis])),Math.min(hi,Math.max(w.from[axis],w.to[axis]))]).filter(([a,b])=>b>a).sort((a,b)=>a[0]-b[0]);
  let total=0,cur=null;for(const s of segs){if(!cur||s[0]>cur[1]){if(cur)total+=cur[1]-cur[0];cur=[...s];}else cur[1]=Math.max(cur[1],s[1]);}if(cur)total+=cur[1]-cur[0];
  return (hi-lo)>EPS?total/(hi-lo):1;
}
export function entranceStrips(home){
  const closed=new Set(rules.closed_room_kinds),out=[];
  const doors=wallGaps(home,{minimum_flank_length:.2,collinear_tolerance:.1,minimum_width:rules.minimum_door_gap_m,maximum_width:rules.maximum_door_gap_m}).filter(g=>gapCrossing(home,g));
  for(const room of home.rooms.filter(r=>closed.has(r.autoKind))){
    const [x0,z0,x1,z1]=room.bounds;
    // side: axis of the side line (0 = horizontal side), fixed coordinate, outward sign, span along the side.
    for(const side of [{axis:0,fixed:z0,out:-1,lo:x0,hi:x1},{axis:0,fixed:z1,out:1,lo:x0,hi:x1},{axis:1,fixed:x0,out:-1,lo:z0,hi:z1},{axis:1,fixed:x1,out:1,lo:z0,hi:z1}]){
      for(const w of (home.walls??[]).filter(w=>(Math.abs(w.from[0]-w.to[0])<EPS?1:0)===side.axis)){
        const depth=(w.from[1-side.axis]-side.fixed)*side.out;if(depth<STRIP.minimum_depth_m||depth>STRIP.maximum_depth_m)continue;
        const wl=[Math.min(w.from[side.axis],w.to[side.axis]),Math.max(w.from[side.axis],w.to[side.axis])];
        // Door on the extension of one perpendicular side line, reaching into the strip's depth range.
        const near=[side.fixed,w.from[1-side.axis]].sort((a,b)=>a-b);
        for(const d of doors){
          if(d.axis===side.axis)continue;
          const line=d.from[1-d.axis],perp=[side.lo,side.hi].find(v=>Math.abs(v-line)<=STRIP.door_line_tolerance_m);if(perp===undefined)continue;
          const dr=[Math.min(d.from[d.axis],d.to[d.axis]),Math.max(d.from[d.axis],d.to[d.axis])];if(span(dr,near)<STRIP.minimum_depth_m*.5)continue;
          // Strip along the side: from the door line across the wall's overlap, cut where another room's bounds start.
          let a=Math.max(Math.min(line,side.lo),wl[0]-.3),b=Math.min(Math.max(line,side.hi),wl[1]+.3);
          const others=home.rooms.filter(r=>r.id!==room.id);
          const inStrip=r=>{const ra=side.axis===0?[r.bounds[0],r.bounds[2]]:[r.bounds[1],r.bounds[3]],rd=side.axis===0?[r.bounds[1],r.bounds[3]]:[r.bounds[0],r.bounds[2]];return span(rd,near)>.05?ra:null;};
          for(const r of others){const ra=inStrip(r);if(!ra)continue;if(ra[0]>line&&ra[0]<b)b=ra[0];if(ra[1]<line&&ra[1]>a)a=ra[1];}
          if(b-a<STRIP.minimum_length_m)continue;
          // The door must sit at an end of the strip (WO-153 fix after the first comparison: a door
          // further along the room side, past the strip's end, is not the strip's entrance).
          if(Math.min(Math.abs(line-a),Math.abs(line-b))>STRIP.door_end_tolerance_m)continue;
          const rect=side.axis===0?[a,near[0],b,near[1]]:[near[0],a,near[1],b];
          if(others.some(r=>span([r.bounds[0],r.bounds[2]],[rect[0],rect[2]])>.05&&span([r.bounds[1],r.bounds[3]],[rect[1],rect[3]])>.05))continue;
          const openRooms=[room.id];
          for(const r of others){const ra=side.axis===0?[r.bounds[0],r.bounds[2]]:[r.bounds[1],r.bounds[3]],rd=side.axis===0?[r.bounds[1],r.bounds[3]]:[r.bounds[0],r.bounds[2]];
            const touchesEnd=(Math.abs(ra[0]-b)<.06||Math.abs(ra[1]-a)<.06)&&span(rd,near)>.05;
            if(touchesEnd&&wallCover(home,1-side.axis,Math.abs(ra[0]-b)<.06?b:a,near[0],near[1])<STRIP.wall_cover_open_below)openRooms.push(r.id);}
          out.push({room:room.id,button:room.name,kind:room.autoKind,strip:rect,depth_m:+depth.toFixed(3),wall:w.id,
            door:{from:d.from,to:d.to,width_m:+d.width.toFixed(3),walls:d.walls},doorOnSideLine:+perp.toFixed(3),openRooms,
            roomSideWallCover:+wallCover(home,side.axis,side.fixed,a,b).toFixed(2)});
        }
      }
    }
  }
  // One strip per room side and door.
  const seen=new Set();return out.filter(s=>{const k=s.room+s.strip.join();if(seen.has(k))return false;seen.add(k);return true;});
}
if(import.meta.url===`file://${process.argv[1]}`){
  const homes=process.argv.slice(2);if(!homes.length)throw Error('Usage: HOME.json [HOME.json ...]');
  console.log(JSON.stringify({rule:STRIP,homes:homes.map(p=>{const h=JSON.parse(readFileSync(p));return {home:h.id,path:p,strips:entranceStrips(h)};})},null,1));
}
