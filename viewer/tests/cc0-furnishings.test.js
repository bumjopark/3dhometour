import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { fitModel,batchModel,parseFurniture } from '../src/cc0-furnishings.js';
test('CC0 normalization handles source rotation/pivot without mutating source geometry',()=>{
 const source=new THREE.Group(),mesh=new THREE.Mesh(new THREE.BoxGeometry(2,3,4),new THREE.MeshStandardMaterial());mesh.position.set(5,3,-8);source.add(mesh);
 const before=mesh.geometry.attributes.position.array.slice(),target=[1.6,1,2.1];const fitted=batchModel(fitModel(source,target,Math.PI/2));fitted.updateMatrixWorld(true);
 const b=new THREE.Box3().setFromObject(fitted,true),size=b.getSize(new THREE.Vector3()).toArray();
 for(let i=0;i<3;i++)assert.ok(Math.abs(size[i]-target[i])<1e-6);assert.ok(Math.abs(b.min.y)<1e-6);assert.ok(Math.abs(b.min.x+b.max.x)<1e-6);assert.ok(Math.abs(b.min.z+b.max.z)<1e-6);
 assert.deepEqual(mesh.geometry.attributes.position.array,before);assert.deepEqual(mesh.position.toArray(),[5,3,-8]);
 assert.equal(parseFurniture('bad'),'default');assert.equal(parseFurniture('cc0'),'cc0');
});
test('assembled geometry stays inside the same rotated footprint as the collider',()=>{
 const group=new THREE.Group(),m=new THREE.MeshStandardMaterial();for(const x of [-1,1]){const n=new THREE.Mesh(new THREE.BoxGeometry(1,2,.7),m);n.position.set(x,2,.4);group.add(n);}
 const p=batchModel(fitModel(group,[1.18,.85,1.55]));p.position.set(5,.04,3);p.rotation.y=.7;p.updateMatrixWorld(true);
 const b=new THREE.Box3().setFromObject(p,true),size=b.getSize(new THREE.Vector3()).toArray(),c=Math.cos(.7),s=Math.sin(.7);
 assert.ok(Math.abs(size[0]-(1.18*c+1.55*s))<1e-6);assert.ok(Math.abs(size[2]-(1.18*s+1.55*c))<1e-6);assert.ok(Math.abs(b.min.y-.04)<1e-6);
 assert.equal(p.children.length,1);
});
