import * as THREE from 'three';

// Estimates of resident image storage, not a vendor GPU-memory counter.
// Keep scene images separate from large lens/MSAA render targets.
export function textureBytes(texture) {
  const images=Array.isArray(texture.image)?texture.image:[texture.image];
  if(!images[0])return 0;
  if(texture.isCompressedTexture)return (texture.mipmaps??[]).reduce((n,m)=>n+(m.data?.byteLength??0),0);
  const channels=texture.format===THREE.RedFormat?1:texture.format===THREE.RGFormat?2:texture.format===THREE.RGBFormat?3:4;
  const bytes=texture.type===THREE.FloatType||texture.type===THREE.UnsignedIntType?4:texture.type===THREE.HalfFloatType||texture.type===THREE.UnsignedShortType?2:1;
  return images.reduce((total,image)=>{
    let w=image.width??image.videoWidth??0,h=image.height??image.videoHeight??0;
    const depth=image.depth??1;let pixels=w*h;
    if(texture.generateMipmaps)while(w>1||h>1){w=Math.max(1,Math.floor(w/2));h=Math.max(1,Math.floor(h/2));pixels+=w*h;}
    return total+pixels*depth*channels*bytes;
  },0);
}

export function sceneTextureMemory(scene,renderer) {
  if(!scene||!renderer)return null;
  const textures=new Set(),resident=new Map();
  const add=value=>{if(value?.isTexture)textures.add(value);};
  add(scene?.environment);add(scene?.background);
  scene?.traverse(node=>{
    for(const material of Array.isArray(node.material)?node.material:[node.material])if(material){
      for(const value of Object.values(material))add(value);
      for(const uniform of Object.values(material.uniforms??{}))add(uniform.value);
    }
  });
  for(const texture of textures){
    const gpu=renderer.properties.get(texture).__webglTexture;
    if(gpu&&!resident.has(gpu))resident.set(gpu,{bytes:textureBytes(texture),environment:texture===scene.environment});
  }
  const values=[...resident.values()];
  return {method:'Resident referenced WebGL images: dimensions × channels × component bytes, full generated mip chain; shared WebGL handles deduplicated. Driver overhead excluded.',
    sceneImageBytes:values.reduce((n,t)=>n+t.bytes,0),environmentBytes:values.filter(t=>t.environment).reduce((n,t)=>n+t.bytes,0),
    sceneImageCount:values.length,rendererTextureCount:renderer.info.memory.textures};
}

export function lensTargetMemory(state) {
  if(!state)return {estimatedBytes:0,method:'No lens render target'};
  if(state.sourceMode==='legacy')return {estimatedBytes:null,method:'Legacy framebuffer copy not measured'};
  // RGBA8 resolve image + multisample colour/depth renderbuffers (24/32bit
  // depth conservatively counted as32). No claim about driver padding.
  const pixels=(state.width??0)*(state.height??0),samples=Math.max(1,state.samples??1);
  return {estimatedBytes:pixels*(4+samples*8),width:state.width,height:state.height,samples,
    method:'RGBA8 resolve image + MSAA RGBA8 and32bit depth estimate; separate from scene-image budget'};
}
