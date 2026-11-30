import * as THREE from 'three';

// These are appearance guides in the source photograph, not surveyed buildings.
// Geometry stays in world coordinates and never follows the viewer.
export function facadeGeometry(home, win, projection, building, groundBelowFloor) {
  const a=win.rotationY || 0,n=[Math.sin(a),Math.cos(a)],t=[Math.cos(a),-Math.sin(a)];
  const anchor=projection.anchor || [win.position[0],win.position[2]];
  const distance=building.distance ?? 48,depth=building.depth ?? 9;
  const width=(building.right-building.left)*2*projection.tanHorizontal*distance;
  const offset=((building.left+building.right)/2-.5)*2*projection.tanHorizontal*distance;
  const bottom=home.floor.y-groundBelowFloor;
  const top=home.floor.y+home.eyeHeight+(building.top-(projection.horizonUV ?? .5))*2*projection.tanVertical*distance;
  if(![width,top,bottom,distance,depth].every(Number.isFinite) || width<=0 || width>160 || top<=bottom || top-bottom>200 || distance<=depth/2)throw Error('Invalid illustrative facade');
  return {position:[anchor[0]+t[0]*offset-n[0]*(distance+depth/2),(top+bottom)/2,anchor[1]+t[1]*offset-n[1]*(distance+depth/2)],size:[width,top-bottom,depth],rotationY:a,top,bottom};
}

function windowPortal(material,win) {
  material.customProgramCacheKey=()=> 'fixed-exterior-context-portal';
  material.onBeforeCompile=shader=>{
    const a=win.rotationY || 0;
    Object.assign(shader.uniforms,{contextCenter:{value:new THREE.Vector3(...win.position)},contextNormal:{value:new THREE.Vector3(Math.sin(a),0,Math.cos(a))},contextTangent:{value:new THREE.Vector3(Math.cos(a),0,-Math.sin(a))},contextSize:{value:new THREE.Vector2(win.size[0]/2,win.size[1]/2)}});
    shader.vertexShader='varying vec3 contextWorld;\n'+shader.vertexShader.replace('#include <project_vertex>','#include <project_vertex>\ncontextWorld=(modelMatrix*vec4(transformed,1.)).xyz;');
    shader.fragmentShader='varying vec3 contextWorld;uniform vec3 contextCenter,contextNormal,contextTangent;uniform vec2 contextSize;\n'+shader.fragmentShader.replace('#include <clipping_planes_fragment>',`#include <clipping_planes_fragment>
      vec3 contextRay=contextWorld-cameraPosition;float contextDen=dot(contextRay,contextNormal);
      if(abs(contextDen)<.00001)discard;
      float contextCrossing=dot(contextCenter-cameraPosition,contextNormal)/contextDen;
      vec3 contextHit=cameraPosition+contextCrossing*contextRay-contextCenter;
      if(contextCrossing<=0. || contextCrossing>=1. || abs(dot(contextHit,contextTangent))>contextSize.x || abs(contextHit.y)>contextSize.y)discard;`);
  };
}

function facadeTexture(building,height) {
  const canvas=document.createElement('canvas');canvas.width=192;canvas.height=384;
  const c=canvas.getContext('2d'),floors=building.floors || Math.max(4,Math.round(height/3)),columns=building.columns || 5;
  c.fillStyle=building.wall;c.fillRect(0,0,192,384);
  const row=384/floors,col=192/columns;
  for(let y=0;y<floors;y++)for(let x=0;x<columns;x++) {
    c.fillStyle=building.windows;c.fillRect(x*col+col*.22,y*row+row*.2,col*.56,row*.58);
    c.fillStyle=building.bands || building.wall;c.fillRect(x*col,y*row+row*.88,col,Math.max(1,row*.08));
  }
  const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;texture.anisotropy=4;return texture;
}

export function facadeTextureRepeat(shape,spec) {
  if(!spec.physicalPitch)return spec.repeat;
  const [pitchX,pitchY]=spec.physicalPitch,[columns,floors]=spec.patternCells;
  if(![pitchX,pitchY,columns,floors].every(v=>Number.isFinite(v)&&v>0))throw Error('Invalid illustrative facade texture pitch');
  return [shape.size[0]/pitchX/columns,shape.size[1]/pitchY/floors];
}

export function addExteriorContext({group,home,window:win,projection,profile,groundBelowFloor,textures,load}) {
  const summary=[];
  if(profile.sky) {
    const material=new THREE.MeshBasicMaterial({side:THREE.BackSide,depthWrite:false,toneMapped:false});windowPortal(material,win);
    const previous=material.onBeforeCompile;
    material.customProgramCacheKey=()=> 'fixed-context-sky';
    material.onBeforeCompile=shader=>{
      previous(shader);shader.uniforms.contextSkyTop={value:new THREE.Color(profile.sky.top)};shader.uniforms.contextSkyHorizon={value:new THREE.Color(profile.sky.horizon)};
      shader.uniforms.contextSkyCenter={value:new THREE.Vector3((home.floor.minX+home.floor.maxX)/2,home.floor.y+home.eyeHeight,(home.floor.minZ+home.floor.maxZ)/2)};
      shader.fragmentShader='uniform vec3 contextSkyTop,contextSkyHorizon,contextSkyCenter;\n'+shader.fragmentShader.replace('#include <map_fragment>',`#include <map_fragment>
        float skyY=smoothstep(-.1,.65,normalize(contextWorld-contextSkyCenter).y);
        diffuseColor.rgb=mix(contextSkyHorizon,contextSkyTop,skyY);`);
    };
    const sky=new THREE.Mesh(new THREE.SphereGeometry(74,24,16),material);sky.position.set((home.floor.minX+home.floor.maxX)/2,home.floor.y+home.eyeHeight,(home.floor.minZ+home.floor.maxZ)/2);sky.renderOrder=-95;group.add(sky);
  }
  for(const building of profile.buildings) {
    const shape=facadeGeometry(home,win,projection,building,groundBelowFloor),texture=facadeTexture(building,shape.size[1]);textures.push(texture);
    // Context is an illustrative underlay. It must not occlude the observed
    // photo layer when an assumed facade distance is nearer than its support.
    const material=new THREE.MeshBasicMaterial({map:texture,toneMapped:false,depthWrite:false});windowPortal(material,win);
    if(building.facadeTile)load(new THREE.TextureLoader(),building.facadeTile.url,t=>{
      t.colorSpace=THREE.SRGBColorSpace;t.wrapS=t.wrapT=THREE.RepeatWrapping;t.anisotropy=4;
      t.repeat.fromArray(facadeTextureRepeat(shape,building.facadeTile));t.offset.fromArray(building.facadeTile.offset);
      material.map=t;material.needsUpdate=true;
    });
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(...shape.size),material);mesh.position.fromArray(shape.position);mesh.rotation.y=shape.rotationY;mesh.renderOrder=-80;group.add(mesh);
    const roofMaterial=new THREE.MeshBasicMaterial({color:building.roofColor || building.bands || building.wall,toneMapped:false,depthWrite:false});windowPortal(roofMaterial,win);
    const cap=new THREE.Mesh(new THREE.BoxGeometry(shape.size[0]+.2,.45,shape.size[2]+.2),roofMaterial);cap.position.set(shape.position[0],shape.top+.225,shape.position[2]);cap.rotation.y=shape.rotationY;cap.renderOrder=-79;group.add(cap);
    if(building.roof==='stepped') {
      const core=new THREE.Mesh(new THREE.BoxGeometry(shape.size[0]*.34,2,shape.size[2]*.5),roofMaterial);core.position.set(shape.position[0],shape.top+1.4,shape.position[2]);core.rotation.y=shape.rotationY;core.renderOrder=-79;group.add(core);
    }
    summary.push({...shape,floors:building.floors || Math.round(shape.size[1]/3),wall:building.wall,windows:building.windows,roof:building.roof || 'flat',repeatedObservedTile:building.facadeTile?.url || null,tileRepeat:building.facadeTile?facadeTextureRepeat(shape,building.facadeTile):null});
  }
  return {window:win.id,buildings:summary,measuredLayout:false,basis:profile.basis};
}
