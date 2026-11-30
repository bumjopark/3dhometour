import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {photoEdgeWeight,maskedPhotoWindows,maskPhotoGlazing,addPhotoDome} from '../src/exterior-photos.js';
test('photo borders and unobserved directions blend to independent fallback without a hard card edge',()=>{
  for(const t of [-10,0,.1,.5,.9,1,10])for(const uv of [[0,t],[1,t],[t,0],[t,1]])assert.equal(photoEdgeWeight(...uv),0);
  assert.equal(photoEdgeWeight(.5,.5),1);assert.ok(photoEdgeWeight(.001,.5)<.001);
  let last=0;for(let u=0;u<=.14;u+=.001){const a=photoEdgeWeight(u,.5);assert.ok(a>=last && a<=1);last=a;}
});
test('glazing also opens the opaque backing while preserving its frame',()=>{
  const home={meshInterior:{fixtures:[{id:'backing',size:[4,2,.02]}]}},structure=new THREE.Group();
  const backing=new THREE.Group();backing.name='backing';structure.add(backing);
  backing.add(new THREE.Mesh(new THREE.BoxGeometry(4,2,.02),new THREE.MeshBasicMaterial()));
  const photo=new THREE.Group();photo.name='photo';structure.add(photo);
  const windows=[{id:'opening',photoMask:{fixture:'photo',backing:'backing',texturePixels:[400,200],rectPixels:[100,25,300,175]}}];
  maskPhotoGlazing(structure,windows,home);structure.updateMatrixWorld(true);
  const hit=x=>new THREE.Raycaster(new THREE.Vector3(x,0,1),new THREE.Vector3(0,0,-1)).intersectObject(backing,true);
  assert.equal(hit(0).length,0);assert.ok(hit(1.8).length>0);
});
test('shared background stays at one world anchor but each opening keeps its own portal',()=>{
  const home={floor:{y:0},eyeHeight:1.6},spec={anchor:[5.71,10.329],radius:36,tanHorizontal:.7,tanVertical:1,sharedFrom:'living'},group=new THREE.Group();
  const load=(_loader,_url,apply)=>apply(new THREE.Texture());
  for(const x of [9.33,12.07]) {
    const win={id:'window-'+x,position:[x,1.4,10.329],size:[1,1,.02],rotationY:Math.PI};
    const state=addPhotoDome({group,window:win,home,spec,load});
    assert.deepEqual(state.position,[5.71,1.6,10.329]);assert.equal(state.sharedSourceFixture,'living');
    const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <clipping_planes_fragment>\n#include <map_fragment>'};
    group.children.at(-1).material.onBeforeCompile(shader);
    assert.equal(shader.uniforms.portalCenter.value.x,x);assert.equal(shader.uniforms.photoAnchor.value.x,5.71);
  }
});
test('glazing crop maps texture pixels to the rotated wall without changing source data',()=>{
  const h={meshInterior:{fixtures:[{id:'photo',position:[5,1.2,9],size:[4,2.4,.01],rotationY:Math.PI}]}},before=JSON.stringify(h);
  const w=maskedPhotoWindows(h,[{id:'glass',fixture:'photo',texturePixels:[800,480],rectPixels:[100,40,300,440]}])[0];
  assert.deepEqual(w.size,[1,2,.02]);assert.ok(Math.abs(w.position[0]-6)<1e-9);assert.equal(w.position[1],1.2);assert.equal(JSON.stringify(h),before);
  assert.throws(()=>maskedPhotoWindows(h,[{fixture:'absent'}]),/Missing/);
});
test('window plane stays fixed in world space and does not mutate published shared photos',async()=>{
 const {windowPlaneSpec}=await import('../src/exterior-photos.js');
 const win={id:'bedroom',position:[11,1.4,10],size:[1,1,.02],rotationY:Math.PI},original={anchor:[5,10],radius:36,tanHorizontal:1.1,tanVertical:.6,url:'same.webp'};
 const before=JSON.stringify(original),spec=windowPlaneSpec(win,original),group=new THREE.Group();
 const s=addPhotoDome({group,window:win,home:{floor:{y:0},eyeHeight:1.6},spec,load:(_l,_u,f)=>f(new THREE.Texture())});
 assert.equal(JSON.stringify(original),before);assert.equal(spec.url,original.url);assert.deepEqual(s.position,[11,1.6,10]);assert.equal(s.kind,'fixed-window-plane');
 const shader={uniforms:{},vertexShader:'#include <project_vertex>',fragmentShader:'#include <clipping_planes_fragment>\n#include <map_fragment>'};group.children[0].material.onBeforeCompile(shader);
 assert.match(shader.fragmentShader,/planeCross/);assert.ok(!shader.fragmentShader.includes('undefined'));
});
test('source vanishing rotation maps world vertical to photo vertical and keeps local anchors untouched',async()=>{
 const {sourceVerticalRotation,windowPlaneSpec}=await import('../src/exterior-photos.js');
 const up=new THREE.Vector3(.01,.98,-.19).normalize(),m=sourceVerticalRotation(up.toArray());
 assert.ok(new THREE.Vector3(0,1,0).applyMatrix3(m).distanceTo(up)<1e-12);
 const win={position:[6,1.4,10],size:[4,2,.1]},spec={anchor:[6.3,10],url:'same.webp'};
 assert.equal(windowPlaneSpec(win,spec),spec);
 const far={...spec,anchor:[11,10]};assert.notEqual(windowPlaneSpec(win,far),far);
});
