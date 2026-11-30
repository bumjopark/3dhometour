import test from 'node:test';import assert from 'node:assert/strict';import * as THREE from 'three';
import {windowScreenProjection} from '../src/window-projection.js';
test('window coverage clips in lens coordinates without moving camera',()=>{
 const c=new THREE.PerspectiveCamera(90,1,.03,100);const pose=c.position.clone();
 const w={id:'w',position:[0,0,-2],size:[2,2,.1]};
 const p=windowScreenProjection(w,c,'default');assert.ok(Math.abs(p.fraction-.25)<1e-8);assert.deepEqual(c.position,pose);
 const curved=windowScreenProjection(w,c,'panini50');assert.ok(curved.fraction>0&&curved.fraction<=1);
 assert.equal(windowScreenProjection({...w,position:[100,0,-2]},c,'default').fraction,0);
 assert.equal(windowScreenProjection({...w,position:[0,0,2]},c,'default').fraction,null);
});
test('glazing masks omit central mullion and handle without changing the window',async()=>{
 const {glazingScreenProjections}=await import('../src/window-projection.js');
 const c=new THREE.PerspectiveCamera(90,1,.03,100),w={id:'w',position:[0,0,-2],size:[2,2,.1]},old=JSON.stringify(w);
 const panes=glazingScreenProjections(w,c,'default');assert.equal(panes.length,2);assert.equal(JSON.stringify(w),old);
 assert.ok(panes.reduce((s,p)=>s+p.fraction,0)<windowScreenProjection(w,c,'default').fraction);
 assert.ok(Math.max(...panes[0].polygon.map(p=>p[0]))<.5);assert.ok(Math.min(...panes[1].polygon.map(p=>p[0]))>.5);
});
test('frame exclusion follows real depth and omits transparent glass',async()=>{
 const {windowOccluderProjections}=await import('../src/window-projection.js');
 const scene=new THREE.Group(),g=new THREE.Group();g.name='w';scene.add(g);
 const glass=new THREE.Mesh(new THREE.BoxGeometry(2,2,.01),new THREE.MeshBasicMaterial());glass.material.name='kitchen-window-glass';g.add(glass);
 const handle=new THREE.Mesh(new THREE.BoxGeometry(.05,.4,.04),new THREE.MeshBasicMaterial());handle.position.set(.2,0,.2);g.add(handle);g.position.z=-2;
 const camera=new THREE.PerspectiveCamera(90,1,.03,100),parts=windowOccluderProjections({id:'w'},scene,camera,'default');assert.equal(parts.length,1);assert.ok(parts[0].points.every(p=>p[0]>.5));
});
test('production static batching preserves actual window bounds for diagnostics',async()=>{
 const {createMeshInterior}=await import('../src/mesh-interior.js');
 const {windowOccluderProjections}=await import('../src/window-projection.js');
 const win={id:'real-window',type:'window',position:[0,1.5,-2],size:[2,2,.12]},home={id:'projection-test',floor:{minX:-3,minZ:-3,maxX:3,maxZ:3,y:0},meshInterior:{fixtures:[win]}};
 const scene=new THREE.Group();createMeshInterior(home,scene,{photoQuality:false});
 const camera=new THREE.PerspectiveCamera(70,3.12,.03,150);camera.position.y=1.6;
 const parts=windowOccluderProjections(win,scene,camera,'panini50');assert.equal(parts.length,6);
 assert.equal(scene.getObjectByName(win.id).userData.windowOccluderBounds.length,6);
});
