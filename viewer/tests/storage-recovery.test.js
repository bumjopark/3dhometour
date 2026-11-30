import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {recoverStorage} from '../src/storage-recovery.js';
import {storageRoomFit} from '../src/wall-storage.js';
const read=p=>JSON.parse(fs.readFileSync(new URL(p,import.meta.url)));
test('a full-width failure falls back to narrow storage while retaining supported furniture and room references',()=>{
  const base='../../data/reports/work-orders/WO-123/replay-final-01/bongdamcentral84a-auto-v1/';
  const home=read(base+'home.json'),report=read(base+'placements/report.json');
  const room=home.rooms.find(r=>r.id==='bedroom1'),rooms=[...home.rooms],before=structuredClone(home.furnishings);
  const item=report.storage.find(r=>r.room===room.id&&r.status==='omitted').before;
  const rules=read('../../configs/automation/default-rules.json'),fixtures=read('../../configs/automation/required-fixtures.json');
  const result=recoverStorage(home,item,rules.furniture,fixtures);
  assert.equal(result.status,'placed');assert.equal(result.stage,2);assert.equal(result.after.kind,'wardrobe-narrow');assert.deepEqual(result.moved,[]);
  assert.ok(storageRoomFit(home,room,result.after,rules.furniture.storage).passed);
  for(const old of before)assert.deepEqual(home.furnishings.find(f=>f.id===old.id),old);
  for(const original of rooms)assert.equal(home.rooms.find(r=>r.id===original.id),original);
});
