import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { FURNISHING_CATALOG } from './furnishing-catalog.js';
import config from '../../configs/visual/furniture-assets.json' with {type:'json'};

export const parseFurniture=v=>v==='cc0'?'cc0':'default';
const sources=new Map(),prototypes=new Map(),materials=new Map();
const boxOf=o=>{o.updateMatrixWorld(true);return new THREE.Box3().setFromObject(o,true);};
export function fitModel(source,size,yaw=0) {
  const model=source.clone(true),pivot=new THREE.Group();pivot.add(model);model.rotation.y+=yaw;
  const b=boxOf(pivot),extent=b.getSize(new THREE.Vector3()),center=b.getCenter(new THREE.Vector3());
  if(extent.toArray().some(v=>v<=1e-8))throw new Error('Degenerate furniture bounds');
  model.position.x-=center.x;model.position.y-=b.min.y;model.position.z-=center.z;
  pivot.scale.set(size[0]/extent.x,size[1]/extent.y,size[2]/extent.z);pivot.updateMatrixWorld(true);return pivot;
}
function material(m) {
  const key=m.name || m.uuid;
  if(!materials.has(key))materials.set(key,new THREE.MeshStandardMaterial({name:'cc0-'+key,
    color:config.palette[key] || m.color,roughness:key.startsWith('metal')?config.metal_roughness:config.roughness,
    metalness:key.startsWith('metal')?config.metalness:0,map:m.map || null,side:m.side}));
  return materials.get(key);
}
export function batchModel(source,convert=m=>m) {
  source.updateMatrixWorld(true);const batches=new Map(),result=new THREE.Group();
  source.traverse(n=>{
    if(!n.isMesh)return;
    if(Array.isArray(n.material))throw new Error('Unexpected multi-material GLB primitive');
    const m=convert(n.material),g=n.geometry.index?n.geometry.toNonIndexed():n.geometry.clone();g.applyMatrix4(n.matrixWorld);
    if(!g.attributes.normal)g.computeVertexNormals();
    const key=[...Object.keys(g.attributes)].sort().join(',');let byAttributes=batches.get(m);if(!byAttributes)batches.set(m,byAttributes=new Map());
    if(!byAttributes.has(key))byAttributes.set(key,[]);byAttributes.get(key).push(g);
  });
  for(const [m,groups] of batches)for(const geometries of groups.values()) {
    const merged=mergeGeometries(geometries,false);geometries.forEach(g=>g.dispose());if(!merged)throw new Error('Furniture batching failed');
    const mesh=new THREE.Mesh(merged,m);mesh.castShadow=mesh.receiveShadow=true;result.add(mesh);
  }
  return result;
}
function source(file) {
  if(!sources.has(file))sources.set(file,new GLTFLoader().loadAsync(config.baseUrl+file).then(g=>g.scene));
  return sources.get(file);
}
async function prototype(kind) {
  if(!prototypes.has(kind))prototypes.set(kind,(async()=>{
    const parts=config.models[kind],size=FURNISHING_CATALOG[kind].size,assembly=new THREE.Group();
    for(const p of parts) {const fitted=fitModel(await source(p.file),p.size || size,p.yaw);fitted.position.fromArray(p.position || [0,0,0]);assembly.add(fitted);}
    // Fit the assembled outer bounds exactly, retaining the configured relative parts.
    const fitted=fitModel(assembly,size),batched=batchModel(fitted,material),b=boxOf(batched),actual=b.getSize(new THREE.Vector3()).toArray();
    if(actual.some((v,i)=>Math.abs(v-size[i])>1e-5) || Math.abs(b.min.y)>1e-5)throw new Error('CC0 catalog-size mismatch: '+kind);
    return batched;
  })());
  return prototypes.get(kind);
}
export function upgradeFurnishings(home,group,{onDirty=()=>{}}={}) {
  let disposed=false;const selected=(home.furnishings || []).filter(f=>config.models[f.kind]);
  const state={pending:selected.length,errors:[],requested:selected.length,replaced:0,bounds:[],source:'Kenney Furniture Kit CC0',reconstructed:false};
  for(const item of selected) {
    const old=group.children.find(c=>c.name===item.id);
    prototype(item.kind).then(p=>{
      if(disposed)return;
      const model=p.clone(true);model.name=item.id;model.position.copy(old.position);model.rotation.copy(old.rotation);model.userData={...old.userData,cc0:true};
      old.removeFromParent();group.add(model);state.replaced++;
      const b=boxOf(model),size=FURNISHING_CATALOG[item.kind].size,c=Math.abs(Math.cos(item.rotation)),s=Math.abs(Math.sin(item.rotation));
      const expected=[size[0]*c+size[2]*s,size[1],size[0]*s+size[2]*c],actual=b.getSize(new THREE.Vector3()).toArray();
      const error=Math.max(0,...actual.map((v,i)=>v-expected[i]));
      state.bounds.push({id:item.id,kind:item.kind,catalogSize:size,expectedEnvelope:expected,actual,maxOverflow:error,minY:b.min.y,position:model.position.toArray(),rotation:item.rotation});
      if(error>1e-5 || Math.abs(b.min.y-(home.floor.y+.04))>1e-5)state.errors.push('Placement bounds mismatch: '+item.id);
    }).catch(e=>{if(!disposed)state.errors.push(String(e));}).finally(()=>{if(!disposed){state.pending--;onDirty();}});
  }
  return {state,dispose(){disposed=true;}};
}
