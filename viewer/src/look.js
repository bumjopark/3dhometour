import * as THREE from 'three';
import config from '../../configs/visual/look-assets.json' with {type:'json'};
import { FURNISHING_CATALOG } from './furnishing-catalog.js';
import { photographicFinishes } from './material-study.js';

export const parseLook=value=>['default','bright','bright-tex','bright-tex-ao','material-study'].includes(value)?value:'default';

// A mapped surface may contain observed pixels. Never recolour or relight it.
export function applyLookSurface(material,role,settings=config) {
  if(!material?.isMeshStandardMaterial || material.map)return false;
  const s=settings[role];if(!s)return false;
  material.color.set(s.color);material.emissive.set(s.emissive);material.emissiveIntensity=s.intensity;
  return true;
}
export function floorUV(geometry,floor,meters) {
  const p=geometry.attributes.position,uv=geometry.attributes.uv,ao=uv.clone();
  for(let i=0;i<p.count;i++) {
    uv.setXY(i,p.getX(i)/meters[0],p.getZ(i)/meters[1]);
    ao.setXY(i,(p.getX(i)-floor.minX)/(floor.maxX-floor.minX),(p.getZ(i)-floor.minZ)/(floor.maxZ-floor.minZ));
  }
  geometry.setAttribute('uv1',ao);uv.needsUpdate=true;
}
const random=seed=>()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
function canvas(w,h) {const c=document.createElement('canvas');c.width=w;c.height=h;return c;}
function woodTexture() {
  const c=canvas(...config.wood.pixels),ctx=c.getContext('2d'),im=ctx.createImageData(c.width,c.height),r=random(config.wood.seed);
  const tones=Array.from({length:config.wood.planks},()=>r()*12-6),phases=tones.map(()=>r()*12);
  for(let y=0;y<c.height;y++)for(let x=0;x<c.width;x++) {
    const plank=Math.min(tones.length-1,Math.floor(x/c.width*tones.length)),u=x/c.width*tones.length-plank;
    const shift=Math.sin(y*.018+phases[plank])*.025+Math.sin(y*.043)*.008;
    const grain=2.2*Math.sin((u+shift)*110)+1.2*Math.sin((u+shift)*291)+.7*Math.sin(u*750+y*.003);
    const seam=u<.012 || ((y+plank*113)%c.height)<1;
    const value=tones[plank]+grain+(r()-.5)*2-(seam?18:0),i=(y*c.width+x)*4;
    config.wood.base_rgb.forEach((v,k)=>im.data[i+k]=v+value);im.data[i+3]=255;
  }
  ctx.putImageData(im,0,0);const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;
  t.wrapS=t.wrapT=THREE.RepeatWrapping;t.anisotropy=4;return t;
}
function wallTexture() {
  const c=canvas(config.wall_grain.pixels,config.wall_grain.pixels),ctx=c.getContext('2d'),im=ctx.createImageData(c.width,c.height),r=random(config.wall_grain.seed);
  for(let i=0;i<im.data.length;i+=4){const v=110+r()*36;im.data[i]=im.data[i+1]=im.data[i+2]=v;im.data[i+3]=255;}
  ctx.putImageData(im,0,0);const t=new THREE.CanvasTexture(c);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(9,9);return t;
}
function contactTexture(home) {
  // A lightweight footprint illustration, not a GI or physical AO bake.
  const n=config.ao.pixels,c=canvas(n,n),ctx=c.getContext('2d'),f=home.floor,sx=n/(f.maxX-f.minX),sz=n/(f.maxZ-f.minZ);
  ctx.fillStyle='white';ctx.fillRect(0,0,n,n);ctx.fillStyle=config.ao.shade;ctx.shadowColor=config.ao.shade;ctx.shadowBlur=config.ao.blur;
  const rect=(x,z,w,d)=>ctx.fillRect((x-f.minX)*sx,(z-f.minZ)*sz,w*sx,d*sz);
  for(const w of home.walls)rect(Math.min(w.from[0],w.to[0])-w.thickness/2,Math.min(w.from[1],w.to[1])-w.thickness/2,Math.abs(w.to[0]-w.from[0])+w.thickness,Math.abs(w.to[1]-w.from[1])+w.thickness);
  for(const item of home.furnishings || []) {
    const m=FURNISHING_CATALOG[item.kind];if(!m || m.elevation>1)continue;
    ctx.save();ctx.translate((item.x-f.minX)*sx,(item.z-f.minZ)*sz);ctx.scale(sx,sz);ctx.rotate(-item.rotation);
    ctx.fillRect(-m.size[0]/2,-m.size[2]/2,m.size[0],m.size[2]);ctx.restore();
  }
  const t=new THREE.CanvasTexture(c);t.flipY=false;t.channel=1;return t;
}
function photoSignature(root) {
  const mats=new Set();root.traverse(n=>{for(const m of Array.isArray(n.material)?n.material:[n.material])if(m?.map)mats.add(m);});
  return [...mats].map(m=>({name:m.name,url:m.map.image?.currentSrc || m.map.image?.src || null,color:m.color?.getHexString(),emissive:m.emissive?.getHexString(),emissiveIntensity:m.emissiveIntensity,roughness:m.roughness,toneMapped:m.toneMapped,opacity:m.opacity,map:m.map.uuid}));
}
export function createLook({kind,home,structure,wallGroup,ceiling,interior,photos=false,outside='none',onDirty=()=>{}}) {
  if(kind==='default' || !interior)return null;
  const protectedBefore=photoSignature(structure),group=new THREE.Group();group.name='look-decorations';structure.add(group);
  const textures=[],clones=[],f=home.floor,state={kind,exposureGain:photos?1:config.exposure_gain_without_photos,photoHouse:photos,errors:[],proceduralTextures:kind!=='bright',contactShade:kind==='bright-tex-ao',photoMaterialsPreserved:true};
  // Each ceiling batch gets its own material; shared cabinet finishes stay intact.
  interior.ceilingDetails.traverse(n=>{if(n.isMesh && !n.material.map){n.material=n.material.clone();clones.push(n.material);applyLookSurface(n.material,'ceiling');}});
  const study=kind==='material-study';
  const wood=kind!=='bright' && !study && !interior.floorMaterial.map?woodTexture():null;
  if(wood) {
    textures.push(wood);interior.floorMaterial.map=wood;interior.floorMaterial.color.set('#ffffff');interior.floorMaterial.needsUpdate=true;
    floorUV(interior.floorMesh.geometry,f,config.wood.meters);interior.floorJoints && (interior.floorJoints.visible=false);
    if(interior.floorMaterial.aoMap) {const t=interior.floorMaterial.aoMap.clone();t.channel=1;textures.push(t);interior.floorMaterial.aoMap=t;}
  }
  if(kind!=='bright' && !study) {
    const t=wallTexture();textures.push(t);wallGroup.traverse(n=>{if(n.isMesh && !n.material.map){n.material.bumpMap=t;n.material.bumpScale=config.wall_grain.bump_scale;n.material.needsUpdate=true;}});
  }
  if(kind==='bright-tex-ao' && wood) {
    const t=contactTexture(home);textures.push(t);interior.floorMaterial.aoMap=t;interior.floorMaterial.aoMapIntensity=config.ao.intensity;interior.floorMaterial.needsUpdate=true;
  }
  let finish;
  if(study){const contact=contactTexture(home);textures.push(contact);state.contactShade=true;state.proceduralTextures=false;finish=photographicFinishes({home,wallGroup,interior,contact,onDirty,state,decoration:group});}
  const top=f.y+Math.max(...home.walls.map(w=>w.height));
  for(const room of (photos?[]:home.rooms).filter(r=>!/bath|balcony|utility|^ac$|entrance/.test(r.id))) {
    const [x0,z0,x1,z1]=room.bounds,{width,depth,height}=config.lamp;
    const lamp=new THREE.Mesh(new THREE.BoxGeometry(width,height,depth),new THREE.MeshBasicMaterial({color:'#fffdf5',toneMapped:false}));
    lamp.position.set((x0+x1)/2,top-.075,(z0+z1)/2);group.add(lamp);
  }
  // Global light/exposure remain identical in every house containing photo faces.
  if(!photos && outside==='none')for(const window of (home.meshInterior.fixtures || []).filter(f=>['window','living-window'].includes(f.type)).sort((a,b)=>b.size[0]*b.size[1]-a.size[0]*a.size[1]).slice(0,config.window_fill.maximum)) {
    const l=new THREE.PointLight('#fff9ef',config.window_fill.intensity,config.window_fill.distance,2);l.position.fromArray(window.position);l.position.y=Math.min(top-.3,l.position.y);group.add(l);
  }
  function sync() {applyLookSurface(ceiling.material,'ceiling');wallGroup.traverse(n=>{if(n.isMesh)applyLookSurface(n.material,'wall');});if(wood)interior.floorMaterial.color.set('#ffffff');}
  sync();
  // Filter only pre-existing mapped materials: generated wood is not a source photo.
  const after=photoSignature(structure).filter(m=>protectedBefore.some(x=>x.map===m.map));
  state.photoMaterialsPreserved=JSON.stringify(protectedBefore)===JSON.stringify(after);
  if(!state.photoMaterialsPreserved)state.errors.push('A source-photo material changed');
  return {state,sync,setMode(mode){group.visible=mode==='walk';},dispose(){finish?.dispose();group.removeFromParent();group.traverse(n=>{n.geometry?.dispose();n.material?.dispose();});textures.forEach(t=>t.dispose());clones.forEach(m=>m.dispose());}};
}
