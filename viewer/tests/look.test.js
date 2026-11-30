import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { applyLookSurface, floorUV, parseLook } from '../src/look.js';

test('bright surfaces leave mapped photo colour, emission, texture and tone mapping unchanged',()=>{
  const m=new THREE.MeshStandardMaterial({color:'#827364',emissive:'#192837',emissiveIntensity:.7,map:new THREE.Texture(),roughness:.42});
  const before=JSON.stringify(m.toJSON());assert.equal(applyLookSurface(m,'ceiling'),false);assert.equal(JSON.stringify(m.toJSON()),before);
  const white=new THREE.MeshStandardMaterial();assert.equal(applyLookSurface(white,'ceiling'),true);assert.equal(white.color.getHexString(),'ffffff');
  assert.equal(parseLook('unknown'),'default');
});
test('wood repeats use metres while contact shade keeps separate house-wide UV coordinates',()=>{
  const g=new THREE.PlaneGeometry(4,6);g.rotateX(-Math.PI/2);g.translate(3,0,4);
  const f={minX:1,maxX:5,minZ:1,maxZ:7};floorUV(g,f,[.9,2.4]);
  for(let i=0;i<g.attributes.position.count;i++) {
    const p=g.attributes.position,uv=g.attributes.uv,ao=g.attributes.uv1;
    assert.ok(Math.abs(uv.getX(i)-p.getX(i)/.9)<1e-6);assert.ok(Math.abs(uv.getY(i)-p.getZ(i)/2.4)<1e-6);
    assert.ok(Math.abs(ao.getX(i)-(p.getX(i)-1)/4)<1e-6);assert.ok(Math.abs(ao.getY(i)-(p.getZ(i)-1)/6)<1e-6);
  }
});

test('photographic material UVs use world metres and independent AO coordinates',async()=>{
  const {metricUV}=await import('../src/material-study.js');
  const m=new THREE.Mesh(new THREE.BoxGeometry(2,.1,3));m.position.set(5,0,7);m.rotation.y=Math.PI/2;
  metricUV(m,1.5,{minX:0,maxX:10,minZ:0,maxZ:12});
  const p=m.geometry.attributes.position,v=new THREE.Vector3();
  for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i).applyMatrix4(m.matrixWorld);assert.ok(Math.abs(m.geometry.attributes.uv1.getX(i)-v.x/10)<1e-6);assert.ok(Math.abs(m.geometry.attributes.uv1.getY(i)-v.z/12)<1e-6);}
  assert.equal(parseLook('material-study'),'material-study');
});

test('a bathroom partition tiles only its bathroom-facing side',async()=>{
 const {wallFinishRole}=await import('../src/material-study.js');const bath=[{bounds:[0,0,2,2]}],p={x:2,y:1,z:1};
 assert.equal(wallFinishRole(p,{x:-1,y:0,z:0},bath),'tile');assert.equal(wallFinishRole(p,{x:1,y:0,z:0},bath),'wall');
 assert.equal(wallFinishRole(p,{x:0,y:1,z:0},bath),'wall');
});

import {detailedStudyFurniture} from '../src/material-study.js';
test('detailed study furniture is enabled for static CPU and GPU comparisons without changing defaults',()=>{assert.equal(detailedStudyFurniture('material-study',{software:true}),true);assert.equal(detailedStudyFurniture('material-study',{software:false}),true);assert.equal(detailedStudyFurniture('bright-tex',{software:false}),false);});
