import * as THREE from 'three';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
import {installSkyMask} from './clear-sky.js';
import windowPlane from '../../configs/visual/window-plane-study.json' with {type:'json'};
import {wallCells} from './outside-geometry.js';

export function windowPlaneSpec(win,spec) {
  if(windowPlane.preserve_anchor_within_half_window_width && spec.anchor && Math.hypot(spec.anchor[0]-win.position[0],spec.anchor[1]-win.position[2])<=win.size[0]/2)return spec;
  return {...spec,anchor:[win.position[0],win.position[2]],radius:windowPlane.distance_m,projection:windowPlane.projection,sourceUp:windowPlane.source_verticals?.[spec.url]?.up??null};
}

export function sourceVerticalRotation(up) {
  const q=new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0,1,0),new THREE.Vector3(...(up??[0,1,0])).normalize());
  return new THREE.Matrix3().setFromMatrix4(new THREE.Matrix4().makeRotationFromQuaternion(q));
}

export function photoEdgeWeight(u,v,feather=.14) {
  const x=Math.max(0,Math.min(1,Math.min(u,v,1-u,1-v)/feather));
  return x*x*(3-2*x);
}

export function exteriorWindows(home,photoHome) {
  return [...(home.meshInterior?.fixtures || []).filter(f=>['window','living-window'].includes(f.type) && !photoHome?.interiorWindowIds?.includes(f.id)),
    ...(photoHome?.additionalWindows || []),...maskedPhotoWindows(home,photoHome?.masks)];
}

// Full closed support prevents a near-window view from running off a finite
// photo card. Unobserved directions fade to the independently drawn city/sky.
export function addPhotoDome({group,window:win,home,spec,load,skyVariant='original',skyCenter}) {
  const normal=new THREE.Vector3(Math.sin(win.rotationY||0),0,Math.cos(win.rotationY||0));
  const tangent=new THREE.Vector3(Math.cos(win.rotationY||0),0,-Math.sin(win.rotationY||0));
  const anchor=new THREE.Vector3(spec.anchor?.[0] ?? win.position[0],home.floor.y+home.eyeHeight,spec.anchor?.[1] ?? win.position[2]);
  const radius=spec.radius || 36,planar=spec.projection==='fixed-window-plane';
  const material=new THREE.MeshBasicMaterial({transparent:true,depthWrite:false,side:THREE.BackSide,toneMapped:false});
  const dome=new THREE.Mesh(new THREE.SphereGeometry(radius,32,20),material);dome.position.copy(anchor);dome.renderOrder=-5;dome.visible=false;
  const sky=installSkyMask({material,spec,variant:skyVariant,load,center:skyCenter});
  material.customProgramCacheKey=()=> 'world-photo-dome-v1'+(planar?'-plane':'')+(sky?'-clear':'');
  material.onBeforeCompile=shader=>{
    if(sky){Object.assign(shader.uniforms,sky.uniforms);shader.fragmentShader=sky.declarations+'\n'+shader.fragmentShader;}
    Object.assign(shader.uniforms,{
      portalCenter:{value:new THREE.Vector3(...win.position)},portalNormal:{value:normal},portalTangent:{value:tangent},
      portalSize:{value:new THREE.Vector2(win.size[0]/2,win.size[1]/2)},photoAnchor:{value:anchor},
      photoVertical:{value:sourceVerticalRotation(planar?spec.sourceUp:null)},
      photoProjection:{value:new THREE.Vector4(spec.tanHorizontal,spec.tanVertical,spec.horizonUV ?? .5,spec.feather ?? .14)},
    });
    shader.vertexShader='varying vec3 photoWorld;\n'+shader.vertexShader.replace('#include <project_vertex>','#include <project_vertex>\nphotoWorld=(modelMatrix*vec4(transformed,1.)).xyz;');
    shader.fragmentShader='varying vec3 photoWorld;uniform vec3 portalCenter,portalNormal,portalTangent,photoAnchor;uniform vec2 portalSize;uniform vec4 photoProjection;uniform mat3 photoVertical;\n'+shader.fragmentShader;
    shader.fragmentShader=shader.fragmentShader.replace('#include <clipping_planes_fragment>',`#include <clipping_planes_fragment>
      vec3 ray=photoWorld-cameraPosition;float den=dot(ray,portalNormal);
      float crossing=dot(portalCenter-cameraPosition,portalNormal)/den;
      vec3 hit=cameraPosition+crossing*ray-portalCenter;
      if(abs(den)<.00001 || crossing<=0. || crossing>=1. || abs(dot(hit,portalTangent))>portalSize.x || abs(hit.y)>portalSize.y)discard;
      ${planar?`float planeCross=dot(photoAnchor-portalNormal*${radius.toFixed(6)}-cameraPosition,portalNormal)/den;
      if(planeCross<=0.)discard;vec3 photoPoint=cameraPosition+planeCross*ray;`:'vec3 photoPoint=photoWorld;'}
      vec3 direction=photoPoint-photoAnchor;float forward=-dot(direction,portalNormal);
      if(forward<=0.)discard;
      ${planar?'vec3 sampleDirection=photoVertical*vec3(dot(direction,portalTangent),direction.y,forward);if(sampleDirection.z<=0.)discard;':''}
      vec2 photoUv=${planar?'vec2(.5+sampleDirection.x/(sampleDirection.z*2.*photoProjection.x),photoProjection.z+sampleDirection.y/(sampleDirection.z*2.*photoProjection.y))':'vec2(.5+dot(direction,portalTangent)/(forward*2.*photoProjection.x),photoProjection.z+direction.y/(forward*2.*photoProjection.y))'};
      float edge=min(min(photoUv.x,1.-photoUv.x),min(photoUv.y,1.-photoUv.y));
      if(edge<=0.)discard;float edgeWeight=smoothstep(0.,photoProjection.w,edge);`);
    shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>','diffuseColor *= texture2D(map,photoUv); diffuseColor.a *= edgeWeight;'+(sky?'diffuseColor.rgb=mix(diffuseColor.rgb,clearSkyColour(photoWorld),texture2D(clearSkyMask,photoUv).r);':'' ));
  };
  load(new THREE.TextureLoader(),spec.url,t=>{t.colorSpace=THREE.SRGBColorSpace;material.map=t;material.needsUpdate=true;dome.visible=true;});
  group.add(dome);
  return {fixture:win.id,kind:planar?'fixed-window-plane':'closed-photo-dome',sourceVertical:planar?(spec.sourceUp??null):null,position:anchor.toArray(),radius,source:spec.source,sameUnit:spec.sameUnit,
    projectedPhotoFieldDegrees:2*Math.atan(spec.tanHorizontal)*180/Math.PI,horizonUV:spec.horizonUV,
    edgeTreatment:'transparent mask + smoothstep to city/sky',sharedSourceFixture:spec.sharedFrom || null,measuredExteriorGeometry:false};
}

// Explicit masks only: never infer an opening from an entire photo wall.
export function maskedPhotoWindows(home,masks=[]) {
  const result=[];
  for(const mask of masks) {
    const f=home.meshInterior?.fixtures?.find(f=>f.id===mask.fixture);if(!f)throw Error('Missing masked photo fixture');
    const [iw,ih]=mask.texturePixels,[x0,y0,x1,y1]=mask.rectPixels;
    const x=((x0+x1)/2/iw-.5)*f.size[0],y=(.5-(y0+y1)/2/ih)*f.size[1],a=f.rotationY||0;
    result.push({id:mask.id,type:'window',position:[f.position[0]+Math.cos(a)*x,f.position[1]+y,f.position[2]-Math.sin(a)*x],
      size:[(x1-x0)/iw*f.size[0],(y1-y0)/ih*f.size[1],.02],rotationY:a,photoMask:mask});
  }
  return result;
}

export function maskPhotoGlazing(structure,windows,home) {
  const backingIds=[...new Set(windows.map(w=>w.photoMask?.backing).filter(Boolean))];
  for(const id of backingIds) {
    const fixture=home.meshInterior.fixtures.find(f=>f.id===id),target=structure.getObjectByName(id);
    if(!fixture || !target)throw Error('Missing glazing backing');
    const [w,h,d]=fixture.size;
    const cuts=windows.filter(win=>win.photoMask?.backing===id).map(win=>{
      const m=win.photoMask,[iw,ih]=m.texturePixels,[x0,y0,x1,y1]=m.rectPixels;
      return {position:[((x0+x1)/2/iw-.5)*w,(.5-(y0+y1)/2/ih)*h,0],size:[(x1-x0)/iw*w+.07,(y1-y0)/ih*h+.07,.02]};
    });
    const parts=wallCells({from:[-w/2,0],to:[w/2,0],height:h,thickness:d},cuts,-h/2);
    target.traverse(mesh=>{if(!mesh.isMesh)return;const cells=parts.cells.map(c=>new THREE.BoxGeometry(...c.size).translate(...c.position));mesh.geometry.dispose();mesh.geometry=mergeGeometries(cells);cells.forEach(g=>g.dispose());});
  }
  for(const win of windows.filter(w=>w.photoMask)) {
    const spec=win.photoMask,target=structure.getObjectByName(spec.fixture);if(!target)throw Error('Photo mask target not rendered');
    const [iw,ih]=spec.texturePixels,[x0,y0,x1,y1]=spec.rectPixels,rect=[x0/iw,1-y1/ih,x1/iw,1-y0/ih];
    target.traverse(mesh=>{
      if(!mesh.isMesh || !mesh.material.map)return;
      const m=mesh.material,previous=m.onBeforeCompile;
      m.onBeforeCompile=shader=>{previous.call(m,shader);shader.fragmentShader=shader.fragmentShader.replace('#include <alphatest_fragment>',
        `if(vMapUv.x>${rect[0]} && vMapUv.y>${rect[1]} && vMapUv.x<${rect[2]} && vMapUv.y<${rect[3]})discard;\n#include <alphatest_fragment>`);};
      m.customProgramCacheKey=()=> 'explicit-glazing:'+windows.filter(w=>w.photoMask?.fixture===spec.fixture).map(w=>w.id).join(',');m.needsUpdate=true;
    });
  }
}
