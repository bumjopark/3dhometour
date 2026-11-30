import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

export async function decodeBakedPayload(spec, payload) {
  if(spec.encoding===undefined)return payload;
  if(spec.encoding!=='gzip')throw new Error('Unsupported baked mesh encoding');
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',payload)),b=>b.toString(16).padStart(2,'0')).join('');
  if(payload.byteLength!==spec.encodedBytes || hash!==spec.encodedSha256)throw new Error('Compressed baked mesh differs from its review record');
  const bytes=await new Response(new Blob([payload]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  if(bytes.byteLength!==spec.decodedBytes)throw new Error('Decoded baked mesh size differs from its review record');
  return bytes;
}

export async function loadBakedMesh(spec) {
  const response=await fetch(spec.url);
  if(!response.ok)throw new Error(`Baked mesh HTTP ${response.status}`);
  const bytes=await decodeBakedPayload(spec,await response.arrayBuffer());
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
  if(hash!==spec.sha256)throw new Error('Baked mesh SHA256 differs from its review record');
  const view=new DataView(bytes);
  if(view.getUint32(0,true)!==0x46546c67 || view.getUint32(4,true)!==2 || view.getUint32(8,true)!==bytes.byteLength || view.getUint32(16,true)!==0x4e4f534a)throw new Error('Invalid baked GLB');
  const document=JSON.parse(new TextDecoder().decode(new Uint8Array(bytes,20,view.getUint32(12,true))));
  if([...document.images || [],...document.buffers || []].some(item=>item.uri))throw new Error('Baked GLB must contain all its assets');
  const evidence=document.extras?.cyclesBakeV01;
  const geometryOrigin=spec.sourceHomeId?evidence?.geometryOrigin==='automatic-rule-model' && evidence.sourceHomeId===spec.sourceHomeId:evidence?.manualGeometry===true;
  if(evidence?.inputSha256!==spec.sourceMeshSha256 || evidence.metricVerified!==false || !geometryOrigin || evidence.runtimeRelightingBakedSurfaces!==false)throw new Error('Missing baked geometry provenance');
  const bakedMaterials=(document.materials || []).filter(m=>spec.sourceHomeId?/^cycles-v01-diffuse-unlit-\d+$/.test(m.name):m.name==='cycles-v01-diffuse-unlit');
  if(!bakedMaterials.length || !spec.sourceHomeId && bakedMaterials.length!==1 || bakedMaterials.some(m=>!m.extensions?.KHR_materials_unlit || !m.pbrMetallicRoughness?.baseColorTexture || (m.pbrMetallicRoughness.baseColorTexture.texCoord || 0)!==0))throw new Error('Missing unlit diffuse atlas at UV0');
  const warnings=(document.nodes || []).filter(n=>n.extras?.exportRole==='uncertainty-warning');
  const exclusionIds=[...new Set(warnings.map(n=>n.extras.exclusionId))].sort();
  if(warnings.length!==spec.warningNodes || JSON.stringify(exclusionIds)!==JSON.stringify([...spec.exclusionIds].sort()))throw new Error('Uncertainty warnings differ from the reviewed source');
  for(const node of warnings)for(const primitive of document.meshes[node.mesh]?.primitives || [])if(!document.materials[primitive.material]?.extensions?.KHR_materials_unlit)throw new Error('Uncertainty warning must retain its unlit display');
  const gltf=await new GLTFLoader().parseAsync(bytes,'');
  const group=gltf.scene,materials=new Set(),textures=new Set(),geometries=new Set();
  let triangles=0,unlit=0,meshes=0,invalidDynamic=false;
  group.traverse(node=>{
    if(node.isLight || node.isCamera || node.isSkinnedMesh)invalidDynamic=true;
    if(!node.isMesh)return;
    meshes++;geometries.add(node.geometry);
    triangles+=(node.geometry.index?.count || node.geometry.attributes.position.count)/3;
    for(const material of Array.isArray(node.material)?node.material:[node.material]) {
      materials.add(material);
      if(material.isMeshBasicMaterial){material.toneMapped=false;unlit++;}
      Object.values(material).forEach(value=>{if(value?.isTexture)textures.add(value);});
    }
    node.castShadow=false;node.receiveShadow=false;
  });
  const dispose=()=>{
    group.removeFromParent();geometries.forEach(g=>g.dispose());materials.forEach(m=>m.dispose());
    const images=new Set();textures.forEach(t=>{images.add(t.image);t.dispose();});images.forEach(i=>i?.close?.());
  };
  if(invalidDynamic || !unlit || triangles!==spec.triangles){dispose();throw new Error('Baked geometry or material count differs from reviewed export');}
  group.name='cycles-baked-manual-mesh';group.visible=false;
  return {group,summary:{sha256:hash,bytes:bytes.byteLength,meshes,triangles,unlit,
    fixedGeometry:true,lighting:'simulated Cycles diffuse',metricVerified:false,lightingRecoveredFromVideo:false},
    dispose};
}
