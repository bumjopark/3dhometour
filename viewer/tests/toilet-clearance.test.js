import test from 'node:test';import assert from 'node:assert/strict';
import {toiletFrontSpace} from '../src/bathroom-recovery.js';
const toilet={id:'t',kind:'toilet',x:0,z:0,rotation:0};
const home={walls:[],furnishings:[toilet]};
test('front rectangle detects off-centre obstruction missed by the centre ray',()=>{
 const h=structuredClone(home);h.furnishings.push({id:'basin',kind:'basin',x:.45,z:.8,rotation:0});
 const r=toiletFrontSpace(h,toilet);assert.equal(r.ray.distance,null);assert.equal(r.passed,false);assert.equal(r.blockers[0].id,'basin');assert.ok(Math.abs(r.availableDepth-.2025)<1e-9);
});
test('front rectangle allows boundary contact but rejects positive overlap for all quarter turns',()=>{
 for(const rotation of [0,Math.PI/2,Math.PI,3*Math.PI/2]){
  const t={...toilet,rotation},n=[Math.sin(rotation),Math.cos(rotation)],side=[n[1],-n[0]];
  const wall=d=>{const p=n.map(x=>x*(.3575+d+.05));return {id:'wall',from:[p[0]-side[0],p[1]-side[1]],to:[p[0]+side[0],p[1]+side[1]],thickness:.1};};
  assert.equal(toiletFrontSpace({walls:[wall(.45)],furnishings:[t]},t).passed,true);
  assert.equal(toiletFrontSpace({walls:[wall(.44)],furnishings:[t]},t).passed,false);
 }
});

import fs from 'node:fs';
import {arrangeBathroom} from '../src/bathroom-layout.js';
import {wallGaps} from '../src/automatic-fixtures.js';
import {fixtureInsideRoomFloor} from '../src/room-footprint.js';
const read=p=>JSON.parse(fs.readFileSync(new URL(p,import.meta.url)));
const settings=read('../../configs/automation/required-fixtures.json');
const retained=id=>read('../../data/reports/work-orders/WO-125/replay-final-02/'+id+'/home.json');
test('passing bathroom fixtures and all room state are retained exactly',()=>{
 const h=retained('onebailey84a-auto-v1'),before=structuredClone(h);
 for(const room of h.rooms.filter(r=>r.autoKind==='bath')){const result=arrangeBathroom(h,room,wallGaps(h,settings.door),settings.bath,()=>true);assert.equal(result.unchanged,true);assert.equal(result.after.passed,true);}
 assert.deepEqual(h,before);
});
test('enabled generator policy jointly recovers a blocked toilet without shrinking or omitting fixtures',()=>{
 const h=read('../../data/reports/work-orders/WO-125/replay-final-02/woomioryong84a-auto-v1/home.json'),before=structuredClone(h),room=h.rooms.find(r=>r.id==='bath1');
 const result=arrangeBathroom(h,room,wallGaps(h,settings.door),settings.bath,()=>true);
 assert.equal(result.status,'placed');assert.equal(result.stage,2);assert.ok(result.after.passed);
 assert.deepEqual(result.placements.map(f=>f.kind).sort(),before.furnishings.filter(f=>f.room===room.id).map(f=>f.kind).sort());
 assert.ok(result.placements.every(f=>fixtureInsideRoomFloor(h,room,f)));
 assert.deepEqual(h.furnishings.filter(f=>f.room!==room.id),before.furnishings.filter(f=>f.room!==room.id));
});
test('an exhausted already-compact polygon keeps all fixtures and never lowers the required depth',()=>{
 const h=retained('icheonriche84b'),room=h.rooms.find(r=>r.id==='bath1'),before=structuredClone(h);
 const result=arrangeBathroom(h,room,wallGaps(h,settings.door),settings.bath,()=>true);
 assert.equal(result.status,'best-effort');assert.equal(result.after.requiredDepth,.45);
 assert.ok(result.after.availableDepth>=result.before.availableDepth);
 assert.ok(result.stages.every(s=>s.complete));assert.ok(result.exhaustedCandidates);
 assert.deepEqual(h,before);
});
