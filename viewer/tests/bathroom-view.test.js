import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {applyBathroomViews,fixtureVisible} from '../src/bathroom-view.js';
import {wallGaps} from '../src/automatic-fixtures.js';
import {canOccupy} from '../src/navigation.js';
const settings=JSON.parse(readFileSync(new URL('../../configs/automation/required-fixtures.json',import.meta.url)));
test('bathroom first view changes only bath cameras and sees fixtures across no intervening wall',()=>{
  const home=JSON.parse(readFileSync(new URL('../public/homes/iksanjeil84a-auto-v1.json',import.meta.url)));
  const before=structuredClone(home),rows=applyBathroomViews(home,wallGaps(home,settings.door),settings.bath.view);
  assert.equal(rows.length,2);assert.ok(rows.every(r=>r.status==='changed'));
  for(const row of rows){const r=home.rooms.find(r=>r.id===row.room),t=home.furnishings.find(f=>f.id===row.target),p={x:r.spawn[0],z:r.spawn[1]};
    assert.ok(canOccupy(p,home,.22));assert.ok(fixtureVisible(home,p,t,.55));
    const angle=Math.atan2(p.x-t.x,p.z-t.z);assert.ok(Math.abs(angle-r.yaw)<1e-8);
  }
  const nonbath=h=>({...h,rooms:h.rooms.filter(r=>r.autoKind!=='bath')});
  assert.deepEqual(nonbath(home),nonbath(before));
});
test('line of sight rejects a sanitary fixture behind a wall',()=>{
  const h={eyeHeight:1.6,walls:[{from:[1,-2],to:[1,2],thickness:.15,height:2.4}],furnishings:[]};
  assert.equal(fixtureVisible(h,{x:0,z:0},{id:'t',x:2,z:0},.55),false);
  assert.equal(fixtureVisible(h,{x:1.3,z:0},{id:'t',x:2,z:0},.55),true);
});

test('bath camera proposals preserve the caller routes and restore a held view',()=>{
  const home=JSON.parse(readFileSync(new URL('../public/homes/iksanjeil84a-auto-v1.json',import.meta.url)));
  const before=structuredClone(home);let attempts=0;
  const rows=applyBathroomViews(home,wallGaps(home,settings.door),settings.bath.view,()=>{attempts++;return false;});
  assert.ok(attempts>0);assert.ok(rows.every(r=>r.status==='held'));assert.deepEqual(home,before);
});
test('bath camera search tries the next safe view after the best view is vetoed',()=>{
  const home=JSON.parse(readFileSync(new URL('../public/homes/iksanjeil84a-auto-v1.json',import.meta.url)));
  let attempts=0;
  const rows=applyBathroomViews(home,wallGaps(home,settings.door),settings.bath.view,()=>++attempts>1);
  assert.ok(rows.some(r=>r.status==='changed'&&r.rejectedByRouteGuard===1));
});
