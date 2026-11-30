import * as THREE from 'three';
import { createLensEffect } from '../src/lens-effect.js';
import lensRendering from '../../configs/visual/lens-rendering.json';
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setSize(96,64);document.body.append(renderer.domElement);
renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=.9;
const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(70,1.5,.1,20);
scene.add(new THREE.AmbientLight(0xffffff,1.2));
const geometry=new THREE.PlaneGeometry(20,20),mesh=new THREE.Mesh(geometry);mesh.position.z=-2;scene.add(mesh);
const read=()=>{const a=new Uint8Array(96*64*4);renderer.getContext().readPixels(0,0,96,64,renderer.getContext().RGBA,renderer.getContext().UNSIGNED_BYTE,a);return a;};
const results=[];
for(const photo of [false,true]) {
  mesh.material=photo?new THREE.MeshBasicMaterial({color:new THREE.Color(.22,.51,.73),toneMapped:false}):new THREE.MeshStandardMaterial({color:new THREE.Color(.22,.51,.73),roughness:.8});
  renderer.render(scene,camera);const expected=read();
  for(const lens of ['panini50','panini100','cyl'])for(const sourceMode of ['target','legacy']) {
    const effect=createLensEffect(renderer,lens,{...lensRendering.source,sourceMode});effect.render(camera,()=>renderer.render(scene,camera));const actual=read();
    let maximum=0;for(let i=0;i<actual.length;i++)maximum=Math.max(maximum,Math.abs(actual[i]-expected[i]));
    results.push({photo,lens,sourceMode,maxChannelDifference:maximum,glError:renderer.getContext().getError()});effect.dispose();
  }
  mesh.material.dispose();
}
geometry.dispose();renderer.dispose();window.lensColorResults=results;
