import {t} from './tour-text.js';
import * as THREE from 'three';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
import settings from '../../configs/visual/apartment-study.json' with {type:'json'};

export function apartmentLayout(id) {
  let seed=2166136261;
  for(const c of settings.seed_salt+id)seed=Math.imul(seed^c.charCodeAt(0),16777619)>>>0;
  const initialSeed=seed,rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
  const buildings=[];
  for(let iz=-2;iz<=2;iz++)for(let ix=-2;ix<=2;ix++) {
    if((ix===0&&iz===0)||Math.hypot(ix,iz)>2.5)continue;
    const tower=rand()<.35,rotation=rand()<.5?0:Math.PI/2;
    buildings.push({x:ix*settings.grid_spacing_m+(rand()-.5)*settings.position_jitter_m*2,
      z:iz*settings.grid_spacing_m+(rand()-.5)*settings.position_jitter_m*2,
      width:tower?22:34,depth:tower?22:13,storeys:settings.storeys[Math.floor(rand()*3)],rotation,tower});
  }
  return {seed:initialSeed,buildings};
}

function facadeTexture(storeys,tower,textures) {
  const c=document.createElement('canvas');c.width=512;c.height=1024;
  const x=c.getContext('2d'),cols=tower?5:8,pad=14,dy=(c.height-38)/storeys,dx=(c.width-pad*2)/cols;
  x.fillStyle='#d6d6d0';x.fillRect(0,0,c.width,c.height);
  x.fillStyle='#ecebe5';x.fillRect(0,0,c.width,18);
  for(let row=0;row<storeys;row++)for(let col=0;col<cols;col++) {
    const px=pad+col*dx,py=22+row*dy;
    x.fillStyle=(col===0||col===cols-1)?'#b2b6b3':'#e2e0d9';x.fillRect(px-3,py-1,dx,dy);
    const grad=x.createLinearGradient(0,py,0,py+dy*.72);grad.addColorStop(0,'#586f7c');grad.addColorStop(1,'#acbfc6');
    x.fillStyle=grad;x.fillRect(px+3,py+3,dx-12,dy*.67);
    x.fillStyle='#e5e4dc';x.fillRect(px+dx*.43,py+3,2,dy*.67);
    x.fillStyle='rgba(39,49,51,.3)';x.fillRect(px+2,py+dy*.73,dx-10,3);
    x.fillStyle='#f5f1e7';x.fillRect(px,py+dy*.79,dx-6,2);
    if((row*7+col*3)%11===0){x.fillStyle='rgba(227,221,204,.65)';x.fillRect(px+5,py+4,dx*.25,dy*.59);}
  }
  x.fillStyle='#a3aaa9';x.fillRect(0,c.height-14,c.width,14);
  const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=2;textures.push(t);return t;
}

/** Fixed world geometry, few merged draw calls, no imported assets or colliders. */
export function addApartmentContext({group,home,textures,state}) {
  const f=home.floor,cx=(f.minX+f.maxX)/2,cz=(f.minZ+f.maxZ)/2,bottom=f.y-settings.ground_below_floor_m;
  const layout=apartmentLayout(home.id),buckets=new Map(),caps=[],trunks=[],leaves=[],roads=[],marks=[],cars=[];
  const add=(parts,size,pos,rotation=0)=>parts.push(new THREE.BoxGeometry(...size).rotateY(rotation).translate(...pos));
  const merged=(parts,material,name)=>{if(!parts.length)return;const mesh=new THREE.Mesh(mergeGeometries(parts),material);parts.forEach(p=>p.dispose());mesh.name=name;group.add(mesh);};
  const pavement=new THREE.Mesh(new THREE.PlaneGeometry(settings.ground_extent_m,settings.ground_extent_m),new THREE.MeshBasicMaterial({color:'#a6b09b'}));pavement.rotation.x=-Math.PI/2;pavement.position.set(cx,bottom,cz);group.add(pavement);
  for(const [i,b] of layout.buildings.entries()) {
    const h=b.storeys*settings.floor_height_m,key=b.storeys+'-'+b.tower;
    if(!buckets.has(key))buckets.set(key,{parts:[],storeys:b.storeys,tower:b.tower});
    add(buckets.get(key).parts,[b.width,h,b.depth],[cx+b.x,bottom+h/2,cz+b.z],b.rotation);
    add(caps,[b.width+.6,.5,b.depth+.6],[cx+b.x,bottom+h+.25,cz+b.z],b.rotation);
    add(caps,[5,2.4,4],[cx+b.x,bottom+h+1.7,cz+b.z]);
    add(roads,[48,.06,14],[cx+b.x,bottom+.05,cz+b.z+26]);
    for(let k=0;k<10;k++){
      const x=cx+b.x-21+k*4.3,z=cz+b.z+26;
      add(marks,[.12,.07,5.4],[x,bottom+.1,z]);
      if((i+k)%3!==0)add(cars,[1.8,1.35,4.2],[x+1.7,bottom+.75,z]);
    }
    for(let k=0;k<8;k++) {
      const x=cx+b.x-24+k*7,z=cz+b.z-24;
      add(trunks,[.45,3,.45],[x,bottom+1.5,z]);
      leaves.push(new THREE.IcosahedronGeometry(2.8,settings.tree_detail).scale(1,1.4,1).translate(x,bottom+4.3,z));
    }
  }
  for(const offset of [-138,-46,46,138]){
    add(roads,[550,.07,9],[cx,bottom+.03,cz+offset]);add(roads,[9,.07,550],[cx+offset,bottom+.03,cz]);
    for(let n=-260;n<260;n+=16){add(marks,[6,.08,.13],[cx+n,bottom+.09,cz+offset]);add(marks,[.13,.08,6],[cx+offset,bottom+.09,cz+n]);}
  }
  for(const [key,b]of buckets)merged(b.parts,new THREE.MeshStandardMaterial({map:facadeTexture(b.storeys,b.tower,textures),color:'#eceeeb',roughness:.95}),'apartment-facades-'+key);
  merged(caps,new THREE.MeshStandardMaterial({color:'#c7c9c5',roughness:1}),'apartment-roofs');
  merged(roads,new THREE.MeshBasicMaterial({color:'#858d8b'}),'neighborhood-roads');
  merged(marks,new THREE.MeshBasicMaterial({color:'#d6d6c8'}),'parking-and-road-markings');
  merged(cars,new THREE.MeshStandardMaterial({color:'#c0c4c4',roughness:.75}),'parked-cars');
  merged(trunks,new THREE.MeshBasicMaterial({color:'#777a68'}),'tree-trunks');
  merged(leaves,new THREE.MeshStandardMaterial({color:'#7d956e',roughness:1}),'tree-belts');
  const peaks=[];
  for(let i=0;i<72;i++){
    const a=i/72*Math.PI*2,b=(i+1)/72*Math.PI*2;
    const height=t=>bottom+35+18*Math.sin(t*3+layout.seed%17)+12*Math.sin(t*7);
    peaks.push(cx+Math.sin(a)*510,bottom-2,cz+Math.cos(a)*510,cx+Math.sin(a)*510,height(a),cz+Math.cos(a)*510,cx+Math.sin(b)*510,height(b),cz+Math.cos(b)*510,
      cx+Math.sin(a)*510,bottom-2,cz+Math.cos(a)*510,cx+Math.sin(b)*510,height(b),cz+Math.cos(b)*510,cx+Math.sin(b)*510,bottom-2,cz+Math.cos(b)*510);
  }
  const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(peaks,3));
  group.add(new THREE.Mesh(geo,new THREE.MeshBasicMaterial({color:'#a5b8bd',side:THREE.DoubleSide})));
  state.apartmentStudy={seed:layout.seed,buildings:layout.buildings,groundBelowFloor:settings.ground_below_floor_m,externalAssetBytes:0,source:settings.source,license:settings.license};
  state.variant='apartment-study';state.farClip=settings.far_clip_m;state.disclosure=t('apartmentScenery');return layout;
}
