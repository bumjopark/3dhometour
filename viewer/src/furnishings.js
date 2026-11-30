import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { FURNISHING_CATALOG } from './furnishing-catalog.js';
import { upgradeFurnishings } from './cc0-furnishings.js';
import wardrobe from '../../configs/visual/wardrobe.json' with {type:'json'};
import bathroomGlass from '../../configs/visual/bathroom-glass.json' with {type:'json'};

// Geometry is shared by every placement and every house; no downloaded models/textures.
const prototypes=new Map();
const material=new THREE.MeshStandardMaterial({vertexColors:true,roughness:.72});
const glassMaterial=new THREE.MeshPhysicalMaterial({color:bathroomGlass.color,opacity:bathroomGlass.opacity,
  roughness:bathroomGlass.roughness,metalness:bathroomGlass.metalness,clearcoat:bathroomGlass.clearcoat,
  clearcoatRoughness:bathroomGlass.clearcoatRoughness,ior:bathroomGlass.ior,
  transparent:true,depthWrite:false,side:THREE.DoubleSide});
const palette={wood:'#b98f64',oak:'#cfb48b',white:'#f3eee4',dark:'#35434a',steel:'#9daeb2',cloth:'#91a7a0',blue:'#b9d6df'};
function prototype(kind,wardrobeStyle=wardrobe.default_style,transparentShower=false,study=false) {
  const isWardrobe=['wardrobe','wardrobe-narrow'].includes(kind);
  const isGlass=transparentShower&&['shower','shower-compact'].includes(kind);
  const key=(isWardrobe ? kind+':'+wardrobeStyle : kind)+(isGlass?':glass':'')+(study?':study':'');
  if(prototypes.has(key))return prototypes.get(key);
  const {size:[w,h,d],elevation=0}=FURNISHING_CATALOG[kind],parts=[];
  function add(g,p,color,rotation=[0,0,0]) {
    if(g.index){const old=g;g=g.toNonIndexed();old.dispose();}
    g.deleteAttribute('uv');g.rotateX(rotation[0]);g.rotateY(rotation[1]);g.rotateZ(rotation[2]);g.translate(...p);
    const c=new THREE.Color(palette[color] || color),colors=new Float32Array(g.attributes.position.count*3);
    for(let i=0;i<colors.length;i+=3){const y=g.attributes.position.getY(i/3),ny=g.attributes.normal.getY(i/3);const shade=study?Math.min(1,.83+.14*Math.max(0,ny)+.03*Math.min(1,y)):1;colors[i]=c.r*shade;colors[i+1]=c.g*shade;colors[i+2]=c.b*shade;}
    g.setAttribute('color',new THREE.BufferAttribute(colors,3));parts.push(g);
  }
  const box=(s,p,c='white',r=.008)=>add(r?new RoundedBoxGeometry(...s,study?3:1,Math.min(r,...s.map(v=>v/4))):new THREE.BoxGeometry(...s),p,c);
  const cyl=(radius,length,p,c='steel',rotation=[0,0,0])=>add(new THREE.CylinderGeometry(radius,radius,length,16),p,c,rotation);
  function legs(width,depth,height,offsetZ=0){for(const x of [-1,1])for(const z of [-1,1])box([.045,height,.045],[x*(width/2-.065),height/2,offsetZ+z*(depth/2-.065)],'wood');}
  function cupboard(width,height,depth,bottom=0) {
    box([width,height-.1,depth],[0,bottom+(height+.1)/2,0],'white');
    box([width-.06,.1,depth-.06],[0,bottom+.05,0],'dark');
    const n=Math.max(1,Math.round(width/.5));
    for(let i=0;i<n;i++) {const x=-width/2+(i+.5)*width/n;
      box([width/n-.012,height-.13,.018],[x,bottom+(height+.1)/2,depth/2-.009],'white');
      box([.08,.012,.015],[x,bottom+height-.09,depth/2-.01],'steel');
    }
  }
  function bowl(width,depth,bottom,top,rim=.035) {
    // Open ceramic shell: sloping inner walls, visible depth, no water plane.
    const profile=[[0,bottom],[.62,bottom],[.78,bottom+.035],[.92,top-.035],[.94,top],[1,top],[1,top-.035],[.86,bottom-.04],[0,bottom-.04]];
    const g=new THREE.LatheGeometry(profile.toReversed().map(([r,y])=>new THREE.Vector2(r,y)),40);
    g.scale(width/2,1,depth/2);add(g,[0,0,0],'white');
    cyl(.019,.004,[0,bottom+.003,0],'steel');
  }
  if(kind.endsWith('door')) {
    box([w,h,d*.65],[0,h/2,0],kind==='entry-door'?'dark':'oak');
    for(const x of [-1,1])box([.024,h,.012],[x*(w/2-.02),h/2,d*.4],'wood');
    box([w-.04,.024,.012],[0,h-.02,d*.4],'wood');
    box([.025,.12,.015],[w*.35,1.0,d*.38],'steel');
    box([.09,.018,.015],[w*.31,1.02,d*.3],'steel');
    if(kind==='entry-door'){box([.055,.14,.014],[w*.34,1.26,d*.4],'steel');cyl(.009,.01,[0,1.55,d*.36],'steel',[Math.PI/2,0,0]);}
  } else if(isWardrobe && wardrobeStyle!=='simple') {
    // A recessed carcass exposes real door gaps. Every detail, including the
    // handles and crown, stays inside the original collider's full footprint.
    box([w,h-.1,d-.055],[0,(h+.1)/2,-.0275],wardrobe.body);
    box([w-.05,.1,d-.05],[0,.05,-.01],wardrobe.plinth);
    box([w,wardrobe.crown_height,d],[0,h-wardrobe.crown_height/2,0],wardrobe.body);
    const n=2,step=(w-.032)/n,bottom=.12,top=h-.065,dh=top-bottom;
    for(let i=0;i<n;i++) {
      const x=(i-.5)*step,dw=step-wardrobe.door_gap;
      box([dw,dh,.027],[x,(top+bottom)/2,d/2-.04],wardrobe.door);
      box([dw-.06,dh-.1,.008],[x,(top+bottom)/2,d/2-.023],wardrobe.inset);
      box([dw-.078,dh-.12,.007],[x,(top+bottom)/2,d/2-.018],wardrobe.door);
      const hx=(i===0?-1:1)*.035;
      box([.016,wardrobe.handle_height,.02],[hx,1.02,d/2-.01],wardrobe.handle,.004);
    }
    box([w-.024,.03,d-.018],[0,.115,-.002],wardrobe.body);
  } else if(['shoe-cabinet','wardrobe','wardrobe-narrow','living-cabinet','base-cabinet','upper-cabinet'].includes(kind)) {
    cupboard(w,h,d,elevation);
  } else if(kind==='countertop') {
    box([w,h,d],[0,elevation+h/2,0],'oak');
  } else if(['sink-unit','cooktop-unit'].includes(kind)) {
    cupboard(w,h-.03,d-.025);box([w,.03,d],[0,h-.015,0],'oak');
    if(kind==='sink-unit') {
      box([w*.6,.012,d*.64],[0,h+.003,-.02],'steel');box([w*.5,.013,d*.52],[0,h+.01,-.02],'dark');
      // Tap fits within the documented full height, with the bowl below it.
      cyl(.018,.16,[0,h-.08,-d*.35]);box([.025,.025,.12],[0,h-.025,-d*.26],'steel');
    } else {box([w*.84,.012,d*.8],[0,h-.005,0],'dark');for(const x of [-1,1])for(const z of [-1,1])cyl(.075,.005,[x*.14,h+.003,z*.14],'steel');}
  } else if(kind==='fridge') {
    box([w,h,d],[0,h/2,0],'white',.025);
    for(const x of [-1,1]) {box([w/2-.012,h*.64,.025],[x*w/4,h*.67,d/2-.013],'white');box([.018,.42,.02],[x*.025,1.12,d/2-.01],'steel');}
    box([w-.018,.012,.02],[0,h*.34,d/2-.01],'steel');
  } else if(['washer','dryer'].includes(kind)) {
    box([w,h,d],[0,h/2,0],'white',.02);cyl(.215,.014,[0,h*.46,d/2-.009],'steel',[Math.PI/2,0,0]);
    cyl(.174,.018,[0,h*.46,d/2-.009],'dark',[Math.PI/2,0,0]);cyl(.14,.02,[0,h*.46,d/2-.011],'blue',[Math.PI/2,0,0]);
    box([w-.05,.11,.014],[0,h-.085,d/2-.01],'steel');cyl(.028,.018,[-.14,h-.084,d/2-.01],'dark',[Math.PI/2,0,0]);
  } else if(kind==='toilet') {
    box([w*.85,.42,.22],[0,.54,-d/2+.11],'white',.04);
    if(study){bowl(w-.02,d*.72,.27,.47);box([.065,.007,.035],[0,.752,-d/2+.11],'steel');}
    else{const b=new THREE.SphereGeometry(1,16,10);b.scale(w/2,.18,.26);add(b,[0,.36,.08],'white');}
    const seat=new THREE.TorusGeometry(.15,.025,8,24);seat.scale(1,1.32,1);add(seat,[0,.49,.08],'white',[-Math.PI/2,0,0]);
    box([.26,.3,.4],[0,.17,0],'white',.08);
  } else if(kind==='basin') {
    cupboard(w,study?.65:.75,d);
    if(study){bowl(w-.015,d-.015,.69,.83);cyl(.016,.16,[0,.77,-d*.39]);box([.022,.022,.11],[0,.84,-d*.27],'steel');}
    else{box([w,.1,d],[0,.8,0],'white',.035);box([w*.7,.012,d*.62],[0,.849,.015],'blue',.04);cyl(.016,.11,[0,.79,-d*.36]);}
  } else if(kind==='bathtub') {
    if(study){
      // Flat outer apron with an elliptical recessed bowl inside the same footprint.
      box([w,.11,d],[0,.055,0],'white',.035);
      for(const z of [-1,1])box([w,.4,.035],[0,.3,z*(d-.035)/2],'white',.012);
      for(const x of [-1,1])box([.035,.4,d],[x*(w-.035)/2,.3,0],'white',.012);
      bowl(w-.10,d-.10,.16,.515);
      cyl(.018,.13,[-w*.35,.45,-d*.36],'steel');
    }else {box([w,.47,d],[0,.235,0],'white',.06);box([w-.13,.015,d-.13],[0,.48,0],'blue',.05);}
    for(const z of [-1,1])box([w,.075,.065],[0,h-.038,z*(d-.065)/2],'white');
    for(const x of [-1,1])box([.065,.075,d],[x*(w-.065)/2,h-.038,0],'white');
  } else if(kind==='shower'||kind==='shower-compact') {
    box([w,.06,d],[0,.03,0],'white');
    for(const x of [-1,1])box([.02,h,.02],[x*(w-.02)/2,h/2,d/2-.01],'steel');
    if(!isGlass)box([w-.04,h-.1,.012],[0,h/2,d/2-.02],'blue');
    box([.018,h-.18,.018],[w/2-.04,h/2,-d/2+.05],'steel');
    cyl(.085,.015,[w/2-.12,h-.15,-d/2+.18],'steel');
  } else if(kind.startsWith('bed-')) {
    box([w,.28,d],[0,.22,0],'wood',.03);box([w-.1,.2,d-.1],[0,.46,.015],'white',.06);
    box([w,h,.075],[0,h/2,-d/2+.038],'oak',.02);
    box([w-.12,.035,d*.59],[0,.57,d*.15],'cloth',.025);
    const n=kind==='bed-queen'?2:1;for(let i=0;i<n;i++)box([w/n-.18,.1,.37],[(i-(n-1)/2)*w/n,.6,-d*.31],'white',.045);
  } else if(kind==='sofa') {
    box([w,.22,d],[0,.22,0],'cloth',.06);box([w,h-.25,.18],[0,(h+.25)/2,-d/2+.09],'cloth',.07);
    for(const x of [-1,1])box([.18,.5,d],[x*(w-.18)/2,.43,0],'cloth',.06);
    for(let i=0;i<3;i++){box([(w-.4)/3-.015,.18,d-.22],[(i-1)*(w-.4)/3,.42,.08],'#afc0b4',.05);box([.54,.32,.15],[(i-1)*.6,.62,-.2],i===1?'oak':'#e6ded0',.06);}
  } else if(kind==='tv-console') {
    cupboard(w,.38,d);box([1.3,.73,.035],[0,.86,0],'dark');box([1.24,.66,.005],[0,.86,.019],study?'#172328':'#526d77',0);box([.38,.035,.22],[0,.41,0],'dark');box([.035,.17,.035],[0,.47,0],'dark');
  } else if(kind==='dining-four') {
    legs(1.18,.74,.72);box([1.18,.035,.74],[0,.738,0],'oak',.025);
    for(const x of [-.33,.33])for(const z of [-.55,.55]) {
      box([.4,.05,.4],[x,.45,z],'oak');box([.4,.4,.035],[x,.65,z+Math.sign(z)*.19],'cloth');
      for(const dx of [-.15,.15])for(const dz of [-.15,.15])box([.035,.43,.035],[x+dx,.215,z+dz],'wood');
    }
  } else if(kind==='desk') {
    legs(1,.6,.715,-.225);box([1,.035,.6],[0,.733,-.225],'oak');
    box([.4,.05,.38],[0,.44,.3],'cloth');box([.4,.28,.035],[0,.6,.49],'cloth');legs(.4,.35,.415,.3);
  }
  if(study){
    if(kind==='sofa'){for(const x of [-1,1])for(const z of [-1,1])cyl(.023,.15,[x*(w/2-.12),.075,z*(d/2-.1)],'dark');for(const x of [-.33,.33])box([.007,.008,d-.28],[x,.515,.08],'#8fa398',.002);}
    if(kind.startsWith('bed-')){for(let i=0;i<7;i++)box([w-.18,.007,.006],[0,.591,-d*.12+i*.17],'#849b94',.002);}
    if(kind==='dining-four'){for(const x of [-.33,.33])for(const z of [-.55,.55])box([.36,.035,.36],[x,.488,z],'#b9b7a7',.015);}
    if(kind==='fridge'){box([w-.1,.025,.008],[0,.17,d/2-.008],'dark',.002);box([.07,.14,.009],[.12,1.33,d/2-.006],'dark',.002);}
    if(isWardrobe){for(const x of [-1,1])box([w/2-.07,.012,.008],[x*w/4,.2,d/2-.014],'#c9c7bd',.002);}
  }
  const geometry=mergeGeometries(parts);parts.forEach(g=>g.dispose());
  const mesh=new THREE.Mesh(geometry,material);mesh.castShadow=mesh.receiveShadow=true;
  if(isGlass){
    const pane=new THREE.Mesh(new THREE.BoxGeometry(w-.04,h-.1,.012),glassMaterial);
    pane.name='shower-glass';pane.position.set(0,h/2,d/2-.02);
    pane.castShadow=false;pane.receiveShadow=false;mesh.add(pane);
  }
  prototypes.set(key,mesh);return mesh;
}
export function createFurnishings(home,parent,{variant='default',wardrobeStyle=wardrobe.default_style,study=false,onDirty=()=>{}}={}) {
  const group=new THREE.Group();group.name='example-furnishings';group.userData.exportRole='example-not-reconstructed';parent.add(group);
  let triangles=0;
  for(const item of home.furnishings || []) {
    const mesh=prototype(item.kind,wardrobeStyle,Boolean(home.automation),study).clone();mesh.name=item.id;mesh.position.set(item.x,home.floor.y+.04,item.z);mesh.rotation.y=item.rotation;
    mesh.userData.furnishingId=item.id;group.add(mesh);
    mesh.traverse(n=>{if(n.isMesh)triangles+=(n.geometry.index?.count??n.geometry.attributes.position.count)/3;});
  }
  const summary={count:group.children.length,triangles,sharedKinds:prototypes.size,reconstructed:false};
  const cc0=variant==='cc0'?upgradeFurnishings(home,group,{onDirty:()=>{
    let total=0;group.traverse(n=>{if(n.isMesh)total+=(n.geometry.index?.count || n.geometry.attributes.position.count)/3;});summary.triangles=total;onDirty();
  }}):null;
  return {group,summary,cc0,dispose(){cc0?.dispose();group.removeFromParent();}};
}
