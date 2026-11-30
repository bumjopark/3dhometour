// Read-only semantic first-screen evidence. No framebuffer pixels or runtime UUIDs.
const rounded=n=>typeof n==='number'?Math.round(n*1e6)/1e6:n;
const clean=v=>Array.isArray(v)?v.map(clean):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().filter(k=>v[k]!==undefined).map(k=>[k,clean(v[k])])):rounded(v);
const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
const jsonHash=v=>sha(new TextEncoder().encode(JSON.stringify(clean(v))));
export async function entryStateSummary(scene,snapshot,disclosure='') {
  const pending=[];const geometryCache=new Map(),textureCache=new Map();
  async function attribute(a){return a?{itemSize:a.itemSize,normalized:a.normalized,count:a.count,hash:await sha(new Uint8Array(a.array.buffer,a.array.byteOffset,a.array.byteLength))}:null;}
  async function geometry(g){if(!g)return null;if(!geometryCache.has(g))geometryCache.set(g,(async()=>jsonHash({type:g.type,index:await attribute(g.index),attributes:Object.fromEntries(await Promise.all(Object.keys(g.attributes).sort().map(async k=>[k,await attribute(g.attributes[k])]))),groups:g.groups,drawRange:{start:g.drawRange.start,count:Number.isFinite(g.drawRange.count)?g.drawRange.count:'all'}}))());return geometryCache.get(g);}
  async function texture(t){if(!textureCache.has(t))textureCache.set(t,(async()=>{
    const im=t.image;let source=null;
    if(im?.src){const u=new URL(im.src,globalThis.location?.href||'https://invalid/');source=u.origin===globalThis.location?.origin?u.pathname+u.search:im.src;if(!im.complete||!im.naturalWidth)pending.push(source);}
    else if(im?.getContext){const c=im.getContext('2d');source={canvas:await sha(c.getImageData(0,0,im.width,im.height).data),width:im.width,height:im.height};}
    else if(im?.data)source={data:await sha(new Uint8Array(im.data.buffer,im.data.byteOffset,im.data.byteLength)),width:im.width,height:im.height};
    else if(!im)pending.push('texture-without-image');else source={width:im.width,height:im.height};
    return {source,wrapS:t.wrapS,wrapT:t.wrapT,flipY:t.flipY,colorSpace:t.colorSpace,offset:t.offset?.toArray(),repeat:t.repeat?.toArray(),rotation:t.rotation};
  })());return textureCache.get(t);}
  async function material(m){if(!m)return null;const textures={};for(const k of Object.keys(m).sort())if(m[k]?.isTexture)textures[k]=await texture(m[k]);return {type:m.type,name:m.name,color:m.color?.getHexString(),emissive:m.emissive?.getHexString(),opacity:m.opacity,transparent:m.transparent,visible:m.visible,side:m.side,roughness:m.roughness,metalness:m.metalness,depthTest:m.depthTest,depthWrite:m.depthWrite,textures};}
  const nodes=[];scene.traverse(n=>nodes.push(n));
  const objects=await Promise.all(nodes.map(async n=>({name:n.name,type:n.type,visible:n.visible,matrix:n.matrixWorld.toArray(),geometry:await geometry(n.geometry),materials:await Promise.all((Array.isArray(n.material)?n.material:[n.material]).filter(Boolean).map(material)),light:n.isLight?{color:n.color.getHexString(),intensity:n.intensity}:null})));
  const v=snapshot.visualOptions||{};
  const state={home:snapshot.home,room:snapshot.room,selectedRoom:snapshot.selectedRoom,mode:snapshot.mode,position:snapshot.position,yaw:snapshot.yaw,pitch:snapshot.pitch,eyeY:snapshot.eyeY,cameraPosition:snapshot.cameraPosition,cameraQuaternion:snapshot.cameraQuaternion,cameraFov:snapshot.cameraFov,sky:v.sky,outside:v.outside,exteriorVariant:v.outsideState?.variant,disclosure,windowStarts:snapshot.windowStarts,doorwayStarts:snapshot.doorwayStarts,nearWindow:snapshot.nearWindow,photos:v.photos,lens:v.lens,look:v.look,furniture:v.furniture,wardrobe:v.wardrobe,wideView:snapshot.wideView};
  const body=clean({schema:1,state,objects});
  return {ready:!v.pending&&!pending.length,pending,object_count:objects.length,texture_count:textureCache.size,hash:await jsonHash(body),canonical:JSON.stringify(body),...body};
}
