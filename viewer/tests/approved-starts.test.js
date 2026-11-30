import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {applyApprovedDoorwayStarts} from '../src/approved-starts.js';import {applyDoorwayStarts} from '../src/doorway-start.js';import {applyWindowStarts} from '../src/window-start.js';import {selectedPhotoRepair} from '../src/photo-mask.js';
test('default starts apply exactly the approved room poses and preserve unrelated rooms',()=>{
 const h=JSON.parse(readFileSync(new URL('../public/homes/ujeonghanyang84-auto-v1.json',import.meta.url)));
 applyWindowStarts(h);
 const expected=structuredClone(h), approvals=fixed.poses.filter(p=>p.home===h.id);
 assert.deepEqual(approvals.map(a=>a.room).sort(),['bedroom2','bedroom3']);
 for(const a of approvals){
  const p=a.required_pose, room=expected.rooms.find(r=>r.id===a.room);
  Object.assign(room,{spawn:[p.position.x,p.position.z],yaw:p.yaw,pitch:p.pitch});
 }
 assert.deepEqual(applyApprovedDoorwayStarts(h).map(r=>r.room).sort(),['bedroom2','bedroom3']);
 assert.deepEqual(h,expected);
 const unrelated={...structuredClone(h),id:'not-approved'},before=structuredClone(unrelated);
 assert.deepEqual(applyApprovedDoorwayStarts(unrelated),[]);assert.deepEqual(unrelated,before);
});
test('observed mask default is restricted to approved home and window',()=>{
 const h={id:'ujeonghanyang84-auto-v1',automation:{}},s='/visual/outside/ujeonghanyang84-auto-v1-face-2-f354d8b3ebd0.webp';
 assert.equal(selectedPhotoRepair(h,'auto-window-40-5',s).url,'/assets/observed-mask-study-65f4d42310b5.png');
 for(const w of ['auto-window-36-5','auto-window-44-5'])assert.equal(selectedPhotoRepair(h,w,s),null);
 assert.equal(selectedPhotoRepair({...h,id:'other'},'auto-window-40-5',s),null);assert.equal(selectedPhotoRepair(h,'auto-window-40-5','other'),null);
});

import {applyFixedApprovedStarts} from '../src/approved-starts.js';
const fixed=JSON.parse(readFileSync(new URL('../../configs/visual/approved-start-poses.json',import.meta.url)));
test('saved approvals remain exact after furniture changes and reject blocked poses',()=>{
 for(const a of fixed.poses){const h=JSON.parse(readFileSync(new URL('../public/homes/'+a.home+'.json',import.meta.url)));h.furnishings=h.furnishings.filter(f=>f.room!==a.room);applyWindowStarts(h);applyApprovedDoorwayStarts(h);
  const r=h.rooms.find(r=>r.id===a.room),p=a.required_pose;assert.deepEqual({position:{x:r.spawn[0],z:r.spawn[1]},yaw:r.yaw,pitch:r.pitch},{position:p.position,yaw:p.yaw,pitch:p.pitch});
  const blocked=structuredClone(h);blocked.furnishings.push({id:'blocked-test',room:r.id,kind:'desk',x:p.position.x,z:p.position.z,rotation:0});assert.throws(()=>applyFixedApprovedStarts(blocked),/Approved start blocked/);
  const wall=structuredClone(h);wall.walls.push({id:'blocked-wall',from:[p.position.x-1,p.position.z],to:[p.position.x+1,p.position.z],thickness:.16,height:2.4});assert.throws(()=>applyFixedApprovedStarts(wall),/Approved start blocked/);
 }
});
test('explicit doorway comparison keeps the dynamic algorithm',()=>{
 const h=JSON.parse(readFileSync(new URL('../public/homes/ujeonghanyang84-auto-v1.json',import.meta.url)));applyWindowStarts(h);const other=structuredClone(h);applyApprovedDoorwayStarts(h,{start:'doorway'});applyDoorwayStarts(other,{start:'doorway'});assert.deepEqual(h,other);
});
