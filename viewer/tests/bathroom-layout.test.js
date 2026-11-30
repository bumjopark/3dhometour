import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {arrangeBathroom,doorClearance,trimBathroomCorridors,fitBathroomWallBounds,fixtureCompartment} from '../src/bathroom-layout.js';
import {reachableRooms,wallGaps,arrangeCardBathroom} from '../src/automatic-fixtures.js';
import {furnishingBounds,rectanglesOverlap} from '../src/furnishing-catalog.js';
import {validateHome} from '../src/validate-home.js';
import {fixtureInsideRoomFloor} from '../src/room-footprint.js';
const settings=JSON.parse(readFileSync(new URL('../../configs/automation/required-fixtures.json',import.meta.url)));
// These tests isolate the existing wall/polygon/rollback mechanisms. The enabled
// front-space policy and its retained-layout behavior have separate regression cases.
settings.bath.front_clearance={...settings.bath.front_clearance,enabled:false};
const wall=(id,from,to)=>({id,from,to,thickness:.16,height:2.4});
const fixture=(id,kind,room,x,z)=>({id,kind,room,x,z,rotation:0,source:'typical',evidence:{note:'Test example'}});
function home(){
 const h=JSON.parse(readFileSync(new URL('../public/homes/demo.json',import.meta.url)));
 Object.assign(h,{floor:{minX:0,minZ:0,maxX:5,maxZ:6,y:0},start:{x:3,z:4.5,yaw:0},exclusions:[],
 rooms:[{id:'bath',autoKind:'bath',name:'욕실',bounds:[.12,.12,1.88,2.94],spawn:[1.4,2.3],color:'#eeeeee',evidence:'test'},
 {id:'living',autoKind:'living',name:'거실',bounds:[2.2,.2,4.8,5.8],spawn:[3,4.5],color:'#eeeeee',evidence:'test'}],
 walls:[wall('n',[0,0],[5,0]),wall('s',[0,6],[5,6]),wall('w',[0,0],[0,6]),wall('e',[5,0],[5,6]),wall('bath-side',[2,0],[2,3]),wall('bath-front',[0,3],[1.1,3])],
 furnishings:[fixture('old-toilet','toilet','bath',.5,.7),fixture('old-basin','basin','bath',1.4,.6),fixture('outside','desk','living',4,1.5)]});return h;
}
test('joint bathroom layout moves sanitary fixtures together and preserves door frontage, spawn and outside furniture',()=>{
 const h=home();validateHome(h);const outside=structuredClone(h.furnishings.at(-1));
 const result=arrangeBathroom(h,h.rooms[0],wallGaps(h,settings.door),settings.bath,()=>reachableRooms(h,.22).length===2);
 assert.equal(result.status,'placed');assert.equal(result.placements.length,3);validateHome(h);
 assert.deepEqual(h.furnishings.find(f=>f.id==='outside'),outside);
 for(const f of result.placements)for(const b of result.doorClearance)assert.ok(!rectanglesOverlap(furnishingBounds(f),b));
 assert.deepEqual(h.rooms[0].spawn,[1.4,2.3]);
});
test('failed navigation restores all original bathroom fixtures instead of publishing a blocked route',()=>{
 const h=home(),before=structuredClone(h.furnishings);
 const result=arrangeBathroom(h,h.rooms[0],wallGaps(h,settings.door),{...settings.bath,maximum_navigation_attempts:1},()=>false);
 assert.equal(result.status,'omitted');assert.deepEqual(h.furnishings,before);
});
test('a real cross-section gap trims a corridor tail only when fixtures and spawn agree',()=>{
 const h=home();h.rooms[0].bounds[3]=4.8;
 const result=trimBathroomCorridors(h,wallGaps(h,settings.door),settings.bath.boundary);
 assert.equal(result.changes.length,1);assert.equal(h.rooms[0].bounds[3],3);
 const ambiguous=home();ambiguous.rooms[0].bounds[3]=4.8;ambiguous.rooms[0].spawn=[1.4,4];
 assert.equal(trimBathroomCorridors(ambiguous,wallGaps(ambiguous,settings.door),settings.bath.boundary).changes.length,0);
});
test('door frontage is sixty centimetres on both sides of the observed gap',()=>{
 assert.deepEqual(doorClearance({from:[1,2],to:[1.9,2],axis:0},.6),[1,1.4,1.9,2.6]);
});
test('inset bathroom bounds reach a supported nearby wall without moving non-bathroom geometry',()=>{
 const h=home(),living=structuredClone(h.rooms[1]),walls=structuredClone(h.walls);
 h.rooms[0].bounds=[.3,.3,1.7,2.94];
 const result=fitBathroomWallBounds(h,{wall_boundary_snap:.35});
 assert.equal(result.length,1);assert.deepEqual(h.rooms[0].bounds,[.08,.08,1.92,2.94]);
 assert.deepEqual(h.rooms[1],living);assert.deepEqual(h.walls,walls);
 const unsupported=home();unsupported.walls=[wall('short',[0,0],[0,.3])];const before=structuredClone(unsupported.rooms);
 assert.deepEqual(fitBathroomWallBounds(unsupported,{wall_boundary_snap:.35}),[]);assert.deepEqual(unsupported.rooms,before);
});
test('a shared room rectangle cannot distribute sanitary fixtures across an internal doorway',()=>{
 const partition=[{axis:0,cut:2,coverage:1}],bounds=[0,0,4.5,1.5];
 const wet=fixture('s','shower','bath',3,.75),toilet=fixture('t','toilet','bath',1,.75),basin=fixture('b','basin','bath',4,.75);
 assert.equal(fixtureCompartment(bounds,[wet,toilet,basin],partition,1.2),null);
 toilet.x=2.3;const result=fixtureCompartment(bounds,[wet,toilet,basin],partition,1.2);
 assert.deepEqual(result.bounds,[2,0,4.5,1.5]);
});
test('explicit room floor is respected without relaxing the five centimetre back gap',()=>{
 const h=home(),room=h.rooms[0];room.polygon=[[.13,.13],[1.87,.13],[1.87,2.94],[.13,2.94]];
 const result=arrangeBathroom(h,room,wallGaps(h,settings.door),settings.bath,()=>reachableRooms(h,.22).length===2);
 assert.equal(result.status,'placed');
 assert.ok(result.placements.every(f=>fixtureInsideRoomFloor(h,room,f)));
 assert.ok(result.anchors.every(a=>a.backGap<=.050000001));
 assert.ok(result.placements.some(f=>f.kind==='toilet')&&result.placements.some(f=>f.kind==='basin'));
});
test('failed constrained layout never restores an original toilet outside the L polygon',()=>{
 const h=home(),room=h.rooms[0];room.polygon=[[.12,.12],[1.88,.12],[1.88,1.2],[1,1.2],[1,2.94],[.12,2.94]];
 h.furnishings[0].x=1.4;h.furnishings[0].z=2;
 const result=arrangeBathroom(h,room,wallGaps(h,settings.door),{...settings.bath,maximum_navigation_attempts:1},()=>false);
 assert.equal(result.status,'omitted');assert.equal(result.invalidOriginalsOmitted.length,1);
 assert.ok(!h.furnishings.some(f=>f.id==='old-toilet'));
 assert.ok(h.furnishings.some(f=>f.id==='outside'));
});

test('constrained floor-mounted shower keeps sanitary wall gaps and the complete polygon footprint',()=>{
 const h=JSON.parse(readFileSync(new URL('../../data/reports/work-orders/WO-123/replay-final-01/icheonriche84b/home.json',import.meta.url))),r=h.rooms.find(r=>r.id==='bath1');
 const result=arrangeBathroom(h,r,wallGaps(h,settings.door),settings.bath,()=>true);
 assert.equal(result.status,'placed');assert.equal(result.template,'polygon-floor-shower');
 assert.ok(result.placements.some(f=>['shower','shower-compact','bathtub'].includes(f.kind)));
 assert.ok(result.placements.every(f=>fixtureInsideRoomFloor(h,r,f)));
 assert.ok(result.anchors.filter(a=>a.wall).every(a=>a.backGap<=settings.bath.maximum_back_gap+1e-8));
 assert.ok(result.enumeratedCombinations>0);validateHome(h);
});

import {unblockedDoorGaps} from '../src/bathroom-layout.js';
test('a jamb gap covered by another complete wall cannot reserve a fictitious doorway',()=>{
 const h={walls:[wall('solid',[0,0],[4,0])]},covered={from:[1,0],to:[2,0],axis:0,position:{x:1.5,z:0}},open={from:[4.1,0],to:[5.1,0],axis:0,position:{x:4.6,z:0}};
 assert.deepEqual(unblockedDoorGaps(h,[covered,open]),[open]);
});

test('a requested shower overrides the size-based tub and never changes outside furniture',()=>{
 const h=home(),outside=structuredClone(h.furnishings.at(-1));
 const r=arrangeBathroom(h,h.rooms[0],wallGaps(h,settings.door),{...settings.bath,requested_water_kind:'shower'},()=>true);
 assert.equal(r.status,'placed');assert.ok(r.placements.some(f=>['shower','shower-compact'].includes(f.kind)));assert.ok(!r.placements.some(f=>f.kind==='bathtub'));assert.deepEqual(h.furnishings.find(f=>f.id==='outside'),outside);
});
test('a printed-name kind that cannot fit falls back to the size rule only when allowed',()=>{
 const noShower=h=>()=>!h.furnishings.some(f=>f.room==='bath'&&f.kind.startsWith('shower'));
 const a=home(),before=JSON.stringify(a);
 const held=arrangeCardBathroom(a,a.rooms[0],wallGaps(a,settings.door),settings.bath,noShower(a),{water_kind:'shower'},false);
 assert.equal(held.status,'held-card-layout');assert.equal(JSON.stringify(a),before);
 const b=home();
 const r=arrangeCardBathroom(b,b.rooms[0],wallGaps(b,settings.door),settings.bath,noShower(b),{water_kind:'shower'},true);
 assert.equal(r.status,'placed');assert.equal(r.nameRuleHeld.requestedWaterKind,'shower');
 assert.ok(r.placements.some(f=>f.kind==='bathtub'));assert.ok(!b.furnishings.some(f=>f.room==='bath'&&f.kind.startsWith('shower')));
});
test('an impossible requested kind transaction restores every original fixture and room field',()=>{
 const h=home(),before=JSON.stringify(h);
 const r=arrangeBathroom(h,h.rooms[0],wallGaps(h,settings.door),{...settings.bath,requested_water_kind:'bathtub',maximum_navigation_attempts:1},()=>false);
 assert.equal(r.status,'held-card-layout');assert.equal(JSON.stringify(h),before);
});
