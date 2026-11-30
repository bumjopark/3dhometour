import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import photoQualityConfig from '../../configs/visual/photo-quality.json' with {type:'json'};
import photoSurfaceConfig from '../../configs/visual/photo-surface-rendering.json' with {type:'json'};

// Explicit, view-independent surfaces. All placement and material estimates are
// declared in the versioned home data; this module never invents furniture.
export function createMeshInterior(home, parent, { onDirty = () => {}, photoQuality = true } = {}) {
  const spec = home.meshInterior;
  if (!spec) return null;
  const group = new THREE.Group(), ceilingDetails = new THREE.Group();
  group.name = 'observed-interior-mesh'; group.add(ceilingDetails); parent.add(group);
  const resources = new Set(), textures = new Set();
  const loader = new THREE.TextureLoader();
  let disposed = false;
  let qualityPanels = 0;
  const qualityState={pending:0,errors:[]};
  const makeMaterial = (value = {}, fallback = '#d0cfca') => {
    const material = new THREE.MeshStandardMaterial({ color: value.color || fallback,
      roughness: value.roughness ?? 0.7, metalness: value.metalness ?? 0 });
    resources.add(material);
    if (value.textureUrl) {
      const texture = loader.load(value.textureUrl, () => { if (!disposed) onDirty(); });
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
      texture.repeat.fromArray(value.textureRepeat || [1, 1]);
      texture.anisotropy = 4;
      material.map = texture; textures.add(texture);
      material.userData.textureMeters=value.textureMeters || null;
      if(value.textureMeters)texture.repeat.set(1,1);
    }
    return material;
  };
  const dark = makeMaterial({ color: '#282b2b', roughness: 0.85 });
  const steel = makeMaterial({ color: '#b8bec0', metalness: 0.75, roughness: 0.27 });
  const white = makeMaterial({ color: '#e5e2da', roughness: 0.55 });
  const recess = makeMaterial({ color: '#414849', metalness: 0.45, roughness: 0.4 });
  const addBox = (target, size, pos, material, bevel = 0) => {
    const geometry = bevel > 0 ? new RoundedBoxGeometry(...size, 2, Math.min(bevel, ...size.map(v => v / 3))) : new THREE.BoxGeometry(...size);
    if(material.userData.textureMeters) {
      // Uniform physical texture scale on every face, including pieces around
      // the sink opening. The metre scale is a declared modeling assumption.
      const p=geometry.attributes.position,n=geometry.attributes.normal,uv=geometry.attributes.uv,s=material.userData.textureMeters;
      for(let i=0;i<p.count;i++) {
        const x=p.getX(i)+pos[0],y=p.getY(i)+pos[1],z=p.getZ(i)+pos[2];
        const nx=Math.abs(n.getX(i)),ny=Math.abs(n.getY(i)),nz=Math.abs(n.getZ(i));
        if(ny>=nx&&ny>=nz)uv.setXY(i,x/s,z/s);
        else if(nx>=nz)uv.setXY(i,z/s,y/s);
        else uv.setXY(i,x/s,y/s);
      }
    }
    const mesh = new THREE.Mesh(geometry, material); mesh.position.fromArray(pos);
    mesh.castShadow = mesh.receiveShadow = true; target.add(mesh); return mesh;
  };
  const cylinder = (target, radius, length, pos, material, rotation = [0, 0, 0]) => {
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, length, 16), material);
    mesh.position.fromArray(pos); mesh.rotation.fromArray(rotation);
    mesh.castShadow = mesh.receiveShadow = true; target.add(mesh); return mesh;
  };

  // Coplanar floor finish with consistent world-space scale; no colored room
  // patches in the mesh version. This is a material approximation, not a scan.
  const finish = spec.surfaces?.floor || { color: '#c5bba7', roughness: 0.65 };
  const floorMaterial = makeMaterial(finish);
  const floorShape = new THREE.Shape();
  const f = home.floor, footprint = f.footprint || [[f.minX,f.minZ],[f.maxX,f.minZ],[f.maxX,f.maxZ],[f.minX,f.maxZ]];
  let floorOcclusion;
  if(spec.contactOcclusion) {
    // An explicitly approximate static contact-occlusion texture. It depends
    // on wall/furniture footprints, never on camera direction or source photos.
    const canvas=document.createElement('canvas');canvas.width=canvas.height=512;
    const ctx=canvas.getContext('2d'),sx=512/(f.maxX-f.minX),sz=512/(f.maxZ-f.minZ);
    ctx.fillStyle='white';ctx.fillRect(0,0,512,512);
    ctx.shadowColor='rgba(0,0,0,0.52)';ctx.shadowBlur=7;ctx.fillStyle='#777777';
    const solids=[...(home.obstacles||[]).map(o=>o.bounds),...home.walls.map(w=>[Math.min(w.from[0],w.to[0])-w.thickness/2,Math.min(w.from[1],w.to[1])-w.thickness/2,Math.max(w.from[0],w.to[0])+w.thickness/2,Math.max(w.from[1],w.to[1])+w.thickness/2])];
    for(const [x0,z0,x1,z1] of solids)ctx.fillRect((x0-f.minX)*sx,(z0-f.minZ)*sz,(x1-x0)*sx,(z1-z0)*sz);
    floorOcclusion=new THREE.CanvasTexture(canvas);floorOcclusion.flipY=false;floorOcclusion.channel=0;textures.add(floorOcclusion);
    floorMaterial.aoMap=floorOcclusion;floorMaterial.aoMapIntensity=0.65;
  }
  footprint.forEach(([x,z], i) => i ? floorShape.lineTo(x,-z) : floorShape.moveTo(x,-z)); floorShape.closePath();
  const fg = new THREE.ShapeGeometry(floorShape); fg.rotateX(-Math.PI / 2);
  const fp = fg.attributes.position, uv = fg.attributes.uv;
  for (let i=0; i<fp.count; i++) uv.setXY(i, floorOcclusion?(fp.getX(i)-f.minX)/(f.maxX-f.minX):fp.getX(i)/1.2, floorOcclusion?(fp.getZ(i)-f.minZ)/(f.maxZ-f.minZ):fp.getZ(i)/1.2);
  const floor = new THREE.Mesh(fg, floorMaterial); floor.position.y=f.y+0.038; floor.receiveShadow=true; group.add(floor);
  // Subtle plank joints are explicit geometry on the same plane and remain
  // stable while moving. Their width and layout are declared approximations.
  let floorJoints;
  if (!finish.textureUrl) {
    const joint = new THREE.LineBasicMaterial({ color: '#8d8779', transparent: true, opacity: 0.24 }); resources.add(joint);
    const points=[];
    // Clip every joint to the orthogonal floor footprint, including concavities.
    for (let x=f.minX+0.18;x<f.maxX;x+=0.18) {
      const intersections=[];
      footprint.forEach((a,i)=>{const b=footprint[(i+1)%footprint.length];if((a[0]<=x&&b[0]>x)||(b[0]<=x&&a[0]>x))intersections.push(a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0]));});
      intersections.sort((a,b)=>a-b);
      for(let i=0;i<intersections.length;i+=2)points.push(new THREE.Vector3(x,f.y+0.039,intersections[i]),new THREE.Vector3(x,f.y+0.039,intersections[i+1]));
    }
    floorJoints=new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(points),joint);group.add(floorJoints);
  }
  for(const zone of spec.surfaces?.roomFloors || []) {
    const room=home.rooms.find(r=>r.id===zone.roomId); if(!room)continue;
    const [x0,z0,x1,z1]=room.bounds, mat=makeMaterial(zone.material || zone);
    if(!mat.map){mat.userData.lookRole=zone.pattern==='tile'?'tile':'wood';mat.userData.lookFloor=true;}
    const plane=new THREE.Mesh(new THREE.PlaneGeometry(x1-x0,z1-z0),mat);
    if(floorOcclusion) {
      mat.aoMap=floorOcclusion;mat.aoMapIntensity=0.65;
      const pos=plane.geometry.attributes.position,uv=plane.geometry.attributes.uv;
      for(let i=0;i<pos.count;i++)uv.setXY(i,(pos.getX(i)+(x0+x1)/2-f.minX)/(f.maxX-f.minX),(-pos.getY(i)+(z0+z1)/2-f.minZ)/(f.maxZ-f.minZ));
    }
    plane.rotation.x=-Math.PI/2;plane.position.set((x0+x1)/2,f.y+0.041,(z0+z1)/2);plane.receiveShadow=true;group.add(plane);
    if(zone.pattern==='tile') {
      const points=[],step=zone.tileSize || 0.6,y=f.y+0.042;
      for(let x=x0+step;x<x1;x+=step)points.push(new THREE.Vector3(x,y,z0),new THREE.Vector3(x,y,z1));
      for(let z=z0+step;z<z1;z+=step)points.push(new THREE.Vector3(x0,y,z),new THREE.Vector3(x1,y,z));
      const grout=new THREE.LineBasicMaterial({color:'#beb9b0',transparent:true,opacity:0.35});resources.add(grout);
      group.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(points),grout));
    }
  }

  for (const fixture of spec.fixtures) {
    const target = new THREE.Group(); target.name = fixture.id;
    target.position.fromArray(fixture.position); target.rotation.y=fixture.rotationY || 0;
    target.userData.evidence=fixture.evidence; target.userData.confidence=fixture.confidence;
    const [w,h,d]=fixture.size, material=makeMaterial(fixture.material);
    if(!material.map && ['countertop','backsplash'].includes(fixture.type))material.userData.lookRole=fixture.type==='countertop'?'counter':'tile';
    if(fixture.type==='wall-panel' && photoQuality && photoQualityConfig.homes[home.id]) {
      // Finish boxes can share an exact plane with the structural wall. A few
      // depth-buffer units plus slope bias distinguish the finish without moving
      // fitted geometry. Its photograph receives the same slope bias below.
      material.polygonOffset=true;
      material.polygonOffsetFactor=photoSurfaceConfig.wall_panel_polygon_offset.factor;
      material.polygonOffsetUnits=photoSurfaceConfig.wall_panel_polygon_offset.units;
    }
    (['ceiling-light','living-ceiling-panel','living-tray-ceiling'].includes(fixture.type) ? ceilingDetails : group).add(target);
    if (fixture.type==='tall-niche') {
      const t=fixture.panelThickness || 0.04,header=fixture.headerHeight || 0.28;
      for(const side of [-1,1])addBox(target,[t,h,d],[side*(w-t)/2,0,0],material,0.004);
      addBox(target,[w-2*t,h,t],[0,0,-(d-t)/2],material);
      addBox(target,[w,header,d],[0,(h-header)/2,0],material,0.004);
      addBox(target,[w,t,d],[0,-(h-t)/2,0],material);
      addBox(target,[t,h-header,d],[0,-header/2,0],material,0.004);
    } else if (['base-cabinet','island','tall-cabinet','wall-cabinet'].includes(fixture.type)) {
      const toe=fixture.type==='wall-cabinet'?0:Math.min(0.1,h/7);
      // Hollow carcass: a solid box would intersect the inset sink bowl.
      const board=0.018;
      for(const side of [-1,1])addBox(target,[board,h-toe,d-0.022],[side*(w-board)/2,toe/2,-0.011],material,0.003);
      addBox(target,[w-2*board,h-toe,board],[0,toe/2,-d/2+board/2],material);
      addBox(target,[w-2*board,board,d-0.022],[0,-h/2+toe+board/2,-0.011],material);
      if(fixture.type==='wall-cabinet'||fixture.type==='tall-cabinet')addBox(target,[w,board,d],[0,h/2-board/2,0],material);
      if(toe)addBox(target,[w-0.06,toe,d-0.08],[0,-h/2+toe/2,-0.025],dark);
      const panels=fixture.panels || Math.max(1,Math.round(w/0.48));
      for(let i=0;i<panels;i++) {
        const pw=w/panels, x=-w/2+pw*(i+0.5);
        addBox(target,[pw-0.006,h-toe-0.01,0.018],[x,toe/2,d/2-0.012],material,0.003);
        if(fixture.type!=='wall-cabinet')addBox(target,[pw-0.025,0.018,0.025],[x,h/2-0.05,d/2-0.0125],dark);
      }
    } else if (fixture.type==='countertop') {
      // Cut an opening when a sink actually intersects this top. No opaque
      // plane under a floating metal sink: the bowl has depth from all views.
      const sink=spec.fixtures.find(other=>other.type==='sink' && Math.abs(other.position[1]-fixture.position[1])<0.2
        && Math.abs(other.rotationY||0)<1e-6 && Math.abs(fixture.rotationY||0)<1e-6
        && Math.abs(other.position[0]-fixture.position[0])+other.size[0]/2 < w/2
        && Math.abs(other.position[2]-fixture.position[2])+other.size[2]/2 < d/2);
      if (sink) {
        const x=sink.position[0]-fixture.position[0], z=sink.position[2]-fixture.position[2], sw=sink.size[0]-0.035, sd=sink.size[2]-0.035;
        const left=x-sw/2+w/2,right=w/2-x-sw/2;
        addBox(target,[left,h,d],[-w/2+left/2,0,0],material,0.003);
        addBox(target,[right,h,d],[w/2-right/2,0,0],material,0.003);
        const back=z-sd/2+d/2,front=d/2-z-sd/2;
        addBox(target,[sw,h,back],[x,0,-d/2+back/2],material,0.003);
        addBox(target,[sw,h,front],[x,0,d/2-front/2],material,0.003);
      } else addBox(target,[w,h,d],[0,0,0],material,0.006);
    } else if (fixture.type==='sink') {
      const rim=0.025, bottom=-h/2, top=h/2;
      addBox(target,[w-2*rim,0.015,d-2*rim],[0,bottom,0],recess,0.004);
      for(const side of [-1,1]) {
        addBox(target,[rim,h,d],[side*(w-rim)/2,0,0],steel,0.004);
        addBox(target,[w,rim,rim],[0,top,side*(d-rim)/2],steel,0.004);
        addBox(target,[w,h,0.012],[0,0,side*(d-rim)/2],steel);
      }
      cylinder(target,0.027,0.003,[0,bottom+0.01,0],dark);
      const faucetZ=-d/2-0.045;
      cylinder(target,0.021,0.3,[0,top+0.15,faucetZ],steel);
      const curve=new THREE.CatmullRomCurve3([new THREE.Vector3(0,top+0.27,faucetZ),new THREE.Vector3(0,top+0.35,faucetZ+0.045),new THREE.Vector3(0,top+0.33,faucetZ+0.14),new THREE.Vector3(0,top+0.25,faucetZ+0.16)]);
      const spout=new THREE.Mesh(new THREE.TubeGeometry(curve,24,0.018,10,false),steel);target.add(spout);
      cylinder(target,0.012,0.1,[0.07,top+0.05,faucetZ],steel,[0,0,Math.PI/4]);
    } else if (fixture.type==='cooktop') {
      addBox(target,[w,h,d],[0,0,0],makeMaterial({color:'#121718',roughness:0.18}),0.008);
      const burner=new THREE.MeshStandardMaterial({color:'#686d6d',roughness:0.45}); resources.add(burner);
      for(const [x,z,r] of [[-w*.23,-d*.2,w*.14],[w*.22,-d*.12,w*.18],[-w*.2,d*.23,w*.13]]) {
        const ring=new THREE.Mesh(new THREE.TorusGeometry(r,0.002,6,48),burner); ring.rotation.x=Math.PI/2;ring.position.set(x,h/2+0.001,z);target.add(ring);
      }
    } else if (fixture.type==='hood') {
      addBox(target,[w,h*.2,d],[0,-h*.4,0],steel,0.006);
      addBox(target,[w*.64,h*.8,d*.65],[0,h*.1,-d*.12],material,0.005);
      addBox(target,[w*.8,0.006,d*.62],[0,-h/2-.003,0],dark);
    } else if (fixture.type==='window') {
      // A frosted daylight panel represents unmodeled exterior. Never paste a
      // source view of the city onto an interior plane as recovered geometry.
      const glass=makeMaterial({color:'#b2c7ce',roughness:0.35});glass.emissive.set('#a5b9c0');glass.emissiveIntensity=0.3;
      glass.name='kitchen-window-glass';
      addBox(target,[w-0.08,h-0.08,0.015],[0,0,0],glass);
      for(const side of [-1,1]) {
        addBox(target,[0.045,h,d],[side*(w-.045)/2,0,0],material,0.003);
        addBox(target,[w,.045,d],[0,side*(h-.045)/2,0],material,0.003);
      }
      addBox(target,[0.035,h-0.08,d*.9],[0,0,0],material,0.003);
      addBox(target,[0.012,h*.22,0.018],[w*.04,0,d/2+.009],steel,0.003);
    } else if (fixture.type==='living-window') {
      // Observed framing only: the original structural/collision wall stays
      // closed. These opaque, softly tinted panes do not invent an exterior.
      const t=0.045, usable=w-2*t, divisions=[0.27,0.28,0.16,0.29];
      const glass=makeMaterial({color:'#a4b7b8',roughness:0.48});
      glass.name='living-window-glass';glass.emissive.set('#9dadae');glass.emissiveIntensity=0.12;
      let left=-usable/2;
      for(let i=0;i<divisions.length;i++) {
        const width=usable*divisions[i], x=left+width/2;
        addBox(target,[width-t,h-2*t,0.012],[x,0,d*0.30+(i===1?0.008:0)],glass);
        if(i>0)addBox(target,[t,h-2*t,d*0.85],[left,0,0],material,0.002);
        if(i===0||i===3)addBox(target,[width-t,t,d*0.80],[x,h*0.025,d*0.04],material,0.002);
        if(i===1||i===3)addBox(target,[0.012,h*0.16,0.018],[left+t*0.8,-h*0.03,d/2],material,0.002);
        left+=width;
      }
      for(const side of [-1,1]) {
        addBox(target,[t,h,d],[side*(w-t)/2,0,0],material,0.003);
        addBox(target,[w,t,d],[0,side*(h-t)/2,0],material,0.003);
      }
      // Two visible lower track lines suggest depth without claiming the
      // manufacturer's total sash count or creating an operable exit.
      for(const z of [-d*.25,d*.25])addBox(target,[w-2*t,0.012,0.012],[0,-h/2+t,z],material);
    } else if (fixture.type==='living-intercom') {
      addBox(target,[w,h*.65,d],[0,h*.175,0],material,0.006);
      const screen=makeMaterial({color:'#202626',roughness:0.6});
      addBox(target,[w*.84,h*.49,.006],[0,h*.175,d/2+.003],screen);
      addBox(target,[w*.31,h*.25,d*.7],[-w*.26,-h*.35,0],material,0.003);
      addBox(target,[w*.15,h*.25,d*.7],[w*.30,-h*.35,0],material,0.003);
      addBox(target,[w*.08,h*.14,.006],[w*.30,-h*.35,d*.36],screen,0.002);
    } else if (fixture.type==='living-ceiling-panel') {
      addBox(target,[w,h,d],[0,0,0],material,0.006);
      const diffuser=makeMaterial({color:'#fffaf0',roughness:0.65});
      diffuser.name='living-ceiling-light-emitter';
      diffuser.emissive.set('#fffaf0');diffuser.emissiveIntensity=1.1;
      addBox(target,[w-.025,.008,d-.025],[0,-h/2-.004,0],diffuser);
    } else if (fixture.type==='living-tray-ceiling') {
      // A perimeter drop below the existing flat ceiling. Leave its center
      // open: the existing ceiling supplies the raised inner surface.
      const rim=0.18, lip=0.025;
      for(const side of [-1,1]) {
        addBox(target,[rim,h,d],[side*(w-rim)/2,0,0],material);
        addBox(target,[w-2*rim,h,rim],[0,0,side*(d-rim)/2],material);
        addBox(target,[lip,lip,d-2*rim],[side*(w/2-rim),-h/2+lip/2,0],material);
        addBox(target,[w-2*rim,lip,lip],[0,-h/2+lip/2,side*(d/2-rim)],material);
      }
    } else if (fixture.type==='door-frame') {
      for(const side of [-1,1]) addBox(target,[0.06,h,d],[side*(w-0.06)/2,0,0],material,0.004);
      addBox(target,[w,0.06,d],[0,(h-0.06)/2,0],material,0.004);
    } else if (fixture.type==='photo-panel') {
      // Source-frame pixels projected onto this face by scripts/project_textures.py.
      // Unlit and untoned so the photo keeps its colours; transparent where no frame saw it.
      const photo=new THREE.MeshBasicMaterial({map:material.map,transparent:true,alphaTest:0.5,toneMapped:false});
      if(photoQuality && photoQualityConfig.homes[home.id] && spec.fixtures.some(f=>f.type==='wall-panel' && f.id+'-photo'===fixture.id)) {
        photo.polygonOffset=true;
        photo.polygonOffsetFactor=photoSurfaceConfig.wall_photo_polygon_offset.factor;
        photo.polygonOffsetUnits=photoSurfaceConfig.wall_photo_polygon_offset.units;
      }
      const qualityUrl=photoQuality && photoQualityConfig.enabled && photoQualityConfig.homes[home.id]?.[fixture.id];
      if(qualityUrl) {
        // A linear scalar mask only: preserve source RGB and reveal the fixed
        // underlying material where observations are unreliable. No view fade.
        // Until the mask is available, show the model. A missing mask must not
        // briefly expose a rejected photograph or leave it visible on failure.
        qualityState.pending++;photo.opacity=0;
        const mask=loader.load(qualityUrl,()=>{
          qualityState.pending--;photo.opacity=1;if(!disposed)onDirty();
        },undefined,()=>{
          qualityState.pending--;qualityState.errors.push('Quality mask unavailable: '+fixture.id);if(!disposed)onDirty();
        });
        mask.colorSpace=THREE.NoColorSpace;mask.wrapS=mask.wrapT=THREE.ClampToEdgeWrapping;
        mask.anisotropy=4;textures.add(mask);photo.alphaMap=mask;
        photo.alphaTest=0.003;photo.depthWrite=false;qualityPanels++;
      }
      resources.add(photo);
      const plane=new THREE.Mesh(new THREE.PlaneGeometry(w,h),photo);plane.position.z=d/2;target.add(plane);
    } else if (fixture.type==='ceiling-light') {
      addBox(target,[w,h,d],[0,0,0],white,0.008);
      const diffuser=makeMaterial({color:'#fff9e8'});diffuser.emissive.set('#fff9e8');diffuser.emissiveIntensity=1.1;
      diffuser.name='kitchen-ceiling-light-emitter';
      addBox(target,[w-.02,.008,d-.02],[0,-h/2-.004,0],diffuser);
    } else {
      addBox(target,[w,h,d],[0,0,0],material,Math.min(0.003,h/8));
    }
  }

  // Modest fixed fill approximates indirect indoor light; it never follows the
  // camera. No source-photo shadows are baked into view-facing billboards.
  const light=new THREE.HemisphereLight('#fff9eb','#a19d93',0.6);group.add(light);
  // Batch static surfaces sharing a material. Keep ceiling fixtures in a
  // separate batch so overview can remove them without rebuilding geometry.
  group.updateMatrixWorld(true);
  // Keep read-only window bounds before static batching removes fixture children.
  // This metadata never changes geometry, materials or collision.
  for(const fixture of spec.fixtures.filter(f=>['window','living-window'].includes(f.type))) {
    const target=group.getObjectByName(fixture.id);if(!target)continue;
    target.userData.windowOccluderBounds=[];
    target.traverse(mesh=>{
      if(!mesh.isMesh||['kitchen-window-glass','living-window-glass'].includes(mesh.material?.name))return;
      mesh.geometry.computeBoundingBox();const b=mesh.geometry.boundingBox;
      target.userData.windowOccluderBounds.push({min:b.min.toArray(),max:b.max.toArray(),matrixWorld:mesh.matrixWorld.toArray(),material:mesh.material?.name??''});
    });
  }
  for(const container of [group,ceilingDetails]) {
    const batches=new Map();
    container.traverse(node=>{
      if(!node.isMesh || (container===group && node.parent===ceilingDetails))return;
      let ancestor=node.parent;while(ancestor&&ancestor!==container){if(ancestor===ceilingDetails)return;ancestor=ancestor.parent;}
      const list=batches.get(node.material)||[];list.push(node);batches.set(node.material,list);
    });
    for(const [material,nodes] of batches) {
      if(nodes.length<2)continue;
      const inverse=new THREE.Matrix4().copy(container.matrixWorld).invert();
      const geometries=nodes.map(node=>{
        const geometry=node.geometry.index?node.geometry.toNonIndexed():node.geometry.clone();
        geometry.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inverse,node.matrixWorld));return geometry;
      });
      const merged=mergeGeometries(geometries,false);geometries.forEach(g=>g.dispose());
      if(!merged)continue;
      const mesh=new THREE.Mesh(merged,material);mesh.castShadow=mesh.receiveShadow=true;container.add(mesh);
      nodes.forEach(node=>{node.removeFromParent();node.geometry.dispose();});
    }
  }
  let meshCount=0,triangles=0;
  group.traverse(node=>{if(node.isMesh){meshCount++;triangles+=(node.geometry.index?.count || node.geometry.attributes.position.count)/3;}});
  return { group, floorMaterial, floorMesh:floor, floorJoints, ceilingDetails, setMode(mode){ceilingDetails.visible=mode==='walk';},
    summary:{ fixtures:spec.fixtures.length,meshCount,triangles,qualityPanels,photoQuality:qualityState,viewDependentGeometry:false,metricVerified:false },
    dispose(){disposed=true;textures.forEach(texture=>texture.dispose());resources.forEach(material=>material.dispose());}
  };
}
