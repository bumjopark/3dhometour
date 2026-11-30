import test from 'node:test';import assert from 'node:assert/strict';import * as THREE from 'three';
import {entryStateSummary} from '../src/entry-state.js';
test('semantic digest is deterministic and detects geometry, material and pose changes',async()=>{
 const s=new THREE.Scene(),m=new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial({color:'#fafaf3'}));s.add(m);s.updateMatrixWorld(true);
 const snap={home:'first',room:'living',position:{x:1,z:2},visualOptions:{pending:false,sky:'clear'}};
 const a=await entryStateSummary(s,snap,'notice');assert.equal(a.ready,true);assert.equal(a.hash,(await entryStateSummary(s,snap,'notice')).hash);
 m.material.color.set('#fafaf2');assert.notEqual(a.hash,(await entryStateSummary(s,snap,'notice')).hash);m.material.color.set('#fafaf3');
 m.position.x=.01;s.updateMatrixWorld(true);assert.notEqual(a.hash,(await entryStateSummary(s,snap,'notice')).hash);m.position.x=0;s.updateMatrixWorld(true);
 m.geometry.attributes.position.array[0]+=.01;assert.notEqual(a.hash,(await entryStateSummary(s,snap,'notice')).hash);
 assert.notEqual(a.hash,(await entryStateSummary(s,{...snap,yaw:1},'notice')).hash);
});
test('pending textures prevent a usable state summary',async()=>{
 const s=new THREE.Scene(),t=new THREE.Texture();s.add(new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial({map:t})));
 assert.equal((await entryStateSummary(s,{visualOptions:{}})).ready,false);
});
