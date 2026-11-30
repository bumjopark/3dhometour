import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
import {applyWindowStarts} from '../src/window-start.js';import {canOccupy} from '../src/navigation.js';
const read=id=>JSON.parse(fs.readFileSync(new URL('../public/homes/'+id+'.json',import.meta.url)));
// The published Ujeong photo was removed on 2026-11-08 (a drone shot, WO-163); its former spec keeps the photo-window mechanism under test.
const photos=JSON.parse(fs.readFileSync(new URL('./fixtures/ujeong-photo-window-spec.json',import.meta.url)));
const withPhotos=o=>({...o,photos});
test('window starts preserve clearance, unapproved rooms and manual houses',()=>{
 const h=read('ujeonghanyang84-auto-v1'),before=structuredClone(h),rows=applyWindowStarts(h,withPhotos({}));
 assert.equal(rows.length,3);
 for(const row of rows){const r=h.rooms.find(r=>r.id===row.room);if(row.status==='applied'){const minimum=row.scope==='approved-photo-room'?Math.min(3,row.maximumPossibleClearance-.3):3;assert.ok(row.selected.sector.distance>=minimum);if(row.scope==='approved-photo-room')assert.ok(['bedroom2','bedroom3'].includes(row.room));assert.equal(row.parameters.centre_weight,.65);assert.ok(canOccupy({x:r.spawn[0],z:r.spawn[1]},h,.34));}else assert.deepEqual(r,before.rooms.find(r=>r.id===row.room));}
 for(const r of h.rooms.filter(r=>!rows.some(x=>x.room===r.id)))assert.deepEqual(r,before.rooms.find(x=>x.id===r.id));
 const manual=read('onebailey84a-mesh-v1'),copy=structuredClone(manual);assert.deepEqual(applyWindowStarts(manual,{viewpoint:'window'}),[]);assert.deepEqual(manual,copy);
});
test('window-start comparison uses same 3m gate and original option is exact',()=>{
 for(const id of ['cheongjugreenity84a-full-auto-v4','iksanjeil84a-auto-v1']){const h=read(id),b=structuredClone(h);assert.deepEqual(applyWindowStarts(h,{viewpoint:'original'}),[]);assert.deepEqual(h,b);const rows=applyWindowStarts(h,{viewpoint:'window'});assert.equal(rows.length,1);assert.equal(rows[0].status,'applied');assert.ok(rows[0].selected.sector.distance>=3);}
});

test('named one-metre comparison pose respects furniture and leaves manual/default starts alone',async()=>{
 const {applyNearWindowPose}=await import('../src/window-start.js');
 const h=read('bongdamcentral84a-auto-v1'),before=structuredClone(h),row=applyNearWindowPose(h,{roomId:'bedroom3'});
 assert.equal(row.status,'applied');assert.equal(row.distance,1);assert.ok(canOccupy(row.position,h));assert.deepEqual(h.start,before.start);
 assert.deepEqual(h.furnishings,before.furnishings);assert.deepEqual(h.walls,before.walls);
 assert.ok(Math.abs(row.position.z-h.meshInterior.fixtures.find(w=>w.id===row.window).position[2])===1);
 assert.deepEqual(h.rooms.filter(r=>r.id!=='bedroom3'),before.rooms.filter(r=>r.id!=='bedroom3'));
 const blocked=read('bongdamcentral84a-auto-v1'),copy=structuredClone(blocked);assert.equal(applyNearWindowPose(blocked,{roomId:'bedroom2'}).status,'held');assert.deepEqual(blocked,copy);
 const manual=read('onebailey84a-mesh-v1'),manualCopy=structuredClone(manual);assert.equal(applyNearWindowPose(manual,{roomId:'living'}),null);assert.deepEqual(manual,manualCopy);
});

test('photo-room comparison relaxes only approved bedrooms and stays connected and safe',()=>{
 const baseline=read('ujeonghanyang84-auto-v1');applyWindowStarts(baseline,withPhotos({}));
 const study=read('ujeonghanyang84-auto-v1'),rows=applyWindowStarts(study,withPhotos({viewpoint:'photo-room-study'}));
 const bedrooms=rows.filter(x=>study.rooms.find(r=>r.id===x.room).autoKind==='bedroom');assert.equal(bedrooms.length,2);
 for(const row of bedrooms){assert.equal(row.status,'applied');assert.ok(canOccupy(row.selected,study,.34));assert.ok(row.reachableCandidates>0);assert.ok(Math.abs(row.parameters.minimum_distance-Math.min(3,row.maximumPossibleClearance-.3))<1e-9);assert.ok(row.selected.sector.distance>=row.parameters.minimum_distance);assert.equal(row.parameters.centre_weight,.65);}
 assert.deepEqual(study.rooms.filter(r=>!bedrooms.some(x=>x.room===r.id)),baseline.rooms.filter(r=>!bedrooms.some(x=>x.room===r.id)));assert.deepEqual(study.start,baseline.start);
 for(const id of ['cheongjugreenity84a-full-auto-v4','onebailey84a-mesh-v1']){const a=read(id),b=read(id);applyWindowStarts(a);applyWindowStarts(b,{viewpoint:'photo-room-study'});assert.deepEqual(a,b);}
});

test('WO90 and WO118 approvals select bedroom2 and bedroom3, including already saved poses',()=>{
 const baseline=read('ujeonghanyang84-auto-v1'),promoted=structuredClone(baseline),study=structuredClone(baseline);
 applyWindowStarts(baseline,withPhotos({viewpoint:'photo-room-original'}));
 const reports=applyWindowStarts(promoted,withPhotos({}));applyWindowStarts(study,withPhotos({viewpoint:'photo-room-study'}));
 for(const id of ['bedroom2','bedroom3']){
  const row=reports.find(r=>r.room===id);assert.equal(row.status,'applied');assert.equal(row.scope,'approved-photo-room');
  const room=promoted.rooms.find(r=>r.id===id);
  assert.deepEqual({x:room.spawn[0],z:room.spawn[1],yaw:room.yaw,pitch:room.pitch},{x:row.selected.x,z:row.selected.z,yaw:row.selected.yaw,pitch:row.selected.pitch});
  assert.deepEqual(promoted.rooms.find(r=>r.id===id),study.rooms.find(r=>r.id===id));
 }
 // A published home can already contain the selected pose. Applying approval
 // again must remain exact; a changed value is not a condition of approval.
 const saved=structuredClone(promoted);applyWindowStarts(saved,withPhotos({}));assert.deepEqual(saved,promoted);
 assert.deepEqual(promoted.rooms.filter(r=>!['bedroom2','bedroom3'].includes(r.id)),baseline.rooms.filter(r=>!['bedroom2','bedroom3'].includes(r.id)));
 assert.deepEqual(promoted.start,baseline.start);
 for(const key of ['furnishings','walls','meshInterior'])assert.deepEqual(promoted[key],baseline[key]);
});
