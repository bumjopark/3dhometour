import {t, tourLang, applyTourText, markHomeText} from './tour-text.js';
import {roomNameNode} from './room-names.js';
import {entryStateSummary} from './entry-state.js';
import * as THREE from 'three';
import {sceneTextureMemory,lensTargetMemory} from './render-resources.js';
import {installTouchWalk} from './touch-walk.js';
import {installMobileTour} from './mobile-tour.js';
import {selectCatalogHome} from './catalog-selection.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { canOccupy, moveWithCollisions, roomAt } from './navigation.js';
import { validateHome } from './validate-home.js';
import { photoCoverageAt } from './photo-coverage.js';
import { createMeshInterior } from './mesh-interior.js';
import { exportMeshScene } from './export-mesh-scene.js';
import { loadBakedMesh } from './baked-mesh.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { createHybridInterior } from './hybrid-interior.js';
import { createRoomVideoDialog } from './room-video.js';
import { horizontalFov } from './viewer-projection.js';
import { tourFov, roomView, overviewView } from './viewpoints.js';
import { walkStart } from './walk-start.js';
import {windowScreenProjection,glazingScreenProjections,windowOccluderProjections} from './window-projection.js';
import { applyWindowStarts, applyNearWindowPose } from './window-start.js';
import {applyApprovedDoorwayStarts} from './approved-starts.js';
import {visibleRoomFloor} from './floor-visibility.js';
import { detailedStudyFurniture } from './material-study.js';
import { createFurnishings } from './furnishings.js';
import { parseFurniture } from './cc0-furnishings.js';
const furnitureVariant=parseFurniture(new URLSearchParams(location.search).get('furniture'));
import { selectLens, lensFov, curvedLens, lensCrop } from './lens.js';
import { createLensEffect } from './lens-effect.js';
import lensRendering from '../../configs/visual/lens-rendering.json';
import { createOutside, parseOutside } from './outside.js';
import { createLook, parseLook } from './look.js';
import visualDefaults from '../../configs/visual/defaults.json';
import {parseExteriorVariant} from './exterior-variant.js';
import {parseSky} from './clear-sky.js';
const visualQuery=new URLSearchParams(location.search);
let skyVariant=parseSky(visualQuery.get('sky'));
// WO-157: the build replay is offered only on the comparison URL (?replay=1).
const replayRequested=visualQuery.get('replay')==='1';
let frameHook=null, activeReplay=null;
let exteriorVariant=visualQuery.has('exterior')?parseExteriorVariant(visualQuery.get('exterior')):'auto';
import wardrobeConfig from '../../configs/visual/wardrobe.json';
// Preserve the documented three-parameter previous preset after adding new
// defaults. Explicit furniture/photo choices still take precedence.
const previousAppearance=visualQuery.get('look')==='default' && visualQuery.get('outside')==='none' && visualQuery.get('lens')==='default';
const wardrobeStyle=visualQuery.get('wardrobe')==='simple' || (!visualQuery.has('wardrobe') && previousAppearance)?'simple':wardrobeConfig.default_style;
const look=parseLook(visualQuery.get('look') ?? visualDefaults.look);
let lookEffect;
const outside=parseOutside(visualQuery.get('outside') ?? visualDefaults.outside);
const photos=['legacy','none'].includes(visualQuery.get('photos'))?visualQuery.get('photos'):!visualQuery.has('photos') && previousAppearance?'legacy':'auto';
let outsideEffect;
let requestedLens = selectLens(visualQuery.get('lens'),1,lensRendering.auto_aspect_threshold);
// Only the weak Panini option is under WO-30 native-screen verification.
let lensUnavailable = curvedLens(requestedLens) && !lensRendering.enabled_curved.includes(requestedLens);
let lens = lensUnavailable ? 'default' : requestedLens;
let lensEffect;
const selectedFov=(aspect,wide,nominal)=>!visualQuery.has('lens') && wide ? 70 : lensFov(lens,aspect,tourFov(aspect,wide,nominal));

const $ = (id) => document.getElementById(id);
applyTourText();
const lang = tourLang();
const viewport = $('viewport');
const STRUCTURE_EXPOSURE = 0.9;
const PHOTO_EXPOSURE = 1.35;
let renderer, scene, camera, controls, home, structure, ceiling, wallGroup, marker, ground, grid;
let meshInterior, interiorEnvironment, bakedInterior, hybridInterior, furnishings;
let furnishingsVisible=true, unfurnishedHome, furnishingFinishes=[];
const navigationHome=()=>furnishingsVisible?home:unfurnishedHome;
const appearanceHome=value=>value.bakedMesh?.sourceHomeId?{...value,id:value.bakedMesh.sourceHomeId}:value;
const hasPhotos=()=>!!home?.splat || (home?.meshInterior?.fixtures || []).some(f=>f.material?.textureUrl || Object.values(f.faces || {}).some(v=>v.textureUrl));
function structureViewLabel() {
  if(furnishings?.group.children.length && furnishingsVisible)return mode==='overview'?t('furnishedOverview'):t('furnishedWalk');
  return meshInterior ? (hasPhotos()?t('videoModel'):t('planModel'))+(mode==='overview'?t('hiddenCeiling'):t('estimatedDimensions')) : mode==='overview'?t('structureOverview'):t('structureWalk');
}
function updateFurnishings() {
  if(furnishings)furnishings.group.visible=furnishingsVisible;
  for(const f of furnishingFinishes) {f.material.color.copy(furnishingsVisible?f.color:f.original);if(f.material.emissive)f.material.emissive.copy(furnishingsVisible?f.emissive:f.originalEmissive);}
  if(home?.furnishings?.length)$('disclosure').textContent=furnishingsVisible?(home.automation?.status==='needs_review'?t('autoFurniture'):t('exampleFurniture')):t('hiddenFurniture');
  outsideEffect?.sync();
  const disclosure = $('disclosure');
  const outsideText = outsideEffect?.state.disclosure;
  if (outsideText) {
    const note = outsideEffect.sourceNote;
    if (note && lang === 'en') {
      const source = markHomeText(document.createElement('span'));
      source.textContent = note.text;
      disclosure.append(' ' + outsideText.slice(0, note.start), source, outsideText.slice(note.start + note.text.length));
    } else disclosure.append(' ' + outsideText);
  }
  if(home?.bakedMesh?.sourceHomeId)disclosure.append(t('bakedLight'));
  lookEffect?.sync();
  requestShadowRefresh();requestRender(2);
}
let mode = 'overview', yaw = 0, pitch = 0, position = { x: 3, z: 6.8 };
let splatMesh, spark, splatLoading = false, loadSequence = 0, labels = [], homeReady = false;
const keys = new Set();
const coarsePointer=matchMedia('(pointer: coarse)');
const touchWalk=installTouchWalk({viewport,pad:$('touch-pad'),isWalking:()=>mode==='walk',
  isBlocked:()=>roomVideoDialog.open || $('evidence-dialog').open || mobileTour.isOpen(),
  rotate:(dx,dy)=>{yaw-=dx*.0025;pitch=Math.max(-1.35,Math.min(1.35,pitch-dy*.0025));}});
function clearMovement(){keys.clear();touchWalk.clear();}
const mobileTour=installMobileTour({viewport,onMenuChange:open=>{clearMovement();if(controls)controls.enabled=!open&&mode==='overview';}});
function syncInputUI(){
  viewport.dataset.mode=mode;
  $('touch-pad').hidden=mode!=='walk'||!coarsePointer.matches;
  $('enter-walk').hidden=mode!=='walk'||coarsePointer.matches||!!document.pointerLockElement;
  $('mode-hint').textContent=mode==='overview'?(coarsePointer.matches?t('orbitTouch'):t('orbitMouse')):(coarsePointer.matches?t('walkTouch'):t('walkMouse'));
}
coarsePointer.addEventListener('change',()=>{clearMovement();syncInputUI();});
let selectedRoom = null;
function suspendMovement() {
  clearMovement(); dragging = false;
  if(controls) controls.enabled=false;
  if (document.pointerLockElement) document.exitPointerLock();
}
const roomVideoDialog = createRoomVideoDialog({
  button: $('room-video'), dialog: $('room-video-dialog'), select: $('room-video-segments'),
  player: $('room-video-player'), title: $('room-video-title'), warning: $('room-video-warning'),
  link: $('room-video-link'), close: $('close-room-video'), suspend: suspendMovement,
  resume: () => {
    if(controls)controls.enabled=mode==='overview';
    lastTime=frameStart=performance.now(); frameCount=0; slowFrameWindows=0; requestRender();
  },
});
let lastTime = performance.now(), frameCount = 0, frameStart = lastTime, lastFps = null;
let firstFrameMs = null, loadStarted = lastTime, toastTimer;
const rendering = { software: false, rendererName: 'unavailable', basePixelRatio: 1, scale: 1, shadows: true };
let slowFrameWindows = 0;
let renderDirty = true, settleFrames = 0, idle = false, skippedFrames = 0, photoStateKey = '', photoDrawing = false;
const renderedWorld = new THREE.Matrix4(), renderedProjection = new THREE.Matrix4();
const diagnostics = { version: 2, home: null, kind: null, mode, room: null, frames: 0, simulationFrames: 0, errors: [], splatLoaded: false, splatReady: false, lastRenderedHome: null, lastRenderedRepresentation: null, lastRenderedSplats: 0 };

function requestRender(extraFrames = 1) {
  renderDirty = true; settleFrames = Math.max(settleFrames, extraFrames);
}

function matrixChanged(a, b) {
  return a.elements.some((value, i) => Math.abs(value - b.elements[i]) > 1e-10);
}

function requestShadowRefresh() {
  if (renderer.shadowMap.enabled) renderer.shadowMap.needsUpdate = true;
}

function configureRendering() {
  const gl = renderer.getContext();
  rendering.antialias = gl.getContextAttributes()?.antialias === true;
  rendering.preserveDrawingBuffer = gl.getContextAttributes()?.preserveDrawingBuffer === true;
  rendering.samples = gl.getParameter(gl.SAMPLES);
  const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
  rendering.rendererName = String(gl.getParameter(debugInfo ? debugInfo.UNMASKED_RENDERER_WEBGL : gl.RENDERER));
  rendering.software = /swiftshader|llvmpipe|softpipe|lavapipe|software rasterizer/i.test(rendering.rendererName);
  rendering.basePixelRatio = Math.min(devicePixelRatio, 1.75);
  rendering.scale = rendering.software ? 0.75 : 1;
  rendering.structureScale = rendering.scale;
  rendering.shadows = !rendering.software;
  renderer.setPixelRatio(rendering.basePixelRatio * rendering.scale);
  renderer.shadowMap.enabled = rendering.shadows;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  // Only the static structure casts shadows. Camera motion does not invalidate them.
  renderer.shadowMap.autoUpdate = false;
  $('performance').style.whiteSpace = 'pre-line';
  $('performance').style.textAlign = 'right';
  $('performance').title = rendering.rendererName;
}

function updatePerformanceDisplay() {
  const fps = idle ? t('idle') : lastFps === null ? t('measuring') : `${lastFps} FPS`;
  const submit = firstFrameMs === null ? t('measuring') : `${firstFrameMs} ms`;
  $('performance').textContent = t('performance', {fps, submit, software: rendering.software ? t('software') : '', scale: Math.round(rendering.scale * 100)});
}

function adaptResolution() {
  if (photoDrawing) return;
  slowFrameWindows = lastFps < 20 ? slowFrameWindows + 1 : 0;
  if (slowFrameWindows < 2 || rendering.scale <= 0.5) return;
  rendering.scale = Math.max(0.5, Math.round((rendering.scale - 0.15) * 100) / 100);
  rendering.structureScale = rendering.scale;
  renderer.setPixelRatio(rendering.basePixelRatio * rendering.scale);
  resize();
  slowFrameWindows = 0;
}

function toast(message) {
  $('toast').textContent = message; $('toast').hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4500);
}

function box(width, height, depth, color, x, y, z, parent, roughness = 0.9) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, height, depth), new THREE.MeshStandardMaterial({ color, roughness }));
  mesh.position.set(x, y, z); mesh.castShadow = true; mesh.receiveShadow = true; parent.add(mesh); return mesh;
}

function footprintSlab(footprint, bottom, height, color, parent) {
  const shape = new THREE.Shape();
  footprint.forEach(([x, z], i) => i ? shape.lineTo(x, -z) : shape.moveTo(x, -z));
  shape.closePath();
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false, steps: 1 });
  geometry.rotateX(-Math.PI / 2);
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color, roughness: 0.9 }));
  mesh.position.y = bottom; mesh.castShadow = true; mesh.receiveShadow = true; parent.add(mesh);
  return mesh;
}

function disposeGroup(group) {
  if (!group) return;
  group.traverse((node) => { node.geometry?.dispose(); const materials = Array.isArray(node.material) ? node.material : [node.material]; materials.forEach(m => m?.dispose()); });
  scene.remove(group);
}

function addLabel(text, x, z, unknown = false) {
  const element = document.createElement('span'); element.className = `room-label${unknown ? ' unknown' : ''}`;
  element.append(text); $('labels').append(element);
  labels.push({ element, point: new THREE.Vector3(x, home.floor.y + 0.12, z) });
}

function createStructure() {
  lookEffect?.dispose();lookEffect=null;
  outsideEffect?.dispose();outsideEffect=null;
  furnishings?.dispose();furnishings=null;furnishingFinishes=[];
  bakedInterior?.dispose();bakedInterior=null;
  meshInterior?.dispose(); meshInterior=null;
  disposeGroup(structure); labels = []; $('labels').replaceChildren();
  structure = new THREE.Group(); scene.add(structure);
  const f = home.floor, width = f.maxX - f.minX, depth = f.maxZ - f.minZ;
  const cx = (f.minX + f.maxX) / 2, cz = (f.minZ + f.maxZ) / 2;
  ground.position.set(cx,f.y-0.3,cz);grid.position.set(cx,f.y-0.266,cz);
  if (f.footprint) {
    footprintSlab(f.footprint, f.y - 0.24, 0.22, '#d2d9c8', structure);
    footprintSlab(f.footprint, f.y - 0.03, 0.04, '#e7e4d8', structure);
  } else {
    box(width + 0.3, 0.22, depth + 0.3, '#d2d9c8', cx, f.y - 0.13, cz, structure);
    box(width, 0.04, depth, '#e7e4d8', cx, f.y - 0.01, cz, structure);
  }
  for (const room of home.rooms) {
    const [x0, z0, x1, z1] = room.bounds;
    if(!home.meshInterior) box(x1-x0-0.025, 0.035, z1-z0-0.025, room.color || '#e4e1d6', (x0+x1)/2, f.y + 0.015, (z0+z1)/2, structure);
    // Thin floor grid is a geometric reference, not an inferred material.
    for (let x = x0+0.4; home.kind === 'synthetic' && x < x1-0.1; x += 0.4) {
      box(0.008, 0.002, z1-z0-0.08, '#cbd0c3', x, f.y+0.035, (z0+z1)/2, structure);
    }
    addLabel(roomNameNode(room.name, lang), (x0+x1)/2, (z0+z1)/2);
  }
  wallGroup = new THREE.Group(); structure.add(wallGroup);
  for (const wall of home.walls) {
    const [x0,z0] = wall.from, [x1,z1] = wall.to;
    const mesh = box(Math.abs(x1-x0) || wall.thickness, wall.height, Math.abs(z1-z0) || wall.thickness,
      home.meshInterior?.surfaces?.wall?.color || '#fafaf3', (x0+x1)/2, f.y+wall.height/2, (z0+z1)/2, wallGroup);
    mesh.userData.fullHeight = wall.height;
    // Plain structure needs visible boundaries, especially without software
    // shadows. These thin edges belong to the structure and never overlay photos.
    if(!home.meshInterior) mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry),
      new THREE.LineBasicMaterial({color:'#7e8a80',transparent:true,opacity:0.6})));
    else {
      // Actual wall geometry still governs collision. A small skirting board
      // makes the floor/wall join readable from any direction.
      box((Math.abs(x1-x0)||wall.thickness)+0.012,0.065,(Math.abs(z1-z0)||wall.thickness)+0.012,
        '#b8b5ad',(x0+x1)/2,f.y+0.065,(z0+z1)/2,structure);
    }
  }
  for (const exclusion of home.exclusions || []) {
    const [x0,z0,x1,z1] = exclusion.bounds;
    const plane = box(x1-x0, 0.045, z1-z0, '#e4c88f', (x0+x1)/2, f.y+0.05, (z0+z1)/2, structure);
    plane.userData.exportRole='uncertainty-warning';plane.userData.exclusionId=exclusion.id;
    for (let z=z0+0.1;z<z1;z+=0.18) {
      const stripe=box(x1-x0-0.03,0.006,0.03,'#cba867',(x0+x1)/2,f.y+0.077,z,structure);
      stripe.userData.exportRole='uncertainty-warning';stripe.userData.exclusionId=exclusion.id;
    }
    plane.userData.uncertain = true;
    addLabel(home.kind === 'synthetic' ? t('unknownExample') : (exclusion.label ? roomNameNode(exclusion.label, lang) : t('unverifiedEntry')), (x0+x1)/2, (z0+z1)/2, true);
  }
  const ceilingY = f.y + Math.max(...home.walls.map(w => w.height));
  const ceilingOutline = f.ceilingFootprint ?? f.footprint;
  ceiling = ceilingOutline ? footprintSlab(ceilingOutline, ceilingY - 0.04, 0.08, '#fafaf5', structure)
    : box(width,0.08,depth,'#fafaf5',cx,ceilingY,cz,structure);
  meshInterior=createMeshInterior(home,structure,{onDirty:()=>requestRender(2),photoQuality:visualQuery.get('photoQuality')!=='legacy'});
  if(home.furnishings?.length) {
    furnishings=createFurnishings(home,structure,{variant:furnitureVariant,wardrobeStyle,study:detailedStudyFurniture(look,rendering),onDirty:()=>{requestShadowRefresh();requestRender(2);}});
    // Approximate finishes only while examples are enabled. Off restores v1 materials exactly.
    if(!hasPhotos()) {
      const finishes=new Map();
      wallGroup.traverse(n=>{if(n.isMesh)finishes.set(n.material,'#fffdf8');});
      if(meshInterior)finishes.set(meshInterior.floorMaterial,'#c6a980');
      structure.traverse(n=>{if(n.isMesh && n.material?.name==='living-window-glass')finishes.set(n.material,'#afd5ed');});
      for(const [material,color] of finishes)furnishingFinishes.push({material,color:new THREE.Color(color),original:material.color.clone(),emissive:new THREE.Color(material.name==='living-window-glass'?'#b9d9ee':'#000000'),originalEmissive:material.emissive?.clone()});
    }
    updateFurnishings();
  }
  outsideEffect=createOutside({published:activeExterior,kind:outside,photos,exteriorVariant,skyVariant,glare:visualQuery.get('glare'),photoMask:visualQuery.get('mask'),home:appearanceHome(home),structure,wallGroup,onDirty:()=>requestRender(2)});
  lookEffect=createLook({kind:look,home,structure,wallGroup,ceiling,interior:meshInterior,photos:hasPhotos(),outside,onDirty:()=>requestRender(2)});
  if(meshInterior && !interiorEnvironment) {
    const pmrem=new THREE.PMREMGenerator(renderer), room=new RoomEnvironment();
    interiorEnvironment=pmrem.fromScene(room,0.04);room.dispose();pmrem.dispose();
  }
  scene.environment=meshInterior ? interiorEnvironment.texture : null;
  scene.environmentIntensity=0.35;
  camera.fov=selectedFov(camera.aspect,$('wide-view').checked,meshInterior?65:42);
  marker = new THREE.Mesh(new THREE.ConeGeometry(0.12,0.32,16),new THREE.MeshStandardMaterial({color:'#4b7353'}));
  marker.name='navigation-marker';marker.userData.exportSkip=true;
  marker.rotation.x = -Math.PI/2; structure.add(marker);
  controls.target.set(cx, f.y, cz);
  controls.maxDistance = Math.max(width,depth)*4;
  const distance = Math.max(width,depth);
  camera.far = Math.max(100,distance*10,outsideEffect?.state.farClip??0); camera.updateProjectionMatrix();
  scene.userData.center = {cx,cz,distance};
  requestShadowRefresh();
}

// Keep the existing shareable room and view parameters current after navigation.
function syncTourUrl() {
  if (!homeReady) return;
  const url = new URL(location.href);
  url.searchParams.set('home', home.id);
  url.searchParams.set('view', mode);
  if (selectedRoom) url.searchParams.set('room', selectedRoom);
  else url.searchParams.delete('room');
  if (url.href !== location.href) history.replaceState(history.state, '', url);
}

function updateRoom() {
  const room = roomAt(position, home); diagnostics.room = room?.id || null;
  if(mode==='walk') selectedRoom=room?.id || null;
  const activeRoom=mode==='walk'?room?.id:selectedRoom;
  document.querySelectorAll('.room-button').forEach(b=>b.classList.toggle('selected',b.dataset.room===activeRoom));
  roomVideoDialog.update(home,activeRoom);
  marker.position.set(position.x,home.floor.y+0.24,position.z); marker.rotation.z = -yaw;
  applySplatVisibility();
}

function setMode(next, reset = false) {
  if (!home) return;
  if(next==='walk')activeReplay?.stop();
  const changed = mode !== next; mode = next; diagnostics.mode = mode;
  clearMovement(); controls.enabled = mode === 'overview';
  if (mode === 'overview') {
    if (document.pointerLockElement) document.exitPointerLock();
    if (changed || reset) {
      const view=overviewView(home.floor,camera.aspect,camera.fov);
      camera.position.fromArray(view.position);
      controls.target.fromArray(view.target); controls.update();
    }
  } else {
    camera.rotation.order = 'YXZ'; camera.rotation.set(pitch,yaw,0); camera.position.set(position.x,home.floor.y+home.eyeHeight,position.z);
  }
  $('overview').classList.toggle('active',mode==='overview'); $('walk').classList.toggle('active',mode==='walk');
  $('overview').setAttribute('aria-pressed',String(mode==='overview')); $('walk').setAttribute('aria-pressed',String(mode==='walk'));
  ceiling.visible = mode==='walk';
  meshInterior?.setMode(mode);outsideEffect?.setMode(mode);lookEffect?.setMode(mode);
  for (const wall of wallGroup.children) { const height=mode==='overview'?Math.min(0.9,wall.userData.fullHeight):wall.userData.fullHeight;
    wall.scale.y=height/wall.userData.fullHeight; wall.position.y=home.floor.y+height/2; }
  marker.visible=mode==='overview'; $('labels').hidden=mode!=='overview';
  $('crosshair').hidden=mode!=='walk'; $('enter-walk').hidden=mode!=='walk'||!!document.pointerLockElement;
  $('view-label').textContent=structureViewLabel();
  if(bakedInterior && mode==='walk')$('view-label').textContent=t('bakedView');
  syncInputUI();
  document.querySelector('.sidebar .tight').textContent=mode==='overview'?t('overviewHelp'):t('walkHelp');
  if (changed) requestShadowRefresh();
  requestRender(2); applySplatVisibility(); updateRoom();
}

function applySplatVisibility() {
  const selected = $('splat-toggle').checked, coverage = photoCoverageAt(position, home);
  const wanted = mode === 'walk' && selected && coverage.covered;
  const show = wanted && !!splatMesh;
  photoDrawing = show;
  if (splatMesh) splatMesh.visible=show;
  // Spark sorts into a cached render buffer asynchronously. Hiding only the
  // source mesh can leave that buffer visible for a frame outside coverage.
  if (spark) spark.visible=show;
  const bakedWalk=!!bakedInterior && mode==='walk' && !show && (!home.bakedMesh?.sourceHomeId || furnishingsVisible);
  if (structure.visible !== (!show && !bakedWalk)) requestShadowRefresh();
  if(bakedInterior)bakedInterior.group.visible=bakedWalk;
  structure.visible=(!show || !!home.splat?.hybrid) && !bakedWalk;
  ground.visible = grid.visible = !show && (!meshInterior || mode==='overview');
  const stateKey = `${mode}/${selected}/${coverage.covered}/${show}/${diagnostics.splatReady}/${splatLoading}/${bakedWalk}`;
  if (stateKey === photoStateKey) return;
  photoStateKey = stateKey; requestRender(2);
  const scale = show && rendering.software ? 0.35 : rendering.structureScale;
  if (rendering.scale !== scale) {
    rendering.scale = scale; renderer.setPixelRatio(rendering.basePixelRatio * scale); resize();
    frameCount=0; frameStart=performance.now(); lastFps=null;
  }
  // Baked MeshBasic materials individually bypass tone mapping. Deferred PBR
  // metal/glass retain the existing environment and display response.
  renderer.toneMapping = show ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = show ? PHOTO_EXPOSURE : STRUCTURE_EXPOSURE*(lookEffect?.state.exposureGain || 1);
  const estimated = home.alignment.status === 'estimated';
  if (show) $('view-label').textContent=estimated?t('estimatedPhoto'):t('alignedPhoto');
  else if (mode === 'walk' && selected && !coverage.covered) $('view-label').textContent=t('outOfCoverage');
  else $('view-label').textContent=structureViewLabel();
  if(bakedWalk)$('view-label').textContent=t('bakedView');
  if(show && home.splat?.hybrid)$('view-label').textContent=t('hybridView');
  if (homeReady) {
    $('loading').hidden = !(wanted && !diagnostics.splatReady);
    if (!$('loading').hidden) $('loading').textContent=t('firstPhoto');
  }
  updatePerformanceDisplay();
}

async function loadSplat() {
  if (!home.splat || splatMesh || splatLoading) return;
  const token=loadSequence, source=home.splat; splatLoading=true;
  $('splat-toggle').disabled=true; toast(t('loadingPhoto'));
  let candidate;
  try {
    const { SparkRenderer, SplatMesh } = await import('@sparkjsdev/spark');
    if (token!==loadSequence) return;
    if (!spark) { spark=new SparkRenderer({renderer,sortRadial:false,onDirty:()=>requestRender(1)}); scene.add(spark); }
    candidate=new SplatMesh({url:new URL(source.url,location.href).href});
    await candidate.initialized;
    if (token!==loadSequence) { candidate.dispose(); return; }
    candidate.position.fromArray(source.alignment.position); candidate.rotation.fromArray([...source.alignment.rotation,'XYZ']);
    candidate.scale.setScalar(source.alignment.scale); scene.add(candidate); splatMesh=candidate;
    diagnostics.splatLoaded=true; $('splat-source').textContent=t('loadedPhoto'); requestRender(2);
  } catch (error) {
    candidate?.dispose(); if(token!==loadSequence)return; diagnostics.errors.push(String(error));
    $('splat-toggle').checked=false; toast(t('photoError'));
  } finally { if (token===loadSequence) { splatLoading=false; $('splat-toggle').disabled=false; applySplatVisibility(); } }
}

function populateUI() {
  markHomeText($('home-description')).textContent=home.description;
  const synthetic=home.kind==='synthetic';
  const estimated = home.alignment.status === 'estimated';
  $('source-badge').textContent=synthetic?t('syntheticBadge'):estimated?t('estimatedKitchen'):home.scaleEstimation?t('lowScale'):t('structureBadge');
  if(meshInterior)$('source-badge').textContent=t('modelBadge');
  $('evidence').style.display = 'block';
  const siteStatus = document.querySelector('.step.current .step-status');
  if (siteStatus) siteStatus.textContent = synthetic ? t('sampleTest') : t('estimatedTour');
  $('structure-source').textContent=synthetic?t('sampleGeometry'):t('manualSource');
  $('splat-source').textContent=home.splat?t('awaitingLoad'):t('unavailable');
  $('disclosure').textContent=synthetic?t('notReal'):estimated?t('kitchenCaveat'):home.splat?t('separatePhoto'):t('partialModel');
  if(meshInterior){$('structure-source').textContent=t('manual3d');$('disclosure').textContent=t('kitchenFinishes');}
  if(!hasPhotos() && !synthetic)$('disclosure').textContent=t('estimatedFinishes');
  if(home.automation?.status==='needs_review'){
    $('source-badge').textContent=t('draftBadge');
    $('structure-source').textContent=t('autoSource');
    $('disclosure').textContent=t('autoCaveat');
    if(home.scaleEstimation?.method==='exclusive-area')$('disclosure').textContent+=t('areaScaleNote');
  }
  $('furnishings-control').hidden=!home.furnishings?.length;
  $('furnishings-toggle').checked=furnishingsVisible;
  updateFurnishings();
  if(home.splat?.hybrid)$('disclosure').textContent=t('hybridCaveat');
  document.querySelector('.scale').textContent=synthetic?t('sampleScale'):home.scaleEstimation?t('estimatedScale'):t('modelScale');
  document.querySelector('.scale').title=home.scaleEstimation ? t('confidence') + home.scaleEstimation.confidence + ' · ' + home.scaleEstimation.evidence : '';
  if(home.scaleEstimation?.method==='exclusive-area')document.querySelector('.scale').textContent=t('areaScale');
  $('room-count').textContent=t(home.rooms.length === 1 ? 'oneSpace' : 'spaceCount', {count: home.rooms.length});
  $('rooms').replaceChildren();
  home.rooms.forEach((room,i)=> {
    const button=document.createElement('button'); button.className='room-button'; button.dataset.room=room.id;
    const name=document.createElement('span'), icon=document.createElement('i'), suffix=document.createElement('small');
    icon.className='room-square'; name.append(icon,roomNameNode(room.name, lang)); suffix.textContent=`0${i+1} ↗`; button.append(name,suffix);
    button.addEventListener('click',()=> {
      selectedRoom=room.id;
      if(mode==='overview') updateRoom();
      else {
        const view=roomView(room); position={x:view.x,z:view.z}; yaw=view.yaw; pitch=view.pitch; setMode('walk');
      }
      syncTourUrl();
    });
    $('rooms').append(button);
  });
  $('splat-toggle').checked=false; $('splat-toggle').disabled=!home.splat;
  markHomeText($('evidence-description')).textContent=home.description;
  $('uncertainties').replaceChildren();
  function evidenceLine(prefix, original) {
    const li = document.createElement('li');
    if (Array.isArray(prefix)) li.append(...prefix);
    else li.append(prefix);
    if (original != null) {
      const span = markHomeText(document.createElement('span'));
      span.textContent = original;
      li.append(span);
    }
    $('uncertainties').append(li);
  }
  for (const detail of home.uncertainties) evidenceLine('', detail);
  if (home.alignment.notes) evidenceLine('', home.alignment.notes);
  else evidenceLine(t('checkAlignment'));
  if (home.scaleEstimation) {
    evidenceLine(t('confidence'), home.scaleEstimation.confidence + ' · ' + home.scaleEstimation.evidence);
    for (const detail of home.scaleEstimation.assumptions) evidenceLine('', detail);
  }
  for (const area of home.exclusions || []) evidenceLine(t('excludedEvidence'), area.reason);
  for (const [key, source] of [['videoEvidence', home.sources.video], ['planEvidence', home.sources.floorplan]]) {
    if (source) evidenceLine(t(key), source);
    else evidenceLine(t(key) + t('unavailable'));
  }
  for (const room of home.rooms) {
    evidenceLine([roomNameNode(room.name, lang), t('roomEvidence')], room.evidence);
  }
  if (home.splat) evidenceLine(t('photoEvidence'), home.splat.provenance);
  if (home.alignment.evidenceUrl) {
    const li=document.createElement('li'), link=document.createElement('a');
    link.textContent=t('alignmentLink'); link.href=home.alignment.evidenceUrl; link.target='_blank'; link.rel='noopener';
    li.append(link); $('uncertainties').append(li);
  }
}

let catalogue = [];
let activeExterior;
async function openHome(url) {
  activeReplay?.stop(); document.getElementById('build-replay-button')?.remove();
  roomVideoDialog.close(); suspendMovement();
  roomVideoDialog.update(null,null);
  const token=++loadSequence; loadStarted=performance.now(); firstFrameMs=null; homeReady=false; $('loading').hidden=false;
  $('loading').textContent=t('preparing');
  clearMovement();
  try {
    const response=await fetch(url); if (!response.ok) throw new Error(t('homeResponse', {status: response.status}));
    const data=validateHome(await response.json()); if (token!==loadSequence) return;
    const exteriorUrl=catalogue.find(item=>item.url===url)?.exterior;
    let exterior;
    if(exteriorUrl) {
      const response=await fetch(exteriorUrl);
      if(!response.ok)throw new Error(t('outsideError'));
      exterior={homes:{[data.id]:await response.json()}};
      if(token!==loadSequence)return;
    }
    activeExterior=exterior;
    const poseHome=appearanceHome(data);
    diagnostics.windowStarts=applyWindowStarts(poseHome,{photos:activeExterior,viewpoint:visualQuery.get('viewpoint')??'approved'});
    diagnostics.doorwayStarts=applyApprovedDoorwayStarts(poseHome,{start:visualQuery.get('start'),additionalRoom:visualQuery.get('doorway-room')});
    data.start=poseHome.start;
    diagnostics.nearWindow=visualQuery.get('viewpoint')==='window-near'?applyNearWindowPose(data,{roomId:visualQuery.get('windowRoom'),windowId:visualQuery.get('windowId')}):null;
    if (splatMesh) { scene.remove(splatMesh); splatMesh.dispose(); splatMesh=null; }
    // A fresh renderer prevents the previous asset's active count from being
    // mistaken for the first completed draw of a newly selected home.
    if (spark) { scene.remove(spark); spark.dispose(); spark=null; }
    hybridInterior?.dispose(); hybridInterior=null;
    home=data;unfurnishedHome={...home,furnishings:[]};furnishingsVisible=true; diagnostics.home=home.id; diagnostics.kind=home.kind; diagnostics.splatLoaded=false; diagnostics.splatReady=false; splatLoading=false;
    diagnostics.lastRenderedHome=null; diagnostics.lastRenderedRepresentation=null; diagnostics.lastRenderedSplats=0;
    photoStateKey=''; photoDrawing=false; idle=false; skippedFrames=0;
    diagnostics.frames=0;diagnostics.errors=[];frameCount=0;frameStart=performance.now();lastFps=null;slowFrameWindows=0;
    position={x:home.start.x,z:home.start.z}; yaw=home.start.yaw; pitch=home.start.pitch ?? 0;
    selectedRoom=roomAt(position,home)?.id || null;
    createStructure();
    if(home.bakedMesh) {
      const candidate=await loadBakedMesh(home.bakedMesh);
      if(token!==loadSequence){candidate.dispose();return;}
      bakedInterior=candidate;scene.add(candidate.group);
      if(home.bakedMesh.sourceHomeId && outsideEffect)scene.attach(outsideEffect.group);
    }
    populateUI(); setMode('overview',true); updatePerformanceDisplay(); homeReady=true; $('loading').hidden=true;
    if(replayRequested)void offerReplay();
    if (home.initialMode === 'photo') {
      $('splat-toggle').checked=true; setMode('walk');
      // Do not await first rendering here: boot starts the render loop after openHome.
      void loadSplat();
    } else if(home.initialMode === 'walk') setMode('walk');
    if(token===1) {
      const start=walkStart(new URLSearchParams(location.search),home.rooms);
      if(visualQuery.get('view') === 'overview') {
        selectedRoom = home.rooms.find(r => r.id === visualQuery.get('room'))?.id ?? selectedRoom;
        setMode('overview', true);
      } else if(start) {
        selectedRoom=start.room;position={x:start.x,z:start.z};yaw=start.yaw;pitch=start.pitch;
        setMode('walk');
      }
    }
  } catch (error) { if(token!==loadSequence)return;diagnostics.errors.push(String(error)); $('loading').textContent=t('homeError', {message: error.message}); }
}

async function offerReplay() {
  document.getElementById('build-replay-button')?.remove();
  const id=home?.id;if(!id)return;
  let log;
  try{const response=await fetch(`./replay/${id}.json`);if(!response.ok)return;log=await response.json();}catch{return;}
  if(home?.id!==id)return;
  const {installReplayStyles}=await import('./build-replay.js');const {replayText}=await import('./replay-text.js');installReplayStyles();
  const button=document.createElement('button');button.id='build-replay-button';button.type='button';button.className='replay-button';button.textContent=replayText[lang].offer;
  button.addEventListener('click',()=>void startReplay(log));viewport.append(button);diagnostics.replay={state:'offered'};
}

async function startReplay(log) {
  if(activeReplay||!home)return;
  const {createBuildReplay}=await import('./build-replay.js');
  setMode('overview',true);
  // A higher, wider view than the tour overview so the whole plan sheet reads as a drawing.
  const f=home.floor,cx=(f.minX+f.maxX)/2,cz=(f.minZ+f.maxZ)/2,tilt=.6,half=Math.tan(THREE.MathUtils.degToRad(camera.fov)/2);
  const distance=Math.max((f.maxZ-f.minZ)*1.25*Math.cos(tilt)/(2*half)*1.4,(f.maxX-f.minX)*1.2/(2*half*camera.aspect)*1.1);
  controls.target.set(cx,f.y,cz);camera.position.set(cx,f.y+distance*Math.cos(tilt),cz+distance*Math.sin(tilt));controls.update();
  const button=document.getElementById('build-replay-button');if(button)button.hidden=true;
  structure.visible=false;$('labels').hidden=true;
  const rotate=controls.autoRotate,speed=controls.autoRotateSpeed;controls.autoRotate=true;controls.autoRotateSpeed=.45;
  activeReplay=createBuildReplay({scene,camera,viewport,log,lang:lang,
    onReveal:()=>{structure.visible=true;$('labels').hidden=mode!=='overview';requestRender(2);},
    onFinish:()=>{frameHook=null;activeReplay=null;controls.autoRotate=rotate;controls.autoRotateSpeed=speed;delete window.spatialLab.replayHold;
      // An automatic build ends inside the finished home, one metre in front of the living window (WO-159).
      const near=log.final==='automatic'&&log.ending?applyNearWindowPose(structuredClone(home),{roomId:log.ending.room,windowId:log.ending.window}):null;
      if(near?.status==='applied'){position={x:near.position.x,z:near.position.z};yaw=near.yaw;pitch=0;selectedRoom=log.ending.room;setMode('walk');}
      else setMode('overview',true);
      document.getElementById('build-replay-button')?.removeAttribute('hidden');diagnostics.replay={state:'finished'};requestRender(2);}});
  diagnostics.replay=activeReplay.state;frameHook=now=>activeReplay?.update(now);activeReplay.start();
  window.spatialLab.replayHold=t=>t===null?activeReplay?.release():activeReplay?.hold(t);
}

function resize() {
  const w=viewport.clientWidth,h=viewport.clientHeight;
  if(!w || !h)return;
  requestedLens=selectLens(visualQuery.get('lens'),w/h,lensRendering.auto_aspect_threshold);
  lensUnavailable=curvedLens(requestedLens) && !lensRendering.enabled_curved.includes(requestedLens);
  const nextLens=lensUnavailable?'default':requestedLens;
  if(nextLens!==lens){lensEffect?.dispose();lensEffect=null;lens=nextLens;}
  renderer.setSize(w,h,false); camera.aspect=w/h; camera.fov=selectedFov(camera.aspect,$('wide-view').checked,meshInterior?65:42); camera.updateProjectionMatrix();
  requestRender(2);
}

function animate(now) {
  const dt=Math.min((now-lastTime)/1000,0.05); lastTime=now;
  if (home && homeReady) {
    frameHook?.(now);
    // Resizing clears the drawing buffer. Apply adaptive resolution before
    // this frame's draw so a slow renderer never leaves a blank canvas behind.
    if (!roomVideoDialog.open && now-frameStart>1200) { lastFps=Math.round(frameCount*1000/(now-frameStart));
      adaptResolution(); updatePerformanceDisplay(); frameCount=0;frameStart=now; }
    if (mode==='walk') {
      const forward=Number(keys.has('KeyW')||keys.has('ArrowUp')||touchWalk.held.has('forward'))-Number(keys.has('KeyS')||keys.has('ArrowDown')||touchWalk.held.has('back'));
      const side=Number(keys.has('KeyD')||keys.has('ArrowRight')||touchWalk.held.has('right'))-Number(keys.has('KeyA')||keys.has('ArrowLeft')||touchWalk.held.has('left'));
      if (forward || side) {
        const length=Math.hypot(forward,side),speed=2.1*dt/length;
        position=moveWithCollisions(position,{x:(-Math.sin(yaw)*forward+Math.cos(yaw)*side)*speed,z:(-Math.cos(yaw)*forward-Math.sin(yaw)*side)*speed},navigationHome());
        const previousRoom = selectedRoom;
        updateRoom();
        if (selectedRoom !== previousRoom) syncTourUrl();
      }
      camera.position.set(position.x,home.floor.y+home.eyeHeight,position.z); camera.rotation.set(pitch,yaw,0,'YXZ');
    } else if(!roomVideoDialog.open) controls.update();
    camera.updateMatrixWorld();
    diagnostics.simulationFrames++;
    const changed = matrixChanged(camera.matrixWorld, renderedWorld) || matrixChanged(camera.projectionMatrix, renderedProjection);
    // Keep input and camera updates responsive. A stationary Gaussian view only
    // draws after a change or Spark's asynchronous sort callback.
    idle = (photoDrawing || roomVideoDialog.open) && !(renderDirty || settleFrames > 0 || changed);
    if (!idle) {
      renderDirty=false; settleFrames=Math.max(0,settleFrames-1);
      renderer.info.reset();
      const draw=()=>{if(photoDrawing && home.splat?.hybrid) {
        hybridInterior ||= createHybridInterior(renderer);
        hybridInterior.render(scene,camera,structure,spark,splatMesh);
      } else renderer.render(scene,camera);};
      if(mode==='walk' && curvedLens(lens)) {
        lensEffect ||= createLensEffect(renderer,lens,{...lensRendering.source,sourceMode:visualQuery.get('lensRender')==='legacy'?'legacy':'target',clearBeforeWarp:lensRendering.clear_before_warp});
        lensEffect.render(camera,draw);rendering.lensSource={...lensEffect.state};
      } else {draw();rendering.lensSource=null;}
      rendering.frame={...renderer.info.render,home:home.id,mode,room:roomAt(position,home)?.id??null,cameraPosition:camera.position.toArray(),cameraQuaternion:camera.quaternion.toArray()};
      diagnostics.frames++; frameCount++;
      diagnostics.lastRenderedHome=home.id; diagnostics.lastRenderedRepresentation=photoDrawing?(home.splat?.hybrid?'hybrid':'photo'):'structure';
      diagnostics.lastRenderedSplats=photoDrawing?(spark?.activeSplats || 0):0;
      renderedWorld.copy(camera.matrixWorld); renderedProjection.copy(camera.projectionMatrix);
      if (photoDrawing && diagnostics.lastRenderedSplats > 0 && !diagnostics.splatReady) {
        diagnostics.splatReady=true; $('splat-source').textContent=home.alignment.status==='estimated'?t('estimatedPhotoReady'):t('photoReady');
        applySplatVisibility();
      }
      if (firstFrameMs===null) firstFrameMs=Math.round(performance.now()-loadStarted);
    } else skippedFrames++;
    if (mode==='overview') {
      for (const label of labels) {
        const p=label.point.clone().project(camera); label.element.hidden=p.z>1||p.z< -1;
        label.element.style.left=`${(p.x+1)/2*viewport.clientWidth}px`; label.element.style.top=`${(1-p.y)/2*viewport.clientHeight}px`;
      }
    }
  }
}

function downloadReport() {
  if (!home || !homeReady) return;
  const report={schemaVersion:1,capturedAt:new Date().toISOString(),homeId:home.id,synthetic:home.kind==='synthetic',
    evidence:home.sources,alignment:home.alignment,uncertainties:home.uncertainties,scaleEstimation:home.scaleEstimation || null,
    browser:{userAgent:navigator.userAgent,viewport:[viewport.clientWidth,viewport.clientHeight],devicePixelRatio:renderer.getPixelRatio(),rendering:{...rendering}},
    measurements:{firstStructureRenderSubmitMs:firstFrameMs,recentFps:lastFps,frames:diagnostics.frames,splatLoaded:diagnostics.splatLoaded},
    quality:{structureAccuracy:null,visualArtifacts:null,realRoomTransitions:null,splatCeilingRemoval:null},
    costs:{gpuSeconds:null,manualMinutes:null,amount:null,aiTokens:null,aiApiAmount:null},errors:diagnostics.errors,
    notes:[t('fpsNote'),t('missingCosts'),t('firstFrameNote')]};
  const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
  const link=document.createElement('a');link.href=url;link.download=`${home.id}-viewer-report.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

function addHomeOption(item) {
  const option = document.createElement('option');
  option.value = item.url;
  if (lang === 'ko') option.textContent = item.label;
  else {
    const name = document.createElement('span');
    name.dataset.homeName = '';
    name.lang = 'ko';
    name.textContent = (item.title ?? item.label).split(' · ')[0];
    option.append(name);
    const kind = {auto:'autoKind', draft:'draftKind', hand:'handKind'}[item.kind];
    if (kind) option.append(' · ' + t(kind));
  }
  $('home-select').append(option);
}

async function boot() {
  try {
    // The opt-in framebuffer-copy lens needs its completed canvas retained
    // across compositor reads. Other projections keep the cheaper default.
    renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:!visualQuery.has('lens') || lensRendering.preserve_drawing_buffer_for.includes(lens)}); renderer.info.autoReset=false; configureRendering();
    renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=STRUCTURE_EXPOSURE;
    viewport.prepend(renderer.domElement);
    renderer.domElement.addEventListener('webglcontextlost',(event)=>{event.preventDefault();clearMovement();renderer.setAnimationLoop(null);toast(t('graphicsLost'));});
    scene=new THREE.Scene();scene.background=new THREE.Color('#eef0e9');
    camera=new THREE.PerspectiveCamera(42,1,0.03,150);
    scene.add(new THREE.HemisphereLight('#ffffff','#b8c2aa',1.3));
    const sun=new THREE.DirectionalLight('#fff8e5',1.8);sun.position.set(-6,15,7);sun.castShadow=rendering.shadows;sun.shadow.mapSize.set(1024,1024);
    Object.assign(sun.shadow.camera,{left:-15,right:15,top:15,bottom:-15,near:0.5,far:50});sun.shadow.bias=-0.0004;sun.shadow.normalBias=0.025;scene.add(sun);
    ground=box(1000,0.05,1000,'#eef0e9',0,-0.3,0,scene);
    grid=new THREE.GridHelper(60,60,'#dce1d4','#e4e8dd');grid.position.y=-0.266;scene.add(grid);
    controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;controls.enablePan=true;
    controls.minDistance=3;controls.minPolarAngle=0.05;controls.maxPolarAngle=Math.PI/2.12;
    new ResizeObserver(resize).observe(viewport);resize();
    const response=await fetch('./homes/index.json');if(!response.ok)throw new Error(t('listError'));
    const homes=await response.json();catalogue=homes;$('home-select').replaceChildren();
    for (const item of homes) addHomeOption(item);
    if(!homes.length)throw new Error(t('noHomes'));
    $('home-select').addEventListener('change',async()=>{await openHome($('home-select').value);syncTourUrl();});
    const requestedHome = new URLSearchParams(location.search).get('home');
    if (requestedHome && document.documentElement.hasAttribute('data-listed-homes-only') &&
        !homes.some(item => item.id === requestedHome)) {
      location.replace('/app/?lang=' + lang);
      return;
    }
    const selectedHome = await selectCatalogHome(homes,requestedHome);
    if(selectedHome.hiddenFromCatalog) addHomeOption(selectedHome);
    $('home-select').value = selectedHome.url;
    await openHome(selectedHome.url); renderer.setAnimationLoop(animate);
  } catch (error) { diagnostics.errors.push(String(error));$('loading').hidden=false;$('loading').textContent=t('startError', {message: error.message}); }
}

$('wide-view').addEventListener('change',()=>{ resize(); requestRender(2); });
if(visualQuery.has('lens') && lens!=='default') {
  $('wide-view').checked=true;$('wide-view').disabled=true;
  $('wide-view').parentElement.title=t('urlLens', {lens});
}
$('overview').addEventListener('click',()=>{setMode('overview');syncTourUrl();});
$('walk').addEventListener('click',()=>{setMode('walk');syncTourUrl();});
$('reset').addEventListener('click',()=>{if(!home)return;position={x:home.start.x,z:home.start.z};yaw=home.start.yaw;pitch=home.start.pitch ?? 0;setMode(mode,true);syncTourUrl();});
$('evidence').addEventListener('click',()=>{suspendMovement();$('evidence-dialog').showModal();});
$('evidence-dialog').addEventListener('close',()=>{if(controls)controls.enabled=mode==='overview';});
$('close-dialog').addEventListener('click',()=>$('evidence-dialog').close());
$('report')?.addEventListener('click',downloadReport);
$('furnishings-toggle').addEventListener('change',()=>{
  if($('furnishings-toggle').checked && !canOccupy(position,home)) {
    $('furnishings-toggle').checked=false;toast(t('blockedFurniture'));return;
  }
  furnishingsVisible=$('furnishings-toggle').checked;updateFurnishings();applySplatVisibility();
});
$('splat-toggle').addEventListener('change',async()=>{if($('splat-toggle').checked){setMode('walk');syncTourUrl();await loadSplat();}applySplatVisibility();});
$('enter-walk').addEventListener('click',async()=>{
  viewport.focus();
  try { await renderer.domElement.requestPointerLock(); }
  catch { toast(t('mouseLockError')); }
});
let dragging=false;
viewport.addEventListener('pointerdown',(e)=>{if(e.pointerType==='mouse' && mode==='walk' && e.target===renderer?.domElement){dragging=true;viewport.focus();viewport.setPointerCapture(e.pointerId);}});
viewport.addEventListener('pointerup',()=>{dragging=false;});
viewport.addEventListener('pointercancel',()=>{dragging=false;});
document.addEventListener('mousemove',(event)=>{
  if(mode!=='walk'||roomVideoDialog.open||$('evidence-dialog').open||(!document.pointerLockElement&&!dragging))return;
  yaw-=event.movementX*0.0025;pitch=Math.max(-1.35,Math.min(1.35,pitch-event.movementY*0.0025));
});
document.addEventListener('pointerlockchange',()=>{clearMovement();syncInputUI();});
document.addEventListener('keydown',(event)=>{
  if(event.code==='Escape' && document.pointerLockElement){clearMovement();document.exitPointerLock();return;}
  if(mode!=='walk'||roomVideoDialog.open||$('evidence-dialog').open||mobileTour.isOpen()||/INPUT|SELECT|TEXTAREA/.test(event.target.tagName))return;
  if(!['KeyW','KeyA','KeyS','KeyD','ArrowUp','ArrowLeft','ArrowDown','ArrowRight'].includes(event.code))return;
  event.preventDefault();keys.add(event.code);
});
document.addEventListener('keyup',(event)=>keys.delete(event.code));
window.addEventListener('blur',()=>{clearMovement();dragging=false;});
document.addEventListener('visibilitychange',()=>{clearMovement();lastTime=performance.now();frameCount=0;frameStart=lastTime;slowFrameWindows=0;});
// Read-only diagnostics for repeatable browser checks; no camera mutations or fabricated results.
window.spatialLab={snapshot:()=>({...diagnostics,visualOptions:{sky:skyVariant,photos,wardrobe:wardrobeStyle,furniture:furnitureVariant,furnitureState:furnishings?.cc0?.state || null,look,lookState:lookEffect?.state || null,lens,requestedLens,lensUnavailable,outside,outsideState:outsideEffect?outsideEffect.snapshot():null,pending:!!lookEffect?.state.pending || !!outsideEffect?.state.pending || !!furnishings?.cc0?.state.pending || !!meshInterior?.summary.photoQuality.pending,crop:camera?lensCrop(lens,camera.aspect,camera.fov):null},position:{...position},eyeY:camera?.position.y,cameraPosition:camera?.position.toArray(),cameraQuaternion:camera?.quaternion.toArray(),yaw,pitch,canOccupy:home?canOccupy(position,navigationHome()):false,firstFrameMs,lastFps,rendering:{...rendering,textureMemory:sceneTextureMemory(scene,renderer),lensMemory:lensTargetMemory(rendering.lensSource)},furnishings:{...furnishings?.summary,visible:!!furnishings&&furnishingsVisible},meshInterior:meshInterior?.summary || null,bakedMesh:bakedInterior?.summary || null,bakedMeshVisible:bakedInterior?.group.visible || false,wideView:$('wide-view').checked,cameraFov:camera?.fov,horizontalFov:camera?horizontalFov(camera.fov,camera.aspect):null,selectedRoom,roomVideoOpen:roomVideoDialog.open,scaleEstimation:home?.scaleEstimation?{...home.scaleEstimation}:null,footprintVertices:home?.floor.footprint?.length || 4,ceilingVisible:ceiling?.visible,structureVisible:structure?.visible,photoSelected:$('splat-toggle').checked,photoShown:photoDrawing&&diagnostics.splatReady,sparkVisible:spark?.visible ?? false,coverage:home?photoCoverageAt(position,home):null,idle,skippedFrames,toneMapping:renderer?.toneMapping,splatSortPending:!!(spark?.sorting || spark?.sortDirty || spark?.updateTimeoutId!==undefined)})};
window.spatialLab.entryState=()=>entryStateSummary(scene,window.spatialLab.snapshot(),$('disclosure').textContent);
// Read-only export clones the modeled structure and never changes navigation.
window.spatialLab.windowScreens=()=>(home?.meshInterior?.fixtures??[]).filter(f=>['window','living-window'].includes(f.type)).map(w=>({...windowScreenProjection(w,camera,lens),glazing:glazingScreenProjections(w,camera,lens),occluders:windowOccluderProjections(w,structure,camera,lens)}));
window.spatialLab.exportMesh=()=>exportMeshScene(structure,home);
window.spatialLab.floorVisibility=()=>visibleRoomFloor(scene,camera,home,selectedRoom,lens);
window.spatialLab.setExteriorDiagnostic=mode=>{if(!outsideEffect)throw Error('Exterior is disabled');outsideEffect.setDiagnostic(mode);requestRender(3);};
// Comparison captures rebuild the appearance at the current safe camera pose.
// This API cannot teleport the camera or change navigation geometry.
window.spatialLab.setExteriorVariant=value=>{
  if(!['published','window-context','facade-panorama','depth-layers','approved-facades','auto','auto-photo','apartment-study','window-plane-study'].includes(value))throw Error('Unknown exterior variant');
  exteriorVariant=value;createStructure();setMode(mode);requestShadowRefresh();requestRender(3);
};
window.spatialLab.setSkyVariant=value=>{
  if(!['original','clear'].includes(value))throw Error('Unknown sky variant');
  skyVariant=value;createStructure();setMode(mode);requestShadowRefresh();requestRender(3);
};
boot();
