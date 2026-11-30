import * as THREE from 'three';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { validateHome } from './validate-home.js';

const jsonCopy = value => JSON.parse(JSON.stringify(value));
const canonical = value => JSON.stringify(value, (_, entry) => entry && typeof entry === 'object' && !Array.isArray(entry)
  ? Object.fromEntries(Object.keys(entry).sort().map(key => [key, entry[key]])) : entry);
const sha256 = async value => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',
  typeof value === 'string' ? new TextEncoder().encode(value) : value)), byte => byte.toString(16).padStart(2, '0')).join('');
const fail = message => { throw new Error(`Mesh export: ${message}`); };

export function mixSRGBBytes(bytes,base,strength) {
  const output=new Uint8ClampedArray(bytes);
  for(let i=0;i<output.length;i+=4)for(let c=0;c<3;c++){
    const s=bytes[i+c]/255,linear=s<=.04045?s/12.92:((s+.055)/1.055)**2.4;
    const mixed=base[c]*(1-strength)+linear*strength;
    output[i+c]=255*(mixed<=.0031308?mixed*12.92:1.055*mixed**(1/2.4)-.055);
  }
  return output;
}

function localMatrix(node) {
  return node.matrixAutoUpdate ? new THREE.Matrix4().compose(node.position, node.quaternion, node.scale) : node.matrix.clone();
}

function worldMatrixWithoutMutation(node) {
  const ancestors=[]; for(let current=node;current;current=current.parent)ancestors.unshift(current);
  return ancestors.reduce((matrix,current)=>matrix.multiply(localMatrix(current)),new THREE.Matrix4());
}

function readGlb(buffer) {
  const view=new DataView(buffer);
  if(view.getUint32(0,true)!==0x46546c67 || view.getUint32(4,true)!==2 || view.getUint32(8,true)!==buffer.byteLength) fail('invalid binary glTF header');
  const size=view.getUint32(12,true);
  if(view.getUint32(16,true)!==0x4e4f534a)fail('missing glTF JSON chunk');
  return JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,size)));
}

async function imageReady(texture, timeoutMs) {
  const deadline=performance.now()+timeoutMs;
  while(performance.now()<deadline) {
    const image=texture.image;
    if(image && image.width>0 && image.height>0 && (image.complete===undefined || (image.complete && image.naturalWidth>0)))return image;
    await new Promise(resolve=>setTimeout(resolve,25));
  }
  fail(`texture did not finish loading within ${timeoutMs}ms: ${texture.name || texture.uuid}`);
}

/**
 * Export a detached copy of the complete modeled structure, never the live scene.
 * Browser API (FileReader/canvas) is required by Three's PNG-embedding exporter.
 * No download, scene mutation, UI control, remote upload, baking, or inference.
 *
 * Returns { arrayBuffer, blob, manifest, homeJson }. The caller saves all four
 * relevant artifacts: GLB bytes, manifest JSON, exact homeJson and its own source
 * code hashes. sourceHomeText is an optional already-read exact JSON string.
 */
export async function exportMeshScene(structure, home, { sourceHomeText, textureTimeoutMs=15000 }={}) {
  validateHome(home);
  if(home.kind!=='floorplan' || !home.meshInterior || home.splat!=null)fail('requires a manual mesh floorplan with splat:null');
  if(!structure?.isGroup || structure.isScene)fail('pass the structure Group, not the whole render scene');
  if(!Number.isFinite(textureTimeoutMs) || textureTimeoutMs<1 || textureTimeoutMs>60000)fail('invalid texture loading deadline');
  const homeSnapshot=jsonCopy(home),snapshotCanonical=canonical(homeSnapshot);
  let homeJson=sourceHomeText;
  const sourceUrl=`./homes/${home.id}.json`;
  if(homeJson===undefined) {
    const response=await fetch(sourceUrl,{cache:'no-store',signal:AbortSignal.timeout(15000)});
    if(!response.ok)fail(`cannot read exact source home JSON (${response.status})`);
    homeJson=await response.text();
  }
  if(typeof homeJson!=='string')fail('source home JSON missing');
  const sourceHome=JSON.parse(homeJson);
  const withoutStarts=value=>{const copy=jsonCopy(value);delete copy.start;for(const room of copy.rooms){delete room.spawn;delete room.yaw;delete room.pitch;}return copy;};
  const runtimeStartsOnly=home.automation && canonical(withoutStarts(sourceHome))===canonical(withoutStarts(homeSnapshot));
  if(canonical(sourceHome)!==snapshotCanonical && !runtimeStartsOnly)fail('source home JSON differs from the loaded home');
  const sourceHomeSha256=await sha256(homeJson),sourceHomeCanonicalSha256=await sha256(snapshotCanonical);
  // Reject custom splat/shader objects even if they happen to be hidden.
  structure.traverse(node=>{
    if(/splat|spark/i.test(`${node.type} ${node.constructor?.name}`) || node.isSplatMesh || node.isSparkRenderer)fail('Gaussian/Spark object found inside structure');
    if(node.isMesh && (node.isSkinnedMesh || node.isInstancedMesh))fail('animated/instanced objects require an explicit export policy');
    if(node.isMesh && node.geometry?.type==='ConeGeometry' && !node.userData.exportSkip && node.name!=='navigation-marker')fail('untagged cone: tag the navigation marker with exportSkip:true');
  });
  const materials=new Map(),geometries=new Map(),textures=new Map(),textureSlots=[];
  const stats={meshes:0,triangles:0,groups:0,restoredWalls:[],forcedVisible:0,
    skipped:{tagged:0,lights:0,cameras:0,lines:0,points:0,helpers:0},uncertainMeshes:0};
  const nodeMapping=[],fixtureIds=new Set(home.meshInterior.fixtures.map(f=>f.id));
  const fixtureNodes=new Set(),world=worldMatrixWithoutMutation(structure);
  const warnings=[
    'Manual video-informed geometry and assumed metric scale; this is not a recovered photographic mesh.',
    'Overview wall shortening is removed, and hidden modeled ceilings/fixtures are included.',
    'Three lights, scene environment, navigation markers, lines, points and helpers are not exported. Emissive fixture materials remain.',
    'Orange uncertainty meshes remain warning geometry. Excluded areas are not reconstructed rooms.',
    'Material batching in the viewer prevents exact triangle-to-fixture attribution; fixture specifications and named groups remain in extras.',
    'Standard PBR/maps are exported; Three tone mapping, renderer shadows, PMREM and screenshot appearance are not baked.',
    'Existing floor contact occlusion is an approximate synthetic AO map, not measured illumination.'
  ];
  const cloneMaterial=material=>{
    if(!(material?.isMeshStandardMaterial || home.automation && material?.isMeshBasicMaterial) || material.isShaderMaterial)fail(`unsupported surface material ${material?.type}`);
    const mix=material.userData.exportColorMix;
    if(material.onBeforeCompile!==THREE.Material.prototype.onBeforeCompile && !(home.automation && mix && material.customProgramCacheKey()===`material-study-${mix.role}-${mix.strength}-${mix.baseLinear.join(',')}`))fail('custom material shader would not survive standard glTF export');
    if(materials.has(material))return materials.get(material);
    const clone=material.clone();materials.set(material,clone);
    // An environment is deliberately excluded; Blender chooses new lighting.
    clone.envMap=null;
    for(const key of Object.keys(material))if(material[key]?.isTexture && key!=='envMap') {
      const texture=material[key];
      if(texture.isRenderTargetTexture || texture.isCompressedTexture || texture.isVideoTexture || texture.isDataTexture)fail(`unsupported non-static texture in ${key}`);
      textureSlots.push({clone,key,texture,mix:key==='map'?mix:null});
    }
    return clone;
  };
  const cloneGeometry=geometry=>{
    if(geometries.has(geometry))return geometries.get(geometry);
    if(!geometry?.isBufferGeometry || !geometry.attributes.position)fail('mesh has no static position buffer');
    for(const [name,attribute]of Object.entries(geometry.attributes)) {
      if(attribute.isInterleavedBufferAttribute)fail(`interleaved ${name} requires a separate verified conversion`);
      for(const value of attribute.array)if(!Number.isFinite(value))fail(`nonfinite ${name} attribute`);
    }
    if(geometry.index)for(const value of geometry.index.array)if(!Number.isInteger(value)||value<0||value>=geometry.attributes.position.count)fail('invalid triangle index');
    const clone=geometry.clone();geometries.set(geometry,clone);return clone;
  };
  const copyNode=(source,parent,path,inheritedFixture=null)=>{
    const skip=source.userData.exportSkip || source.name==='navigation-marker' || home.automation && source.isMesh && !Array.isArray(source.material) && source.material.visible===false;
    const reason=skip?'tagged':source.isLight?'lights':source.isCamera?'cameras':source.isLine?'lines':source.isPoints?'points':/Helper$/.test(source.type)?'helpers':null;
    if(reason){stats.skipped[reason]++;return null;}
    if(!source.isMesh && !source.isGroup && source.type!=='Object3D')fail(`unsupported structure node ${source.type}`);
    let target;
    if(source.isMesh) {
      const material=Array.isArray(source.material)?source.material.map(cloneMaterial):cloneMaterial(source.material);
      target=new THREE.Mesh(cloneGeometry(source.geometry),material);
      stats.meshes++;stats.triangles+=(source.geometry.index?.count || source.geometry.attributes.position.count)/3;
    } else {target=new THREE.Group();stats.groups++;}
    target.name=source.name || `mesh-export-${path.replaceAll('/','-')}`;
    target.position.copy(source.position);target.quaternion.copy(source.quaternion);target.scale.copy(source.scale);
    target.matrixAutoUpdate=source.matrixAutoUpdate;
    if(!source.matrixAutoUpdate)target.matrix.copy(source.matrix);
    target.userData=jsonCopy(source.userData);target.visible=true;
    if(home.automation && source.isMesh && source.parent?.name==='look-decorations' && source.material?.isMeshBasicMaterial){
      target.userData.exportRole='ceiling-emitter';target.name=`ceiling-emitter-${path.replaceAll('/','-')}`;
    }
    if(!source.visible)stats.forcedVisible++;
    if(source.userData.uncertain){target.userData.exportRole='uncertainty-warning';stats.uncertainMeshes++;}
    if(fixtureIds.has(source.name)){
      fixtureNodes.add(source.name);target.userData.fixtureId=source.name;
      target.userData.fixtureSpecification=jsonCopy(home.meshInterior.fixtures.find(f=>f.id===source.name));
    }
    const activeFixture=fixtureIds.has(source.name)?home.meshInterior.fixtures.find(f=>f.id===source.name):inheritedFixture;
    if(source.isMesh && activeFixture && !Array.isArray(source.material)
      && source.material.emissive?.getHex()!==0 && source.material.emissiveIntensity>0) {
      const role=['window','living-window'].includes(activeFixture.type)?'window-glass'
        :['ceiling-light','living-ceiling-panel'].includes(activeFixture.type)?'ceiling-emitter':null;
      if(role){target.name=`${activeFixture.id}--${role}`;target.userData.exportRole=role;target.userData.fixtureId=activeFixture.id;}
    }
    if(source.userData.fullHeight!==undefined) {
      const height=source.userData.fullHeight;
      const wall=home.walls.find(w=>Math.abs((w.from[0]+w.to[0])/2-source.position.x)<1e-6
        &&Math.abs((w.from[1]+w.to[1])/2-source.position.z)<1e-6&&Math.abs(w.height-height)<1e-6);
      if(!wall)fail('fullHeight wall does not match the source home');
      target.scale.y=1;target.position.y=home.floor.y+height/2;target.matrixAutoUpdate=true;
      target.name=`wall-${wall.id}`;target.userData.wallId=wall.id;stats.restoredWalls.push(wall.id);
    }
    nodeMapping.push({path,name:target.name,type:source.type,sourceName:source.name || null,role:target.userData.exportRole || null,
      fixtureId:target.userData.fixtureId || null,wallId:target.userData.wallId || null});
    parent.add(target);source.children.forEach((child,index)=>copyNode(child,target,`${path}/${index}`,activeFixture));return target;
  };
  const scene=new THREE.Scene();scene.name=`${home.id}-mesh-export`;
  let root;
  try {
    root=copyNode(structure,scene,'0');
    root.matrix.copy(world);root.matrixAutoUpdate=false;
    if(!stats.meshes)fail('no triangle meshes');
    if(stats.restoredWalls.length!==home.walls.length || new Set(stats.restoredWalls).size!==home.walls.length)fail('structure does not contain every full-height source wall');
    for(const id of fixtureIds)if(!fixtureNodes.has(id))fail(`missing modeled fixture group ${id}`);
    for(const {clone,key,texture,mix}of textureSlots) {
      const cacheKey=mix?clone:texture;
      if(!textures.has(cacheKey)) {
        const image=await imageReady(texture,textureTimeoutMs);
        // Texture.clone()/copy() normally increments the shared Source version.
        // Supply a detached Source before copy so the live renderer is untouched.
        let exportedImage=image;
        if(mix){
          const canvas=globalThis.document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;
          const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
          pixels.data.set(mixSRGBBytes(pixels.data,mix.baseLinear,mix.strength));ctx.putImageData(pixels,0,0);exportedImage=canvas;
        }
        const sourceView=Object.create(texture);sourceView.source=new THREE.Source(exportedImage);
        const detached=new THREE.Texture().copy(sourceView);detached.userData.mimeType='image/png';
        textures.set(cacheKey,detached);
      }
      clone[key]=textures.get(cacheKey);
    }
    const sourceMetadata={schema:'manual-home-mesh-glb-v1',homeId:home.id,sourceHomeUrl:sourceUrl,sourceHomeSha256,
      sourceHomeCanonicalSha256,metricVerified:false,units:'meters',coordinateConvention:'Three/glTF right-handed Y-up; X/Z follow the approximate source floorplan',
      sourceHome:sourceHome,runtimeHome:runtimeStartsOnly?homeSnapshot:undefined,geometryOrigin:home.automation?'automatic-rule-model':'manual-model',excludedRegions:jsonCopy(home.exclusions || []),warnings};
    scene.userData=sourceMetadata;root.userData.meshExport=sourceMetadata;
    scene.updateMatrixWorld(true);
    const exporter=new GLTFExporter();
    const arrayBuffer=await exporter.parseAsync(scene,{binary:true,onlyVisible:false,trs:false,maxTextureSize:Infinity,includeCustomExtensions:false});
    if(!(arrayBuffer instanceof ArrayBuffer))fail('exporter did not return binary GLB');
    const document=readGlb(arrayBuffer);
    if((document.nodes || []).some(node=>node.camera!==undefined || node.extensions?.KHR_lights_punctual))fail('unexpected camera/light in binary export');
    if((document.meshes || []).some(mesh=>mesh.primitives.some(p=>p.mode!==undefined&&p.mode!==4)))fail('unexpected non-triangle primitive');
    if((document.images || []).some(image=>image.uri || image.bufferView===undefined))fail('texture image was not embedded');
    if((document.buffers || []).some(buffer=>buffer.uri))fail('external binary buffer is not permitted');
    const glbSha256=await sha256(arrayBuffer);
    const textureManifest=[...textures].map(([source,clone])=>({name:source.name || null,width:clone.image.width,height:clone.image.height,
      colorSpace:clone.colorSpace,channel:clone.channel,flipY:clone.flipY,
      sourceImageUrl:source.image?.currentSrc || source.image?.src || null,
      generatedCanvas:!!source.isCanvasTexture,repeat:clone.repeat.toArray(),
      note:'Embedded PNG may be re-encoded/flipped by GLTFExporter; this is not the original input image byte hash.'}));
    const manifest={schema:'manual-home-mesh-export-result-v1',createdUtc:new Date().toISOString(),homeId:home.id,
      sourceHomeUrl:sourceUrl,sourceHomeSha256,sourceHomeCanonicalSha256,glbSha256,glbBytes:arrayBuffer.byteLength,
      threeRevision:THREE.REVISION,exporter:'three/addons/exporters/GLTFExporter.js',
      options:{binary:true,onlyVisible:false,trs:false,maxTextureSize:'Infinity',includeCustomExtensions:false},
      sourceUnmodified:true,metricVerified:false,training:null,rendererLightsExported:false,emissiveSurfacesPreserved:true,
      rootWorldMatrix:world.toArray(),stats,glTF:{meshes:document.meshes?.length || 0,nodes:document.nodes?.length || 0,
        materials:document.materials?.length || 0,images:document.images?.length || 0,extensionsUsed:document.extensionsUsed || []},
      sourceMaterials:materials.size,sourceTextures:textures.size,textures:textureManifest,nodeMapping,
      exclusions:jsonCopy(home.exclusions || []),warnings};
    return {arrayBuffer,blob:new Blob([arrayBuffer],{type:'model/gltf-binary'}),manifest,homeJson};
  } finally {
    geometries.forEach(geometry=>geometry.dispose());materials.forEach(material=>material.dispose());textures.forEach(texture=>texture.dispose());
  }
}
