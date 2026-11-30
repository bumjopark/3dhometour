import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {createFurnishings} from '../src/furnishings.js';

test('automatic shower keeps its solid frame but renders a separate see-through pane',()=>{
  const base={floor:{y:0},furnishings:[{id:'shower1',kind:'shower',x:2,z:3,rotation:0}]};
  const parent=new THREE.Group();
  const automatic=createFurnishings({...base,automation:{status:'needs_review'}},parent);
  const pane=automatic.group.getObjectByName('shower-glass');
  assert.ok(pane);assert.equal(pane.material.transparent,true);assert.ok(pane.material.opacity>0&&pane.material.opacity<.5);
  assert.equal(pane.material.depthWrite,false);assert.equal(pane.castShadow,false);
  assert.equal(automatic.group.children[0].material.transparent,false);
  const manual=createFurnishings(base,parent);assert.equal(manual.group.getObjectByName('shower-glass'),undefined);
  assert.deepEqual(new THREE.Box3().setFromObject(automatic.group).getSize(new THREE.Vector3()).toArray(),new THREE.Box3().setFromObject(manual.group).getSize(new THREE.Vector3()).toArray());
  automatic.dispose();manual.dispose();
});
