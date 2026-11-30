import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as THREE from 'three';
import { validateHome } from '../src/validate-home.js';
import { canOccupy,moveWithCollisions } from '../src/navigation.js';
import { FURNISHING_CATALOG,furnishingBounds } from '../src/furnishing-catalog.js';
import { createFurnishings } from '../src/furnishings.js';
const base=()=>JSON.parse(readFileSync(new URL('../public/homes/foreon84a-mesh-v1.json',import.meta.url)));
const example=()=>({id:'example-bed',kind:'bed-single',room:'bedroom3',x:12.75,z:8.45,rotation:0,source:'typical',evidence:{note:'Unobserved example placement'}});
const home=()=>({...base(),furnishings:[example()]});

test('examples validate without mutation and reject unknown, outside and wall-crossing placement',()=>{
  const h=home(),before=structuredClone(h);validateHome(h);assert.deepEqual(h,before);
  for(const [change,error] of [[{kind:'unknown'},/kind/],[{x:13.0},/inside its room/],[{room:'missing'},/room/],[{rotation:.4},/quarter-turn/],[{source:'actual'},/source/]]) {
    const bad=home();Object.assign(bad.furnishings[0],change);assert.throws(()=>validateHome(bad),error);
  }
  const w=home();w.walls.push({id:'test-wall',from:[12.6,7.1],to:[12.6,9.6],height:2.4,thickness:.1});assert.throws(()=>validateHome(w),/overlaps a wall/);
});
test('video evidence must name a real source and time; plan evidence needs a pixel location',()=>{
  for(const source of ['plan','video']) {const h=home();h.furnishings[0].source=source;assert.throws(()=>validateHome(h),/evidence/);}
  const h=home();Object.assign(h.furnishings[0],{source:'video',evidence:{video:'primary',seconds:6,note:'Visible in source'}});validateHome(h);
});
test('swept camera collision follows rotated model and disabling removes its collider',()=>{
  const h=home(),b=furnishingBounds(h.furnishings[0]);
  assert.equal(canOccupy({x:12.6,z:8.45},h),false);
  const a={x:11.6,z:8.45},end=moveWithCollisions(a,{x:1,z:0},h);
  assert.ok(Math.abs(end.x-(b[0]-.22))<1e-5);assert.equal(canOccupy(end,h),true);
  const off={...h,furnishings:[]};assert.equal(canOccupy({x:12.6,z:8.45},off),true);
  h.furnishings[0].rotation=Math.PI/2;const rotated=furnishingBounds(h.furnishings[0]);assert.ok(Math.abs(rotated[2]-rotated[0]-2.1)<1e-6);
});
test('examples cannot duplicate a textured fixture or another solid furnishing',()=>{
  const h=home(),f=h.furnishings[0];h.furnishings.push({...f,id:'duplicate-bed'});assert.throws(()=>validateHome(h),/overlaps furnishing/);
  const photo=home();photo.meshInterior.fixtures.push({id:'photo-wall',type:'photo-panel',position:[12.6,1,8.45],size:[1,1,.01],rotationY:0,collision:false,confidence:'low',material:{color:'#ffffff',roughness:1,metalness:0,textureUrl:'./example.jpg'},evidence:'Test projected photo'});assert.throws(()=>validateHome(photo),/overlaps an existing photo/);
});
test('all library kinds render within their ground footprint and share geometry across houses',()=>{
  for(const [kind,model] of Object.entries(FURNISHING_CATALOG)) {
    const h={floor:{y:0},furnishings:[{id:'sample',kind,x:0,z:0,rotation:0}]};
    const a=createFurnishings(h,new THREE.Group()),b=createFurnishings(h,new THREE.Group());
    const mesh=a.group.children[0];mesh.geometry.computeBoundingBox();const box=mesh.geometry.boundingBox;
    assert.ok(box.min.x>=-model.size[0]/2-.001&&box.max.x<=model.size[0]/2+.001,kind+' width');
    assert.ok(box.min.z>=-model.size[2]/2-.001&&box.max.z<=model.size[2]/2+.001,kind+' depth');
    assert.equal(mesh.geometry,b.group.children[0].geometry);assert.ok(a.summary.triangles>0);
  }
});

test('material-study keeps every example geometry inside its original collider and leaves defaults untouched',()=>{
  for(const [kind,model] of Object.entries(FURNISHING_CATALOG)) {
    const h={automation:{},floor:{y:0},furnishings:[{id:'sample',kind,x:0,z:0,rotation:0}]};
    const before=createFurnishings(h,new THREE.Group()).group.children[0];
    const study=createFurnishings(h,new THREE.Group(),{study:true}).group.children[0];
    study.geometry.computeBoundingBox();const b=study.geometry.boundingBox;
    assert.ok(b.min.x>=-model.size[0]/2-.001&&b.max.x<=model.size[0]/2+.001,kind+' width');
    assert.ok(b.min.z>=-model.size[2]/2-.001&&b.max.z<=model.size[2]/2+.001,kind+' depth');
    assert.notEqual(study.geometry,before.geometry);
    assert.equal(createFurnishings(h,new THREE.Group()).group.children[0].geometry,before.geometry);
  }
});

test('study bathtub has an open bowl with a floor below the rim',()=>{
 const h={floor:{y:0},furnishings:[{id:'tub',kind:'bathtub',x:0,z:0,rotation:0}]};
 const m=createFurnishings(h,new THREE.Group(),{study:true}).group.children[0];m.updateMatrixWorld(true);
 const ray=new THREE.Raycaster(new THREE.Vector3(.2,2,0),new THREE.Vector3(0,-1,0));
 const hit=ray.intersectObject(m)[0];assert.ok(hit);
 assert.ok(Math.abs(hit.point.y-.20)<1e-6,'must hit the inner floor, not the reverse-facing underside');
 assert.ok(hit.face.normal.y>.99,'inside floor faces the room');
});
