import {t} from './tour-text.js';
import * as THREE from 'three';
import {addApartmentContext} from './apartment-context.js';
import {automaticApartmentEnabled,windowPlaneEnabled} from './exterior-defaults.js';
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { wallCells } from './outside-geometry.js';
import assets from '../../configs/visual/outside-assets.json';
import photoAssets from '../../configs/visual/exterior-photos.json';
import publishedPhotos from '../../configs/visual/exterior-published.json';
import contextAssets from '../../configs/visual/exterior-context.json';
import panoramaAssets from '../../configs/visual/exterior-panorama.json';
import {addFacadePanorama} from './exterior-panorama.js';
import layeredAssets from '../../configs/visual/exterior-layers.json';
import autoPhotoAssets from '../../configs/visual/exterior-auto-photo.json';
import {selectedPhotoRepair} from './photo-mask.js';
import {addObservedContext,contextCoversPoint} from './exterior-observed-context.js';
import {addExteriorContext} from './exterior-context.js';
import {selectExteriorVariant} from './exterior-variant.js';
import { addPhotoDome, windowPlaneSpec, exteriorWindows, maskPhotoGlazing } from './exterior-photos.js';
import {clearSkySettings,parseSky} from './clear-sky.js';
export const OUTSIDES=['none','sky','city','hdri','photo'];
export const parseOutside=v=>OUTSIDES.includes(v)?v:'none';
export function createOutside({published=publishedPhotos,kind,home,structure,wallGroup,photos='auto',exteriorVariant='published',skyVariant=parseSky(null),glare=null,photoMask=null,onDirty=()=>{}}) {
  if(kind==='none')return null;
  const group=new THREE.Group();group.name='illustrative-exterior';group.userData.exportSkip=true;structure.add(group);
  const textures=[],resources=[],state={kind,pending:0,errors:[],windows:0,wallCuts:0,photoPlates:[],matchedContext:[],anchors:[],assumedFloor:kind==='city'?'middle-floor (18m)':null};
  let disposed=false;const clearSky=skyVariant==='clear';state.skyVariant=skyVariant;
  const selected=selectExteriorVariant(exteriorVariant,published,photoAssets,contextAssets,panoramaAssets,home.id,layeredAssets,autoPhotoAssets);state.variant=selected.variant;
  const automaticPhoto=selected.variant==='auto-photo'||selected.photos.homes[home.id]?.automaticPhotoApproved===true;
  const panoramaEffects=[];
  const photoHome=photos==='auto' && ['city','photo'].includes(kind)?selected.photos.homes[home.id]:null;
  const windowPlaneStudy=exteriorVariant==='window-plane-study'&&!!home.automation&&photoHome?.automaticPhotoApproved;
  if(windowPlaneStudy)state.variant='window-plane-study';
  const contextHome=photoHome && selected.contexts?.homes[home.id];
  const apartmentStudy=automaticApartmentEnabled(home,exteriorVariant,photoHome);
  state.illustrativeContext=apartmentStudy?'apartment-study':'legacy';
  state.correctedPhotoWindows=[];
  const windows=exteriorWindows(home,photoHome);state.windows=windows.length;
  for(const w of photoHome?.additionalWindows || []) {
    // An open balcony can define a view boundary without inventing glazing.
    if(w.frame===false)continue;
    const frame=new THREE.Group();frame.position.fromArray(w.position);frame.rotation.y=w.rotationY || 0;
    const material=new THREE.MeshStandardMaterial({color:'#d5d4ca',roughness:.7}),[width,height,depth]=w.size,t=.045;
    for(const side of [-1,1]) {
      const vertical=new THREE.Mesh(new THREE.BoxGeometry(t,height,depth),material);vertical.position.x=side*(width-t)/2;frame.add(vertical);
      const horizontal=new THREE.Mesh(new THREE.BoxGeometry(width,t,depth),material);horizontal.position.y=side*(height-t)/2;frame.add(horizontal);
    }
    for(const fraction of [-1/6,1/6]){const bar=new THREE.Mesh(new THREE.BoxGeometry(t,height,depth),material);bar.position.x=width*fraction;frame.add(bar);}
    group.add(frame);
  }
  if(photoHome){maskPhotoGlazing(structure,windows,home);state.assumedFloor='approximate '+photoHome.groundBelowFloor+'m, not measured';state.disclosure=t('outsideMixed');if(Object.values(photoHome.photos).some(p=>p.sameUnit===false))state.disclosure+=t('outsideOther');}
  if(photoHome && Object.values(photoHome.photos).some(p=>p.sharedFrom))state.disclosure+=t('outsideShared');
  for(let i=0;i<home.walls.length;i++) {
    const parts=wallCells(home.walls[i],windows,home.floor.y,assets.wallTolerance);if(!parts)continue;
    const cells=parts.cells.map(c=>new THREE.BoxGeometry(...c.size).translate(...c.position));
    const geo=mergeGeometries(cells);cells.forEach(g=>g.dispose());const mesh=wallGroup.children[i];mesh.geometry.dispose();mesh.geometry=geo;state.wallCuts++;
  }
  const glass=[];
  structure.traverse(n=>{if(n.isMesh && ['living-window-glass','kitchen-window-glass'].includes(n.material?.name))glass.push(n.material);});
  function sync(){for(const m of new Set(glass)){m.color.set('#c6e2ea');m.transparent=true;m.opacity=.11;m.depthWrite=false;m.emissive.set(0);m.emissiveIntensity=0;
    // Query-only ablation: preserve photo projection and fill masks exactly.
    if(glare==='no-environment')m.envMapIntensity=0;
    if(glare==='no-glass')m.opacity=0;
    m.needsUpdate=true;}}
  sync();
  const f=home.floor,cx=(f.minX+f.maxX)/2,cz=(f.minZ+f.maxZ)/2;
  // Fixed sphere, never parented to the camera; far smaller than the far clip.
  const sky=new THREE.Mesh(new THREE.SphereGeometry(apartmentStudy?680:75,32,16),new THREE.ShaderMaterial({side:THREE.BackSide,depthWrite:false,
    uniforms:{top:{value:new THREE.Color(clearSky?clearSkySettings.top:(photoHome?.skyTop || '#8ebcdd'))},horizon:{value:new THREE.Color(clearSky?clearSkySettings.horizon:(photoHome?.skyHorizon || '#f3f1e4'))}},
    vertexShader:'varying vec3 local;void main(){local=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:'varying vec3 local;uniform vec3 top,horizon;void main(){float h=smoothstep(-.08,.65,normalize(local).y);gl_FragColor=vec4(mix(horizon,top,h),1.);#include <tonemapping_fragment>\n#include <colorspace_fragment>}',toneMapped:!clearSky}));
  // GLSL preprocessor directives must begin their own line.
  sky.material.fragmentShader=sky.material.fragmentShader.replace(';#include',';\n#include');
  sky.position.set(cx,f.y+1.5,cz);group.add(sky);
  if(photoHome||apartmentStudy)sky.renderOrder=-100;
  const light=new THREE.HemisphereLight('#e5f4ff','#b8b4a0',.3);group.add(light);
  const fillWindows=exteriorWindows(home,{masks:photoHome?.masks});
  for(const w of fillWindows.sort((a,b)=>b.size[0]*b.size[1]-a.size[0]*a.size[1]).slice(0,assets.windowFillMax)) {
    const normal=new THREE.Vector3(Math.sin(w.rotationY||0),0,Math.cos(w.rotationY||0));
    const fill=new THREE.PointLight('#e7f4ff',.7,4,1.5);fill.position.fromArray(w.position).addScaledVector(normal,.45);group.add(fill);
  }
  function loaded(loader,url,apply) {
    state.pending++;const t=loader.load(url,tex=>{state.pending--;if(disposed){tex.dispose();return;}apply(tex);onDirty();},undefined,e=>{state.pending--;state.errors.push('Exterior texture failed: '+url);onDirty();});textures.push(t);return t;
  }
  if(kind==='hdri' && !clearSky) {
    loaded(new RGBELoader(),assets.panorama.url,t=>{sky.material.dispose();sky.material=new THREE.MeshBasicMaterial({map:t,side:THREE.BackSide,depthWrite:false});sky.rotation.y=assets.panorama.yaw;});
  }
  if(apartmentStudy&&(kind==='city'||photoHome)){
    const variant=state.variant,start=group.children.length;addApartmentContext({group,home,textures,state});
    // Mixed homes keep their approved photo state; only the example backdrop changes.
    if(photoHome){
      state.variant=variant;
      for(const mesh of group.children.slice(start))if(mesh.isMesh){mesh.material.depthWrite=false;mesh.renderOrder=-90;}
    }
  }
  if((kind==='city' || photoHome)&&!apartmentStudy) {
    const city=photoHome&&!automaticPhoto?{...assets.city,...selected.photos.city,...photoHome.city}:assets.city;
    let seed=city.seed;const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
    const parts=[],bottom=f.y-(photoHome?.groundBelowFloor ?? city.groundBelowFloor);
    for(let i=0;i<(contextHome?.replaceGenericCity?0:city.blocks);i++) {
      const theta=i/city.blocks*Math.PI*2,radius=city.radius+random()*8,w=city.widthMin+random()*(city.widthMax-city.widthMin),d=5+random()*5,h=city.heightMin+random()*(city.heightMax-city.heightMin);
      const x=cx+Math.sin(theta)*radius,z=cz+Math.cos(theta)*radius;
      if(Object.values(photoHome?.facades || {}).some(spec=>contextCoversPoint(spec,x,z)))continue;
      const g=new THREE.BoxGeometry(w,h,d).translate(x,bottom+h/2,z);parts.push(g);
      state.anchors.push([x,bottom,z]);
    }
    const canvas=document.createElement('canvas');canvas.width=photoHome&&!automaticPhoto?128:64;canvas.height=photoHome&&!automaticPhoto?256:128;const ctx=canvas.getContext('2d');ctx.fillStyle=city.wallColor || '#d6d5cc';ctx.fillRect(0,0,canvas.width,canvas.height);
    for(let y=5;y<canvas.height;y+=12)for(let x=5;x<canvas.width;x+=13){ctx.fillStyle=city.windowColor || '#91a5af';ctx.fillRect(x,y,6,7);ctx.fillStyle=city.bandColor || '#ededdf';ctx.fillRect(x-1,y+7,8,1);}
    const tex=new THREE.CanvasTexture(canvas);tex.colorSpace=THREE.SRGBColorSpace;textures.push(tex);
    const blocks=parts.length?new THREE.Mesh(mergeGeometries(parts),new THREE.MeshStandardMaterial({map:tex,color:'#faf9ed',roughness:1,depthWrite:!photoHome})):null;parts.forEach(g=>g.dispose());if(blocks)group.add(blocks);
    const lawn=new THREE.Mesh(new THREE.CircleGeometry(70,48),new THREE.MeshBasicMaterial({color:photoHome?.groundColor || '#aab5a0',depthWrite:!photoHome}));lawn.rotation.x=-Math.PI/2;lawn.position.set(cx,bottom,cz);group.add(lawn);
    if(photoHome){lawn.renderOrder=-91;if(blocks)blocks.renderOrder=-90;}
  }
  if(photoHome)for(const w of windows){
    const spec=photoHome.photos[w.id],profile=contextHome?.windows[w.id];
    if(profile)state.matchedContext.push(addExteriorContext({group,home,window:w,projection:spec || profile.projection,profile,groundBelowFloor:photoHome.groundBelowFloor,textures,load:loaded}));
    if(spec){
      const correct=windowPlaneEnabled(home,exteriorVariant,photoHome,w.id);
      if(correct)state.correctedPhotoWindows.push(w.id);
      const projected=correct?windowPlaneSpec(w,spec):spec;
      // Apply the observed-pixel asset after calibration lookup. Camera, source
      // verticals, projection, sky mask and every default URL remain unchanged.
      const repaired=selectedPhotoRepair(home,w.id,spec.url,photoMask);
      if(repaired)(state.photoMaskRepairs??=[]).push({window:w.id,source:spec.url,asset:repaired.url});
      state.photoPlates.push(addPhotoDome({group,window:w,home,spec:repaired?{...projected,url:repaired.url}:projected,skyVariant,skyCenter:sky.position,load:loaded}));
    }
  }
  if(state.matchedContext.length)state.disclosure+=t('outsideBuildings');
  if(state.matchedContext.length)state.disclosure+=t('outsideEdges');
  if(photoHome?.facades){
    state.facades=[];
    for(const [face,spec] of Object.entries(photoHome.facades)){
      if(spec.status!=='candidate'||!spec.url)continue;
      state.observedContextBlocks=(state.observedContextBlocks || 0)+addObservedContext({group,home,spec,textures,state});
      const effect=addFacadePanorama({group,home,windows:windows.filter(w=>spec.windows.includes(w.id)),spec,skyVariant,skyCenter:sky.position,load:loaded,onDirty});
      panoramaEffects.push(effect);state.facades.push({id:face,...effect.state});
    }
    state.disclosure=state.facades.length?t('outsidePanorama'):t('outsideMissing');
    if(Object.values(photoHome.facades).some(s=>s.sameUnit===false))state.disclosure+=t('outsideOther');
    if(Object.values(photoHome.facades).some(s=>s.sameUnit==='unknown'))state.disclosure+=t('outsideUnitUnknown');
    if(Object.values(photoHome.facades).some(s=>s.colourFieldUrl||s.layers?.some(l=>l.colourFieldUrl)))state.disclosure+=t('outsideGradient');
    if(state.observedContextBlocks)state.disclosure+=t('outsideGrid');
    if(selected.variant==='promoted-facades')state.disclosure+=t('outsideApproved');
    else if(selected.variant==='depth-layers')state.disclosure+=selected.promoted
      ?t('outsideDepth')
      :t('outsideTrial');
    else state.disclosure+=t('outsideReview');
  }
  if(kind==='photo' && !photoHome)for(const w of windows) {
    const spec=assets.photos[home.id]?.[w.id];if(!spec)continue;
    const normal=new THREE.Vector3(Math.sin(w.rotationY||0),0,Math.cos(w.rotationY||0));
    const plate=new THREE.Mesh(new THREE.PlaneGeometry(spec.width,spec.height),new THREE.MeshBasicMaterial({color:'white',side:THREE.DoubleSide,toneMapped:false}));
    plate.position.fromArray(w.position).addScaledVector(normal,-spec.depth);plate.rotation.y=w.rotationY||0;plate.position.y+=spec.verticalOffset||0;
    // A window is a visibility portal. This prevents large fixed photo plates
    // overlapping through a neighbouring window without moving any geometry.
    plate.material.customProgramCacheKey=()=> 'fixed-window-photo-portal';
    plate.material.onBeforeCompile=shader=>{
      shader.uniforms.portalCenter={value:new THREE.Vector3(...w.position)};shader.uniforms.portalNormal={value:normal};
      shader.uniforms.portalTangent={value:new THREE.Vector3(Math.cos(w.rotationY||0),0,-Math.sin(w.rotationY||0))};shader.uniforms.portalSize={value:new THREE.Vector2(w.size[0]/2,w.size[1]/2)};
      shader.vertexShader='varying vec3 exteriorWorld;\n'+shader.vertexShader.replace('#include <project_vertex>','#include <project_vertex>\nexteriorWorld=(modelMatrix*vec4(transformed,1.)).xyz;');
      shader.fragmentShader='varying vec3 exteriorWorld;uniform vec3 portalCenter,portalNormal,portalTangent;uniform vec2 portalSize;\n'+shader.fragmentShader.replace('#include <clipping_planes_fragment>',`#include <clipping_planes_fragment>
        vec3 ray=exteriorWorld-cameraPosition;float den=dot(ray,portalNormal);
        float t=dot(portalCenter-cameraPosition,portalNormal)/den;
        vec3 hit=cameraPosition+t*ray-portalCenter;
        if(abs(den)<.0001 || t<=0. || t>=1. || abs(dot(hit,portalTangent))>portalSize.x || abs(hit.y)>portalSize.y)discard;`);
    };

    loaded(new THREE.TextureLoader(),spec.url,t=>{t.colorSpace=THREE.SRGBColorSpace;plate.material.map=t;plate.material.needsUpdate=true;});group.add(plate);
    state.photoPlates.push({fixture:w.id,position:plate.position.toArray(),source:spec.source,assumedDepth:spec.depth});
  }
  let sourceNote;
  if(selected.variant==='auto-photo')state.disclosure=t('outsideAutoTrial');
  else if(photoHome?.automaticPhotoApproved&&photoHome.approvalMode==='automatic-rule'){
    // WO-159: chosen by the automatic rule with no person in the loop; the photo names its own source.
    state.disclosure=t('outsideAuto');
    const photo = Object.values(photoHome.photos ?? {}).find(p => !p.comparisonOnly);
    if (photo?.disclosure) {
      sourceNote = {start:state.disclosure.length + 1, text:photo.disclosure};
      state.disclosure += ' ' + photo.disclosure + '.';
    }
  }
  else if(photoHome?.automaticPhotoApproved){
    state.disclosure=t('outsideLimited');
    // A photo from another unit of the same complex is named as such (WO-152).
    if(Object.values(photoHome.photos??{}).some(p=>p.sameUnit===false&&!p.comparisonOnly))state.disclosure+=t('outsideLiving');
  }
  if(clearSky)state.disclosure=(state.disclosure || t('outsideScenery'))+' '+t('clearSky');
  state.anchors.unshift(sky.position.toArray());
  return {group,state,sourceNote,snapshot(){group.updateMatrixWorld(true);return {...structuredClone(state),worldPositions:group.children.filter(n=>n.isMesh).map(n=>n.getWorldPosition(new THREE.Vector3()).toArray())};},sync,
    setDiagnostic(mode){if(!['full','alpha','fallback'].includes(mode))throw Error('Unknown exterior diagnostic');for(const effect of panoramaEffects)effect.setDiagnostic(mode);for(const m of new Set(glass))m.visible=mode!=='alpha';state.diagnostic=mode;onDirty();},
    setMode(mode){group.visible=mode==='walk';},dispose(){disposed=true;textures.forEach(t=>t.dispose());group.traverse(n=>{n.geometry?.dispose();n.material?.dispose();});group.removeFromParent();}};
}
