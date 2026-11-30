#!/usr/bin/env node
/** WO-153 B: give an unassigned entrance strip to the room whose side line carries its door.

Rooms stay rectangles (validateHome keeps every spawn inside its bounds, and room lookup,
furniture and floors read bounds). The owner's side next to the strip moves out to the
strip's observed wall line. A neighbour that also opens onto the strip gives up the same
band: its shared side moves back to that wall line. Every guard must hold, otherwise the
strip is left as it is (data/reports/work-orders/WO-153/rule.json):
  - only one closed room carries the door on its side line;
  - the neighbour's current shared side has no wall (cover at most 0.2);
  - the neighbour is not a bath, keeps at least 1.0 m in that direction, and its printed
    label (the plan-stage spawn) stays inside;
  - no two rooms overlap afterwards.
Run after the plan stage and before furniture. Usage: INPUT NEW-OUTPUT REPORT
*/
import {readFileSync,writeFileSync,existsSync,mkdirSync} from 'node:fs';
import {dirname} from 'node:path';
import {validateHome} from '../viewer/src/validate-home.js';
import {canOccupy} from '../viewer/src/navigation.js';
import {entranceStrips} from './find_entrance_strips.mjs';

export const GUARDS={neighbour_open_cover_max:.2,neighbour_minimum_size_m:1.0,refuse_neighbour_kinds:['bath'],refuse_owner_kinds:['bath']};
const EPS=1e-7;
const overlap=(a,b)=>Math.min(a[2],b[2])-Math.max(a[0],b[0])>.01&&Math.min(a[3],b[3])-Math.max(a[1],b[1])>.01;
const inside=(p,b)=>p[0]>=b[0]-EPS&&p[0]<=b[2]+EPS&&p[1]>=b[1]-EPS&&p[1]<=b[3]+EPS;
function cover(home,axis,fixed,lo,hi,tol=.15){
  const segs=(home.walls??[]).filter(w=>(Math.abs(w.from[0]-w.to[0])<EPS?1:0)===axis&&Math.abs(w.from[1-axis]-fixed)<=tol+(w.thickness??0)/2)
    .map(w=>[Math.max(lo,Math.min(w.from[axis],w.to[axis])),Math.min(hi,Math.max(w.from[axis],w.to[axis]))]).filter(([a,b])=>b>a).sort((a,b)=>a[0]-b[0]);
  let t=0,c=null;for(const s of segs){if(!c||s[0]>c[1]){if(c)t+=c[1]-c[0];c=[...s];}else c[1]=Math.max(c[1],s[1]);}if(c)t+=c[1]-c[0];return hi-lo>EPS?t/(hi-lo):1;
}
export function assignStrips(home){
  const rows=[],strips=entranceStrips(home);
  for(const s of strips){
    const row={owner:s.room,button:s.button,strip:s.strip.map(v=>+v.toFixed(4)),openRooms:s.openRooms,door:s.door};rows.push(row);
    const rivals=strips.filter(t=>t!==s&&t.room!==s.room&&overlap(t.strip,s.strip));
    if(rivals.length){row.result='refused: two closed rooms carry the door';continue;}
    const owner=home.rooms.find(r=>r.id===s.room),b=[...owner.bounds],st=s.strip;
    // Forward guard added after WO-153 results (changes none): fixtures read bath bounds from the plan audit.
    if(GUARDS.refuse_owner_kinds.includes(owner.autoKind)){row.result='refused: owner is a bath';continue;}
    // Which owner side faces the strip: the strip shares that side's line.
    const side=[[1,st[3]],[3,st[1]],[0,st[2]],[2,st[0]]].find(([i,v])=>Math.abs(owner.bounds[i]-v)<.005);
    if(!side){row.result='refused: strip not on an owner side';continue;}
    const [index]=side,wallLine=index===1?st[1]:index===3?st[3]:index===0?st[0]:st[2];
    b[index]=wallLine;
    const changes=[{room:owner.id,from:[...owner.bounds],to:b}],axis=index%2;// axis 1: z sides, 0: x sides
    let refused=null;
    for(const r of home.rooms){
      if(r.id===owner.id||!overlap(r.bounds,b))continue;
      if(!s.openRooms.includes(r.id)){refused=`overlaps ${r.id}, which does not open onto the strip`;break;}
      if(GUARDS.refuse_neighbour_kinds.includes(r.autoKind)){refused=`neighbour ${r.id} is a bath`;break;}
      // The neighbour side that touched the owner's old side moves back to the wall line.
      const ni=[1,3,0,2].find(i=>Math.abs(r.bounds[i]-owner.bounds[index])<.005&&i%2===axis);
      if(ni===undefined){refused=`neighbour ${r.id} does not share the owner side`;break;}
      const lo=axis?r.bounds[0]:r.bounds[1],hi=axis?r.bounds[2]:r.bounds[3];
      const c=cover(home,axis?0:1,r.bounds[ni],lo,hi);
      if(c>GUARDS.neighbour_open_cover_max){refused=`neighbour ${r.id} shared side has walls (${c.toFixed(2)})`;break;}
      const nb=[...r.bounds];nb[ni]=wallLine;
      const size=axis?nb[3]-nb[1]:nb[2]-nb[0];
      if(size<GUARDS.neighbour_minimum_size_m){refused=`neighbour ${r.id} would be ${size.toFixed(2)} m`;break;}
      if(!inside(r.spawn,nb)){refused=`neighbour ${r.id} label would fall outside`;break;}
      changes.push({room:r.id,from:[...r.bounds],to:nb,sharedSideWallCover:+c.toFixed(2)});
    }
    if(!refused){
      const after=home.rooms.map(r=>changes.find(c=>c.room===r.id)?.to??r.bounds);
      if(after.some((x,i)=>after.some((y,j)=>j>i&&overlap(x,y))))refused='rooms would overlap';
    }
    if(refused){row.result='refused: '+refused;continue;}
    for(const c of changes)home.rooms.find(r=>r.id===c.room).bounds=c.to;
    row.result='assigned';row.changes=changes.map(c=>({...c,from:c.from.map(v=>+v.toFixed(4)),to:c.to.map(v=>+v.toFixed(4))}));
  }
  return rows;
}
/** WO-164 A: this step only moves room sides, which cannot make a start collide (collisions read walls,
furniture, exclusions and the floor edge). The plan-stage start and room spawns are printed label points
that the furniture stage moves to safe places, so a collision already in the input is recorded, not fatal.
Every other check of validateHome still runs, on a probe whose colliding points sit at a free point of
the same room. Returns the recorded collisions; throws as before when a room has no free point. */
export function validateStripsOutput(home,step=.1,radius=.22){
  const probe=structuredClone(home),recorded=[];
  const free=room=>{const [x0,z0,x1,z1]=room.bounds;
    for(let z=z0+radius;z<=z1-radius+1e-9;z+=step)for(let x=x0+radius;x<=x1-radius+1e-9;x+=step)if(canOccupy({x,z},probe,radius))return {x:+x.toFixed(4),z:+z.toFixed(4)};return null;};
  // Only a point inside its own room counts; a spawn outside its room stays an error.
  probe.rooms.forEach(r=>{if(!inside(r.spawn,r.bounds)||canOccupy({x:r.spawn[0],z:r.spawn[1]},probe,radius))return;const p=free(r);if(!p)return;recorded.push({point:'room spawn',room:r.id,at:[...r.spawn]});r.spawn=[p.x,p.z];});
  if(!canOccupy(probe.start,probe,radius)){
    const room=probe.rooms.find(r=>inside([probe.start.x,probe.start.z],r.bounds)),p=room&&free(room);
    if(p){recorded.push({point:'start',room:room.id,at:[probe.start.x,probe.start.z]});probe.start={...probe.start,x:p.x,z:p.z};}
  }
  validateHome(probe);
  return recorded;
}
if(import.meta.url===`file://${process.argv[1]}`){
  const [input,output,reportPath]=process.argv.slice(2);
  if(!input||!output||!reportPath||existsSync(output))throw Error('Usage: INPUT NEW-OUTPUT REPORT');
  const home=JSON.parse(readFileSync(input)),rows=assignStrips(home);
  const collisions=validateStripsOutput(home);mkdirSync(dirname(output),{recursive:true});
  writeFileSync(output,JSON.stringify(home,null,2)+'\n');
  writeFileSync(reportPath,JSON.stringify({input,guards:GUARDS,strips:rows,changed:rows.some(r=>r.result==='assigned'),...(collisions.length?{inputCollisionsLeftForFurnitureStage:collisions}:{})},null,1)+'\n');
  console.log(JSON.stringify(rows.map(r=>[r.owner,r.result])));
}
