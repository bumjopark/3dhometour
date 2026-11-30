import { FURNISHING_CATALOG, furnishingBounds, rectanglesOverlap } from './furnishing-catalog.js';
import { fixtureGroundBounds } from './mesh-interior-spec.js';
import {STORAGE_KINDS,storageRoomFit} from './wall-storage.js';

export function validateFurnishings(home, {fail,record,list,id,number,text,bounds,seenIds}) {
  if(home.furnishings===undefined)return;
  list(home.furnishings,'furnishings',0,200);
  const placed=[];
  home.furnishings.forEach((f,i)=>{
    const p=`furnishings[${i}]`;record(f,p);id(f.id,p+'.id',seenIds);
    if(!Object.hasOwn(FURNISHING_CATALOG,f.kind))fail(p+'.kind','is unknown.');
    const model=FURNISHING_CATALOG[f.kind],room=home.rooms.find(r=>r.id===f.room);
    if(!room)fail(p+'.room','must name a room.');
    for(const k of ['x','z','rotation'])number(f[k],p+'.'+k,-1000,1000);
    if(Math.abs(f.rotation/(Math.PI/2)-Math.round(f.rotation/(Math.PI/2)))>1e-6)fail(p+'.rotation','must be a quarter-turn in radians.');
    if(!['plan','video','typical'].includes(f.source))fail(p+'.source','must be plan, video or typical.');
    record(f.evidence,p+'.evidence');text(f.evidence.note,p+'.evidence.note',1500);
    if(f.source==='video') {
      if(!home.videos?.some(v=>v.id===f.evidence.video))fail(p+'.evidence.video','must identify a source video.');
      number(f.evidence.seconds,p+'.evidence.seconds',0,86400);
    }
    if(f.source==='plan') {
      list(f.evidence.pixel,p+'.evidence.pixel',2,2);
      f.evidence.pixel.forEach(n=>number(n,p+'.evidence.pixel',0,100000));
    }
    const b=furnishingBounds(f);bounds(b,p,home.floor);
    if(b[0]<room.bounds[0]-1e-7||b[1]<room.bounds[1]-1e-7||b[2]>room.bounds[2]+1e-7||b[3]>room.bounds[3]+1e-7){
      if(!STORAGE_KINDS.has(f.kind)||!storageRoomFit(home,room,f).passed)fail(p,'must fit wholly inside its room or its supporting-wall storage region.');
    }
    const low=model.elevation || 0,high=low+model.size[1];
    for(const w of home.walls) {
      const [x,z]=w.from,[xx,zz]=w.to,t=w.thickness/2;
      const wb=Math.abs(x-xx)<1e-8?[x-t,Math.min(z,zz),x+t,Math.max(z,zz)]:[Math.min(x,xx),z-t,Math.max(x,xx),z+t];
      if(low<w.height && rectanglesOverlap(b,wb))fail(p,'overlaps a wall.');
    }
    for(const e of home.exclusions || [])if(rectanglesOverlap(b,e.bounds))fail(p,'overlaps an excluded area.');
    for(const g of home.meshInterior?.fixtures || []) {
      const photo=g.material?.textureUrl || Object.keys(g.faces || {}).length;
      if((photo || g.collision) && rectanglesOverlap(b,fixtureGroundBounds(g)))fail(p,'overlaps an existing photo or solid fixture.');
    }
    for(const prev of placed)if(low<prev.high-1e-7&&high>prev.low+1e-7&&rectanglesOverlap(b,prev.b))fail(p,`overlaps furnishing ${prev.id}.`);
    placed.push({id:f.id,b,low,high});
  });
}
