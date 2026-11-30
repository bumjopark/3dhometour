import test from 'node:test';
import assert from 'node:assert/strict';
import {facadeGeometry,facadeTextureRepeat} from '../src/exterior-context.js';
import {exteriorWindows} from '../src/exterior-photos.js';
import {wallCells} from '../src/outside-geometry.js';

test('facade edges and roof project back to the annotated photograph at any window orientation',()=>{
  const home={floor:{y:0},eyeHeight:1.6},p={tanHorizontal:.7,tanVertical:1,horizonUV:.6,anchor:[4,8]},b={left:.2,right:.7,top:.9,distance:48,depth:8};
  for(const a of [0,Math.PI/2,Math.PI,-Math.PI/2]) {
    const win={position:[7,1.4,8],rotationY:a},g=facadeGeometry(home,win,p,b,30),t=[Math.cos(a),-Math.sin(a)],n=[Math.sin(a),Math.cos(a)];
    const offset=(g.position[0]-p.anchor[0])*t[0]+(g.position[2]-p.anchor[1])*t[1];
    const forward=-((g.position[0]-p.anchor[0])*n[0]+(g.position[2]-p.anchor[1])*n[1])-g.size[2]/2;
    assert.ok(Math.abs(.5+(offset-g.size[0]/2)/(2*p.tanHorizontal*forward)-b.left)<1e-10);
    assert.ok(Math.abs(.5+(offset+g.size[0]/2)/(2*p.tanHorizontal*forward)-b.right)<1e-10);
    assert.ok(Math.abs(p.horizonUV+(g.top-home.eyeHeight)/(2*p.tanVertical*forward)-b.top)<1e-10);
    assert.equal(g.bottom,-30);
  }
});
test('invalid or unbounded facade guides cannot create giant scene geometry',()=>{
  const home={floor:{y:0},eyeHeight:1.6},w={position:[0,1,0]},p={tanHorizontal:.7,tanVertical:1};
  for(const b of [{left:.8,right:.2,top:1},{left:-99,right:99,top:1},{left:0,right:1,top:-9}])assert.throws(()=>facadeGeometry(home,w,p,b,30),/Invalid/);
});

test('a separate balcony exterior aperture does not relocate the interior glazed door',()=>{
  const inside={id:'inside',type:'window',position:[2,1.2,8],size:[2,2,.08],rotationY:Math.PI};
  const outer={id:'outside',type:'window',position:[2,1.2,10],size:[3,2,.08],rotationY:Math.PI};
  const home={meshInterior:{fixtures:[inside]}},before=structuredClone(home);
  const windows=exteriorWindows(home,{interiorWindowIds:['inside'],additionalWindows:[outer]});
  assert.deepEqual(windows,[outer]);assert.deepEqual(home,before);
  assert.equal(wallCells({from:[0,8],to:[4,8],height:2.4,thickness:.2},windows),null);
  assert.ok(wallCells({from:[0,10],to:[4,10],height:2.4,thickness:.2},windows).cuts.length===1);
});

test('transferred facade patterns retain window and floor pitch when facade size changes',()=>{
  const spec={physicalPitch:[3,3.2],patternCells:[2,4]};
  assert.deepEqual(facadeTextureRepeat({size:[12,32,8]},spec),[2,2.5]);
  assert.deepEqual(facadeTextureRepeat({size:[120,32,8]},spec),[20,2.5]);
  assert.deepEqual(facadeTextureRepeat({size:[12,64,8]},spec),[2,5]);
  assert.throws(()=>facadeTextureRepeat({size:[12,32,8]},{...spec,physicalPitch:[0,3]}),/Invalid/);
});
