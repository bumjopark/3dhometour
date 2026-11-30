import * as THREE from 'three';
import settings from '../../configs/visual/clear-sky-settings.json' with {type:'json'};
import masks from '../../configs/visual/clear-sky-assets.json' with {type:'json'};
export const parseSky=value=>value==='original'?'original':value==='clear'?'clear':settings.enabled_by_default?'clear':'original';
export const clearSkySettings=settings;
// Default and URL comparison share masks; source photographs are never modified.
export const skyMaskFor=(url,variant)=>variant==='clear'?masks.assets[url]:undefined;
export function skyShaderUniforms(center){return {clearSkyTop:{value:new THREE.Color(settings.top)},clearSkyHorizon:{value:new THREE.Color(settings.horizon)},clearSkyCenter:{value:center}};}
export const skyShaderDeclarations=`uniform vec3 clearSkyTop,clearSkyHorizon,clearSkyCenter;
vec3 clearSkyColour(vec3 point){float h=smoothstep(${settings.gradient_low},${settings.gradient_high},normalize(point-clearSkyCenter).y);return mix(clearSkyHorizon,clearSkyTop,h);}`;
export function installSkyMask({material,spec,variant,load,center}){
  const asset=skyMaskFor(spec.url,variant)??(variant==='clear'?spec.skyMask:undefined);if(!asset?.maskUrl)return null;
  const mask={value:null};load(new THREE.TextureLoader(),asset.maskUrl,t=>{t.colorSpace=THREE.NoColorSpace;mask.value=t;material.needsUpdate=true;});
  return {uniforms:{...skyShaderUniforms(center),clearSkyMask:mask},declarations:skyShaderDeclarations+'\nuniform sampler2D clearSkyMask;',classification:asset.classification};
}
