import test from 'node:test';
import assert from 'node:assert/strict';
import { walkStart } from '../src/walk-start.js';
const rooms=[{id:'living',spawn:[4.65,6.9],yaw:-2.37,pitch:-.04}];
test('tour links require explicit walk mode and use a safe room spawn',()=>{
  for(const query of ['', 'room=living','view=bad&room=living'])assert.equal(walkStart(new URLSearchParams(query),rooms),null);
  const s=walkStart(new URLSearchParams('view=walk&room=living&x=-999&z=-999'),rooms);
  assert.equal(s.x,4.65);assert.equal(s.z,6.9);assert.equal(s.yaw,-2.37);assert.equal(s.pitch,-.04);
});
test('room kinds resolve automatic rooms, exact IDs take priority and invalid rooms fall back to living',()=>{
  const automatic=[{id:'bedroom1',autoKind:'bedroom',spawn:[1,2]}, {id:'living1',autoKind:'living',spawn:[4,5]}, {id:'bedroom2',autoKind:'bedroom',spawn:[6,7]}];
  const p=room=>walkStart(new URLSearchParams('view=walk'+(room===null?'':'&room='+room)),automatic);
  for(const room of ['living','living1','missing','',null])assert.equal(p(room).room,'living1');
  assert.equal(p('bedroom').room,'bedroom1');assert.equal(p('bedroom2').room,'bedroom2');
  assert.equal(walkStart(new URLSearchParams('view=walk'),[automatic[0]]).room,'bedroom1');
  assert.equal(walkStart(new URLSearchParams('view=walk'),[]),null);
  assert.equal(walkStart(new URLSearchParams('view=walk&room=living'),[{id:'living2',spawn:[1,2]}]).room,'living2');
});
test('tour orientation handles invalid numbers, equivalent rotations and pitch limits',()=>{
  const p=q=>walkStart(new URLSearchParams('view=walk&room=living&'+q),rooms);
  for(const q of ['heading=&pitch=','heading=NaN&pitch=Infinity']){assert.equal(p(q).yaw,-2.37);assert.equal(p(q).pitch,-.04);}
  assert.ok(Math.abs(p('heading=6.5').yaw-(6.5-2*Math.PI))<1e-12);
  assert.equal(p('pitch=10').pitch,1.35);assert.equal(p('pitch=-10').pitch,-1.35);
  assert.equal(rooms[0].pitch,-.04);
});
