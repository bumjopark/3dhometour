import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { webcrypto,createHash } from 'node:crypto';
import * as THREE from 'three';
import { exportMeshScene, mixSRGBBytes } from '../src/export-mesh-scene.js';

// Node has Blob but not the browser FileReader required by Three's real binary
// exporter. This minimal asynchronous adapter is only for texture-free tests.
globalThis.crypto ||= webcrypto;
globalThis.FileReader ||= class {
  readAsArrayBuffer(blob){blob.arrayBuffer().then(result=>{this.result=result;this.onloadend?.();},error=>this.onerror?.(error));}
};
const homeJson=readFileSync(new URL('../public/homes/pyeongchon84b-mesh-v5.json',import.meta.url),'utf8');
const home=JSON.parse(homeJson);
const decode=buffer=>JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,new DataView(buffer).getUint32(12,true))));
const sha=value=>createHash('sha256').update(value).digest('hex');
function fixtureScene(){
  const structure=new THREE.Group();structure.position.set(1,0,-2);structure.visible=false;
  const material=new THREE.MeshStandardMaterial({color:'#d0d0c0'});
  for(const wall of home.walls){
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(Math.abs(wall.from[0]-wall.to[0])||wall.thickness,wall.height,Math.abs(wall.from[1]-wall.to[1])||wall.thickness),material);
    mesh.position.set((wall.from[0]+wall.to[0])/2,.45,(wall.from[1]+wall.to[1])/2);
    mesh.scale.y=.9/wall.height;mesh.userData.fullHeight=wall.height;structure.add(mesh);
  }
  for(const fixture of home.meshInterior.fixtures){
    const group=new THREE.Group();group.name=fixture.id;group.position.fromArray(fixture.position);group.rotation.y=fixture.rotationY;
    const emissive=['window','ceiling-light'].includes(fixture.type);
    const mat=emissive?new THREE.MeshStandardMaterial({emissive:'#ffeecc',emissiveIntensity:1.1}):material;
    group.add(new THREE.Mesh(new THREE.BoxGeometry(...fixture.size),mat));
    if(fixture.type==='ceiling-light')group.visible=false;
    structure.add(group);
  }
  const ceiling=new THREE.Mesh(new THREE.BoxGeometry(10,.08,8),material);ceiling.name='modeled-ceiling';ceiling.visible=false;structure.add(ceiling);
  const marker=new THREE.Mesh(new THREE.ConeGeometry(.1,.3),material);marker.name='navigation-marker';marker.userData.exportSkip=true;structure.add(marker);
  const warning=new THREE.Mesh(new THREE.BoxGeometry(1,.045,1),material);warning.userData.uncertain=true;warning.userData.exclusionId='fixture-warning';structure.add(warning);
  const line=new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(),new THREE.Vector3(1,0,1)]),new THREE.LineBasicMaterial());structure.add(line);
  structure.add(new THREE.DirectionalLight());
  return structure;
}
const state=root=>{const entries=[];root.traverse(n=>entries.push({uuid:n.uuid,visible:n.visible,p:n.position.toArray(),q:n.quaternion.toArray(),s:n.scale.toArray(),matrix:n.matrix.toArray(),matrixWorld:n.matrixWorld.toArray(),children:n.children.map(c=>c.uuid),geometry:n.geometry?.uuid,material:n.material?.uuid}));return entries;};

test('declared scanned-material mix is encoded in linear light and retains alpha',()=>{
  const pixels=new Uint8ClampedArray([0,128,255,91]);
  assert.deepEqual([...mixSRGBBytes(pixels,[.5,.5,.5],1)],[0,128,255,91]);
  assert.deepEqual([...mixSRGBBytes(pixels,[.5,.5,.5],0)],[188,188,188,91]);
  assert.deepEqual([...pixels],[0,128,255,91]);
});

test('automatic export accepts runtime starts but rejects a changed wall',async()=>{
  const source=structuredClone(home);source.automation={status:'needs_review'};
  const loaded=structuredClone(source);loaded.rooms[0].yaw=(loaded.rooms[0].yaw??0)+.2;
  const result=await exportMeshScene(fixtureScene(),loaded,{sourceHomeText:JSON.stringify(source)});
  const extras=decode(result.arrayBuffer).scenes[0].extras;
  assert.deepEqual(extras.sourceHome,source);assert.deepEqual(extras.runtimeHome,loaded);
  loaded.walls[0].from[0]+=.01;
  await assert.rejects(exportMeshScene(fixtureScene(),loaded,{sourceHomeText:JSON.stringify(source)}),/source home JSON differs/);
});

test('automatic export keeps a modeled basic ceiling panel without live mutation',async()=>{
  const model=structuredClone(home);model.automation={status:'needs_review'};
  const scene=fixtureScene(),decor=new THREE.Group();decor.name='look-decorations';
  const lamp=new THREE.Mesh(new THREE.BoxGeometry(.7,.025,.3),new THREE.MeshBasicMaterial({color:'#fffdf5'}));decor.add(lamp);scene.add(decor);
  const before=state(scene);const result=await exportMeshScene(scene,model,{sourceHomeText:JSON.stringify(model)});
  assert.deepEqual(state(scene),before);assert.ok(decode(result.arrayBuffer).nodes.some(n=>n.name.startsWith('ceiling-emitter-')));
});

test('actual GLTFExporter exports detached triangles and restores hidden geometry without live mutation',async()=>{
  const structure=fixtureScene(),before=state(structure),homeBefore=JSON.stringify(home);
  const result=await exportMeshScene(structure,home,{sourceHomeText:homeJson});
  assert.deepEqual(state(structure),before);assert.equal(JSON.stringify(home),homeBefore);
  assert.equal(result.manifest.sourceHomeSha256,sha(homeJson));assert.equal(result.manifest.glbSha256,sha(Buffer.from(result.arrayBuffer)));
  assert.equal(result.homeJson,homeJson);assert.equal(result.blob.size,result.arrayBuffer.byteLength);
  const gltf=decode(result.arrayBuffer);
  assert.equal(gltf.asset.version,'2.0');assert.equal(gltf.scenes[0].extras.homeId,home.id);
  assert.deepEqual(gltf.scenes[0].extras.sourceHome,home);
  assert.ok(gltf.nodes.some(n=>n.name==='modeled-ceiling'));
  assert.ok(gltf.nodes.some(n=>n.name==='kitchen-ceiling-light--ceiling-emitter'));
  assert.ok(gltf.nodes.some(n=>n.name==='kitchen-window--window-glass'));
  assert.equal(gltf.nodes.some(n=>n.name==='navigation-marker'),false);
  assert.equal(gltf.cameras,undefined);assert.equal(gltf.extensionsUsed?.includes('KHR_lights_punctual')||false,false);
  assert.ok(gltf.meshes.every(m=>m.primitives.every(p=>p.mode===undefined||p.mode===4)));
  const wall=gltf.nodes.find(n=>n.name===`wall-${home.walls[0].id}`);
  assert.ok(Math.abs(wall.matrix[13]-1.2)<1e-9);assert.equal(wall.matrix[5],1);
  assert.equal(result.manifest.stats.restoredWalls.length,home.walls.length);
  assert.equal(result.manifest.stats.skipped.tagged,1);assert.equal(result.manifest.stats.skipped.lines,1);assert.equal(result.manifest.stats.skipped.lights,1);
  assert.equal(result.manifest.stats.uncertainMeshes,1);
  assert.deepEqual(result.manifest.rootWorldMatrix.slice(12,15),[1,0,-2]);
});

test('guards reject a source mismatch, missing fixtures, unknown cone and shader/splat data',async()=>{
  await assert.rejects(exportMeshScene(fixtureScene(),home,{sourceHomeText:JSON.stringify({...home,title:'changed'})}),/source home JSON differs/u);
  const missing=fixtureScene();missing.remove(missing.getObjectByName('sink'));
  await assert.rejects(exportMeshScene(missing,home,{sourceHomeText:homeJson}),/missing modeled fixture/u);
  const cone=fixtureScene();const marker=cone.getObjectByName('navigation-marker');marker.name='';delete marker.userData.exportSkip;
  await assert.rejects(exportMeshScene(cone,home,{sourceHomeText:homeJson}),/untagged cone/u);
  const shader=fixtureScene();shader.children[0].material=new THREE.ShaderMaterial();
  await assert.rejects(exportMeshScene(shader,home,{sourceHomeText:homeJson}),/unsupported surface material/u);
  const splat=fixtureScene();const fake=new THREE.Group();fake.isSplatMesh=true;splat.add(fake);
  await assert.rejects(exportMeshScene(splat,home,{sourceHomeText:homeJson}),/Gaussian/u);
});

test('nonfinite geometry is rejected before writing any GLB',async()=>{
  const scene=fixtureScene();scene.children[0].geometry.attributes.position.array[0]=Infinity;
  await assert.rejects(exportMeshScene(scene,home,{sourceHomeText:homeJson}),/nonfinite position/u);
});
