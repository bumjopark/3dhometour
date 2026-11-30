import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {applyDoorwayStarts} from '../src/doorway-start.js';
import {applyWindowStarts} from '../src/window-start.js';
import {canOccupy,pointInFootprint} from '../src/navigation.js';
import {inspectRoomBoundaries} from '../src/room-boundaries.js';
const read=id=>JSON.parse(fs.readFileSync(new URL('../public/homes/'+id+'.json',import.meta.url)));
const rules=JSON.parse(fs.readFileSync(new URL('../../configs/automation/draft-screening.json',import.meta.url)));
test('explicit additional-room comparison uses the same doorway rule without changing bedroom results',()=>{
  const a=read('cheongjugreenity84a-full-auto-v4');applyWindowStarts(a);const b=structuredClone(a);
  const bedrooms=applyDoorwayStarts(a,{start:'doorway'});
  const extended=applyDoorwayStarts(b,{start:'doorway',additionalRoom:'alpha1'});
  assert.deepEqual(extended.filter(r=>r.room!=='alpha1'),bedrooms);
  assert.ok(extended.some(r=>r.room==='alpha1'));
  for(const room of a.rooms.filter(r=>r.id!=='alpha1'))assert.deepEqual(b.rooms.find(r=>r.id===room.id),room);
});
test('doorway query preserves defaults, manual houses and living start; only observed doors qualify',()=>{
  for(const id of ['ujeonghanyang84-auto-v1','cheongjugreenity84a-full-auto-v4','foreon84a-auto-v1','iksanjeil84a-auto-v1','cheongjugreenity84a-auto-v1','onebailey84a-mesh-v1']){
    const h=read(id),untouched=structuredClone(h);assert.deepEqual(applyDoorwayStarts(h),[]);assert.deepEqual(h,untouched);
    applyWindowStarts(h);const before=structuredClone(h),gaps=inspectRoomBoundaries(h,rules).door_gaps,rows=applyDoorwayStarts(h,{start:'doorway'});
    for(const key of ['start','walls','furnishings','meshInterior','floor'])assert.deepEqual(h[key],before[key]);
    for(const r of h.rooms){const row=rows.find(x=>x.room===r.id);if(row?.status==='applied'){
      assert.equal(r.autoKind,'bedroom');assert.ok(canOccupy({x:r.spawn[0],z:r.spawn[1]},h,.22));
      assert.ok(gaps.some(g=>g.rooms.includes(r.id)&&JSON.stringify(g.from)===JSON.stringify(row.selected.door.from)&&JSON.stringify(g.to)===JSON.stringify(row.selected.door.to)));
      assert.ok(row.selected.clearance.centre.distance>=.5);
    }else assert.deepEqual(r,before.rooms.find(x=>x.id===r.id));}
    // A real bedroom without a safe connected observed door is held (Foreon bedroom2, no entrance strip).
    // Cheongju's master bedroom was held until WO-153 gave it its entrance strip; its corridor door now qualifies.
    if(id.startsWith('foreon'))assert.equal(rows.find(r=>r.room==='bedroom2').status,'held');
    if(id.startsWith('cheongju'))assert.equal(rows.find(r=>r.room==='bedroom1').status,'applied');
    if(!h.automation)assert.deepEqual(h,before);
  }
});
