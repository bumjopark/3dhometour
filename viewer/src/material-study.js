import * as THREE from 'three';
import config from '../../configs/visual/material-study.json' with {type:'json'};
import { FURNISHING_CATALOG } from './furnishing-catalog.js';

// The comparison must include detailed furniture, including slow static CPU captures.
export const detailedStudyFurniture=(look,rendering)=>look==='material-study'&&(!rendering.software||config.software_furniture_details);

export function wallFinishRole(point,normal,baths) {
  const x=point.x+normal.x*.2,z=point.z+normal.z*.2;
  return Math.abs(normal.y)<.1&&baths.some(r=>x>=r.bounds[0]&&x<=r.bounds[2]&&z>=r.bounds[1]&&z<=r.bounds[3])?'tile':'wall';
}

// Triplanar-sized box UVs, fixed in world space. Geometry never moves with the eye.
export function metricUV(mesh,meters,floor=null) {
  mesh.updateWorldMatrix(true,false);
  const g=mesh.geometry,p=g.attributes.position,n=g.attributes.normal;
  const uv=new Float32Array(p.count*2),ao=new Float32Array(p.count*2),v=new THREE.Vector3(),normal=new THREE.Vector3();
  const matrix=new THREE.Matrix3().getNormalMatrix(mesh.matrixWorld);
  for(let i=0;i<p.count;i++) {
    v.fromBufferAttribute(p,i).applyMatrix4(mesh.matrixWorld);
    normal.fromBufferAttribute(n,i).applyMatrix3(matrix);
    const [x,y,z]=[Math.abs(normal.x),Math.abs(normal.y),Math.abs(normal.z)];
    uv[2*i]=(y>=x&&y>=z?v.x:x>=z?v.z:v.x)/meters;
    uv[2*i+1]=(y>=x&&y>=z?v.z:v.y)/meters;
    if(floor){ao[2*i]=(v.x-floor.minX)/(floor.maxX-floor.minX);ao[2*i+1]=(v.z-floor.minZ)/(floor.maxZ-floor.minZ);}
  }
  g.setAttribute('uv',new THREE.BufferAttribute(uv,2));
  if(floor)g.setAttribute('uv1',new THREE.BufferAttribute(ao,2));
}

export function photographicFinishes({home,wallGroup,interior,contact,onDirty,state,decoration}) {
  const loader=new THREE.TextureLoader(),textures=[],materials=[],cache=new Map();let disposed=false;
  state.pending=0;state.photographicTextures=true;
  function maps(role) {
    const asset=config[role].asset;
    if(cache.has(asset))return cache.get(asset);
    const result={};
    for(const [suffix,slot] of [['color','map'],['normal','normalMap'],['roughness','roughnessMap']]) {
      state.pending++;
      const t=loader.load('/visual/materials/'+(config.texture_directory?config.texture_directory+'/':'')+config[role].asset+'-'+suffix+'.webp',()=>{state.pending--;if(!disposed)onDirty();},undefined,()=>{state.pending--;state.errors.push('Material unavailable: '+role+'/'+suffix);if(!disposed)onDirty();});
      t.wrapS=t.wrapT=THREE.RepeatWrapping;t.anisotropy=4;
      if(slot==='map')t.colorSpace=THREE.SRGBColorSpace;
      textures.push(t);result[slot]=t;
    }
    cache.set(asset,result);return result;
  }
  function apply(mesh,role,isFloor=false) {
    // Never replace an observed map, including imported walls and floor photos.
    if(!mesh.isMesh || !mesh.material?.isMeshStandardMaterial || mesh.material.map)return;
    const mat=mesh.material.clone();materials.push(mat);mesh.material=mat;
    Object.assign(mat,maps(role));mat.color.set('#ffffff');mat.emissive.set('#000000');
    mat.normalScale.setScalar(config[role].normalScale);mat.roughness=config[role].roughness;
    if(config[role].colorStrength!==undefined) {
      const strength=config[role].colorStrength;
      const base=config[role].baseLinear??[.94,.93,.90];
      mat.userData.exportColorMix={strength,baseLinear:base,role};
      // Pale painted finish: retain scanned microvariation while suppressing
      // large weathering stains. This is a declared material colour operation.
      mat.onBeforeCompile=shader=>{shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>','#include <map_fragment>\n diffuseColor.rgb = mix(vec3('+base.map(n=>n.toFixed(4)).join(',')+'), diffuseColor.rgb, '+strength.toFixed(4)+');');};
      mat.customProgramCacheKey=()=>`material-study-${role}-${strength}-${base.join(',')}`;
    }
    metricUV(mesh,config[role].meters,isFloor?home.floor:null);
    if(isFloor){mat.aoMap=contact;mat.aoMapIntensity=.65;}
    mat.needsUpdate=true;
  }
  apply(interior.floorMesh,'wood',true);interior.floorMaterial=interior.floorMesh.material;
  if(interior.floorJoints)interior.floorJoints.visible=false;
  const baths=home.rooms.filter(r=>r.autoKind==='bath'||/^bath/.test(r.id));
  for(const room of baths) {
    if(home.meshInterior.surfaces?.roomFloors?.some(r=>r.roomId===room.id))continue;
    // Clip the finish to the house outline, including any concave exterior.
    const f=home.floor,underlap=Math.max(0,...home.walls.map(w=>w.thickness))*(config.tile.wallUnderlapFraction??0);
    const b=room.bounds.map((v,i)=>v+(i<2?-underlap:underlap));
    let poly=f.footprint??[[f.minX,f.minZ],[f.maxX,f.minZ],[f.maxX,f.maxZ],[f.minX,f.maxZ]];
    for(const [axis,edge,sign] of [[0,b[0],1],[0,b[2],-1],[1,b[1],1],[1,b[3],-1]]) {
      const out=[];for(let i=0;i<poly.length;i++){const a=poly[i],c=poly[(i+1)%poly.length],va=(a[axis]-edge)*sign,vc=(c[axis]-edge)*sign;
        if(va>=0)out.push(a);if((va>=0)!==(vc>=0)){const t=va/(va-vc);out.push([a[0]+t*(c[0]-a[0]),a[1]+t*(c[1]-a[1])]);}}
      poly=out;
    }
    if(poly.length<3)continue;
    const shape=new THREE.Shape();poly.forEach(([x,z],i)=>i?shape.lineTo(x,-z):shape.moveTo(x,-z));shape.closePath();
    const mesh=new THREE.Mesh(new THREE.ShapeGeometry(shape),new THREE.MeshStandardMaterial());materials.push(mesh.material);
    mesh.rotation.x=-Math.PI/2;mesh.position.y=home.floor.y+.042;decoration.add(mesh);apply(mesh,'tile',true);
  }
  wallGroup.traverse(mesh=>{
    if(!mesh.isMesh||mesh.material.map)return;
    const g=mesh.geometry,base=mesh.material;
    if(!g.index||g.groups.length!==6){apply(mesh,'wall');return;}
    mesh.updateWorldMatrix(true,false);
    const roles=g.groups.map(group=>{
      const ids=[...new Set(Array.from({length:group.count},(_,k)=>g.index.getX(group.start+k)))];
      const p=new THREE.Vector3();for(const i of ids)p.add(new THREE.Vector3().fromBufferAttribute(g.attributes.position,i));p.divideScalar(ids.length).applyMatrix4(mesh.matrixWorld);
      const n=new THREE.Vector3().fromBufferAttribute(g.attributes.normal,ids[0]);
      return wallFinishRole(p,n,baths);
    });
    if(new Set(roles).size===1){apply(mesh,roles[0]);return;}
    const mats={};for(const role of new Set(roles)){mesh.material=base;apply(mesh,role);mats[role]=mesh.material;}
    metricUV(mesh,1);const uv=g.attributes.uv;
    g.groups.forEach((group,i)=>{for(const index of new Set(Array.from({length:group.count},(_,k)=>g.index.getX(group.start+k))))uv.setXY(index,uv.getX(index)/config[roles[i]].meters,uv.getY(index)/config[roles[i]].meters);});
    uv.needsUpdate=true;mesh.material=roles.map(role=>mats[role]);
  });
  interior.group.traverse(mesh=>{
    if(mesh.material?.userData.lookRole)apply(mesh,mesh.material.userData.lookRole,mesh.material.userData.lookFloor);
  });
  // Example counter finishes stay inside the existing collision footprint.
  // Frames around sink/hob openings preserve the visible basin and burners.
  for(const item of home.furnishings??[]) {
    if(!['countertop','sink-unit','cooktop-unit'].includes(item.kind))continue;
    const {size:[w,h,d],elevation=0}=FURNISHING_CATALOG[item.kind];
    const group=new THREE.Group();group.position.set(item.x,home.floor.y+.04,item.z);group.rotation.y=item.rotation;decoration.add(group);
    const strips=item.kind==='countertop'?[[w,d,0,0]]:[[w,.045,0,-d/2+.0225],[w,.045,0,d/2-.0225],[.045,d-.09,-w/2+.0225,0],[.045,d-.09,w/2-.0225,0]];
    for(const [width,depth,x,z] of strips) {
      const mesh=new THREE.Mesh(new THREE.BoxGeometry(width,.004,depth),new THREE.MeshStandardMaterial());
      materials.push(mesh.material);mesh.position.set(x,elevation+h+.003,z);group.add(mesh);apply(mesh,'counter');
    }
    const nx=Math.sin(item.rotation),nz=Math.cos(item.rotation),bx=item.x-nx*d/2,bz=item.z-nz*d/2;
    const backed=home.walls.some(wall=>{
      const dx=wall.to[0]-wall.from[0],dz=wall.to[1]-wall.from[1],len=Math.hypot(dx,dz),tx=dx/len,tz=dz/len;
      if(Math.abs(nx*tx+nz*tz)>1e-6)return false;
      const along=(item.x-wall.from[0])*tx+(item.z-wall.from[1])*tz,gap=(bx-wall.from[0])*nx+(bz-wall.from[1])*nz-wall.thickness/2;
      return along>=w/2&&along<=len-w/2&&gap>=-.001&&gap<=.12;
    });
    const windowBehind=(home.meshInterior.fixtures??[]).some(f=>f.type.includes('window')&&Math.hypot(f.position[0]-bx,f.position[2]-bz)<w/2+f.size[0]/2&&f.position[1]-f.size[1]/2<elevation+h+.45);
    if(backed&&!windowBehind){const panel=new THREE.Mesh(new THREE.BoxGeometry(w,.45,.008),new THREE.MeshStandardMaterial());materials.push(panel.material);panel.position.set(0,elevation+h+.23,-d/2+.004);group.add(panel);apply(panel,'tile');}
  }
  return {dispose(){disposed=true;textures.forEach(t=>t.dispose());materials.forEach(m=>m.dispose());}};
}
