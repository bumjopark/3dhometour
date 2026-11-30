import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {textureBytes,sceneTextureMemory,lensTargetMemory} from '../src/render-resources.js';

test('texture storage includes every mip level and half-float components',()=>{
 const texture=new THREE.Texture({width:4,height:2});
 assert.equal(textureBytes(texture),(8+2+1)*4);
 texture.type=THREE.HalfFloatType;texture.generateMipmaps=false;
 assert.equal(textureBytes(texture),8*4*2);
});
test('resident clone handles deduplicate while non-uploaded images do not count',()=>{
 const a=new THREE.Texture({width:4,height:4}),b=a.clone(),pending=new THREE.Texture({width:2048,height:2048});
 const scene=new THREE.Scene();scene.add(new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshStandardMaterial({map:a,normalMap:b,roughnessMap:pending})));
 const handle={};const renderer={properties:{get:t=>({__webglTexture:t===pending?undefined:handle})},info:{memory:{textures:7}}};
 const result=sceneTextureMemory(scene,renderer);assert.equal(result.sceneImageCount,1);assert.equal(result.sceneImageBytes,(16+4+1)*4);assert.equal(result.rendererTextureCount,7);
});
test('lens MSAA storage stays separate from scene image budget',()=>{
 assert.equal(lensTargetMemory(null).estimatedBytes,0);
 assert.equal(lensTargetMemory({sourceMode:'target',width:100,height:50,samples:4}).estimatedBytes,5000*(4+4*8));
});
