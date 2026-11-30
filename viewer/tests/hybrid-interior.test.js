import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {createHybridInterior,hybridWeight} from '../src/hybrid-interior.js';

test('unobserved pixels use mesh; transition is continuous and bounded',()=>{
  assert.equal(hybridWeight(0),0);assert.equal(hybridWeight(.5),0);
  assert.equal(hybridWeight(.8),1);assert.equal(hybridWeight(1),1);
  let last=0;
  for(let a=0;a<=1;a+=.001){const w=hybridWeight(a);assert(w>=last && w<=1);assert(w-last<.006);last=w;}
});
test('failed hybrid draw restores renderer and scene for other homes',()=>{
  const background=new THREE.Color('white'), scene=new THREE.Scene();scene.background=background;
  const structure={visible:true},spark={visible:true},splat={visible:true},target={};let current=target;
  const renderer={toneMapping:THREE.NoToneMapping,toneMappingExposure:1.35,
    getDrawingBufferSize:v=>v.set(200,100),getRenderTarget:()=>current,setRenderTarget:t=>current=t,
    getClearColor:c=>c.set('red'),getClearAlpha:()=>1,setClearColor:()=>{},render:()=>{throw Error('context lost');}};
  const h=createHybridInterior(renderer);
  assert.throws(()=>h.render(scene,new THREE.Camera(),structure,spark,splat),/context lost/);
  assert.equal(scene.background,background);assert.equal(current,target);
  assert.equal(renderer.toneMapping,THREE.NoToneMapping);assert.equal(renderer.toneMappingExposure,1.35);
  assert(structure.visible && spark.visible && splat.visible);h.dispose();
});
