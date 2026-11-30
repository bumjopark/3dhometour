import * as THREE from 'three';
import {installSkyMask,skyShaderUniforms,skyShaderDeclarations} from './clear-sky.js';

// One fixed panorama surface per facade, shared by every window on that face.
// The texture contains only observed pixels. Transparent regions expose the
// independent illustrative city and sky; the camera never drags the scenery.
export function addFacadePanorama({group,home,windows,spec,load,onDirty,skyVariant='original',skyCenter}) {
  if(spec.layers?.length){
    const effects=spec.layers.map((layer,i)=>addFacadePanorama({group,home,windows,spec:{...spec,...layer,layers:null,colourFieldUrl:layer.colourFieldUrl??null,layerIndex:i},load,onDirty,skyVariant,skyCenter}));
    return {state:{...effects[0].state,kind:'depth-layered-panorama',radius:Math.min(...effects.map(e=>e.state.radius)),layers:effects.map(e=>e.state),metricDepthVerified:false},
      setDiagnostic(mode){effects.forEach(e=>e.setDiagnostic(mode));}};
  }
  if(!windows.length||windows.length>16)throw Error('A facade needs1..16 window portals');
  const angle=spec.rotationY||0,normal=new THREE.Vector3(Math.sin(angle),0,Math.cos(angle));
  const tangent=new THREE.Vector3(Math.cos(angle),0,-Math.sin(angle));
  const anchor=new THREE.Vector3(spec.anchor[0],home.floor.y+home.eyeHeight,spec.anchor[1]);
  const material=new THREE.MeshBasicMaterial({transparent:true,depthWrite:false,side:THREE.BackSide,toneMapped:false});
  const mesh=new THREE.Mesh(new THREE.SphereGeometry(spec.radius||55,48,32),material);
  mesh.position.copy(anchor);mesh.renderOrder=spec.layerIndex===undefined?-5:-7+spec.layerIndex;mesh.visible=false;group.add(mesh);
  const sky=installSkyMask({material,spec,variant:skyVariant,load,center:skyCenter});
  const clearBackdrop=skyVariant==='clear'&&!!spec.colourFieldUrl;
  const diagnostic={value:0},backdrop={value:null};let loaded=false,backgroundLoaded=!spec.colourFieldUrl;
  material.customProgramCacheKey=()=> 'facade-cylindrical-panorama-v2-'+windows.length+'-'+!!spec.colourFieldUrl+'-'+(spec.layerIndex>0?'foreground':'base')+'-'+skyVariant;
  material.onBeforeCompile=shader=>{
    if(sky){Object.assign(shader.uniforms,sky.uniforms);shader.fragmentShader=sky.declarations+'\n'+shader.fragmentShader;}
    else if(clearBackdrop){Object.assign(shader.uniforms,skyShaderUniforms(skyCenter));shader.fragmentShader=skyShaderDeclarations+'\n'+shader.fragmentShader;}
    Object.assign(shader.uniforms,{panNormal:{value:normal},panTangent:{value:tangent},panAnchor:{value:anchor},
      panPhi:{value:new THREE.Vector2(...spec.phiBounds)},panVertical:{value:new THREE.Vector2(...spec.verticalBounds)},
      panCenters:{value:windows.map(w=>new THREE.Vector3(...w.position))},panSizes:{value:windows.map(w=>new THREE.Vector2(w.size[0]/2,w.size[1]/2))},panDiagnostic:diagnostic,panBackdrop:backdrop});
    shader.vertexShader='varying vec3 panWorld;\n'+shader.vertexShader.replace('#include <project_vertex>','#include <project_vertex>\npanWorld=(modelMatrix*vec4(transformed,1.)).xyz;');
    shader.fragmentShader=`varying vec3 panWorld;
uniform vec3 panNormal,panTangent,panAnchor,panCenters[${windows.length}];
uniform vec2 panPhi,panVertical,panSizes[${windows.length}];
uniform int panDiagnostic;uniform sampler2D panBackdrop;\n`+shader.fragmentShader;
    shader.fragmentShader=shader.fragmentShader.replace('#include <clipping_planes_fragment>',`#include <clipping_planes_fragment>
vec3 panRay=panWorld-cameraPosition;float panDen=dot(panRay,panNormal);bool panPortal=false;
if(abs(panDen)<.00001)discard;
for(int i=0;i<${windows.length};i++){
  float crossing=dot(panCenters[i]-cameraPosition,panNormal)/panDen;
  vec3 hit=cameraPosition+crossing*panRay-panCenters[i];
  if(crossing>0.&&crossing<1.&&abs(dot(hit,panTangent))<=panSizes[i].x&&abs(hit.y)<=panSizes[i].y)panPortal=true;
}
if(!panPortal)discard;
vec3 panDirection=panWorld-panAnchor;
float panForward=-dot(panDirection,panNormal);
float panAngle=atan(dot(panDirection,panTangent),panForward);
float panElevation=panDirection.y/max(.001,length(panDirection.xz));
vec2 panUV=vec2((panAngle-panPhi.x)/(panPhi.y-panPhi.x),(panVertical.y+panElevation)/(panVertical.y-panVertical.x));
bool insidePhoto=panUV.x>=0.&&panUV.x<=1.&&panUV.y>=0.&&panUV.y<=1.;
${spec.colourFieldUrl?'if(panUV.x<-.4||panUV.x>1.4||panUV.y<-.4||panUV.y>1.4)discard;':'if(!insidePhoto)discard;'}`);
    shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',`vec4 observed=insidePhoto?texture2D(map,panUV):vec4(0.);
${sky?'observed.rgb=mix(observed.rgb,clearSkyColour(panWorld),insidePhoto?texture2D(clearSkyMask,panUV).r:0.);':''}
${spec.colourFieldUrl?`vec3 backdropColour=texture2D(panBackdrop,clamp(panUV,0.,1.)).rgb;
${clearBackdrop?'if(panElevation>0.)backdropColour=clearSkyColour(panWorld);':''}
vec2 edgeDistance=min(panUV+vec2(.4),vec2(1.4)-panUV);
float fieldAlpha=smoothstep(0.,.4,min(edgeDistance.x,edgeDistance.y));
diffuseColor*=vec4(mix(backdropColour,observed.rgb,panDiagnostic==2?0.:observed.a),fieldAlpha);`:'diffuseColor*=observed;'}
if(panDiagnostic==1){if(!insidePhoto)discard;diffuseColor=${spec.layerIndex>0?'vec4(1.,1.,1.,observed.a)':'vec4(1.,observed.a,1.,1.)'};}`);
  };
  const sync=()=>{mesh.visible=loaded&&backgroundLoaded&&(diagnostic.value!==2||!!spec.colourFieldUrl);};
  load(new THREE.TextureLoader(),spec.url,texture=>{texture.colorSpace=THREE.SRGBColorSpace;material.map=texture;material.needsUpdate=true;loaded=true;sync();});
  if(spec.colourFieldUrl)load(new THREE.TextureLoader(),spec.colourFieldUrl,texture=>{texture.colorSpace=THREE.SRGBColorSpace;backdrop.value=texture;backgroundLoaded=true;sync();});
  return {state:{kind:'facade-panorama',windows:windows.map(w=>w.id),anchor:anchor.toArray(),radius:spec.radius||55,source:spec.source,sameUnit:spec.sameUnit,
    angularSpanDegrees:spec.angularSpanDegrees,measuredLayout:false,horizonStatus:spec.horizonStatus},
    setDiagnostic(mode){diagnostic.value={full:0,alpha:1,fallback:2}[mode];sync();onDirty();}};
}
