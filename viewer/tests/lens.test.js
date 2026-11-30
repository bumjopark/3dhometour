import test from 'node:test';
import assert from 'node:assert/strict';
import { LENSES,parseLens,lensFov,curvedLens,projectRay,unprojectRay,lensCrop,selectLens,lensSourceSize } from '../src/lens.js';
import { horizontalFov } from '../src/viewer-projection.js';
test('auto lens responds to aspect while explicit URLs always win',()=>{
  for(const a of [1,2.1,2.100001,4]) {
    assert.equal(selectLens(null,a),a>2.1?'panini50':'wide70cap110');
    for(const value of LENSES)assert.equal(selectLens(value,a),value);
    assert.equal(selectLens('',a),'default');
  }
});
test('source sizing compensates center zoom and respects memory limits',()=>{
  const a=lensSourceSize('panini50',3,70,1200,400);
  assert.ok(a.width>1200 && a.scale===a.magnification);
  const b=lensSourceSize('panini50',3,70,9000,3000,{maxPixels:6000000,maxDimension:4096});
  assert.ok(b.width*b.height<=6000000 && b.width<=4096 && b.capped);
});
test('opt-in lenses preserve default and obey real horizontal cap at ultrawide ratios',()=>{
  assert.equal(parseLens('bad'),'default');assert.equal(lensFov('default',3,50),50);
  for(const a of [1,1.78,2.8,4]) assert.ok(horizontalFov(lensFov('wide70cap110',a,50),a)<=110+1e-9);
});
test('curved projection round trips, keeps verticals straight, and crops within source',()=>{
  for(const lens of LENSES.filter(curvedLens)) {
    for(const x of [-2,-1,0,1,2])for(const y of [-.7,0,.7]) {
      const q=projectRay(x,y,lens),r=unprojectRay(...q,lens);
      assert.ok(Math.hypot(r[0]-x,r[1]-y)<1e-10);
      assert.equal(q[0],projectRay(x,0,lens)[0]);
    }
    for(const a of [1,1.78,2.8,4]) {
      const s=lensCrop(lens,a),tanV=Math.tan(35*Math.PI/180);
      for(let i=-10;i<=10;i++)for(let j=-10;j<=10;j++) {
        const [x,y]=unprojectRay(i/10*s*a,j/10*s,lens);
        assert.ok(Math.abs(x)<=tanV*a+1e-8 && Math.abs(y)<=tanV+1e-8);
      }
    }
  }
});
