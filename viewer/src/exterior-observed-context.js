import * as THREE from 'three';

// These blocks only approximate image silhouettes at an assumed distance.
// They are explicitly illustrative, including the repeated window grid.
export function contextBuildingWorld(spec, building, eyeY) {
  const angle=spec.rotationY || 0,phi=building.angle;
  const distance=building.distance+building.depth/2;
  return {
    position:[spec.anchor[0]+Math.sin(phi-angle)*distance,
      eyeY+(building.topAboveEye+building.bottomAboveEye)/2,
      spec.anchor[1]-Math.cos(angle-phi)*distance],
    size:[building.width,building.topAboveEye-building.bottomAboveEye,building.depth],
    rotationY:angle-phi,
  };
}

export function contextCoversPoint(spec, x, z) {
  if(!spec.illustrativeContext?.buildings?.length)return false;
  const a=spec.rotationY || 0,dx=x-spec.anchor[0],dz=z-spec.anchor[1];
  const forward=-dx*Math.sin(a)-dz*Math.cos(a);
  if(forward<=0)return false;
  const phi=Math.atan2(dx*Math.cos(a)-dz*Math.sin(a),forward);
  return phi>=spec.phiBounds[0]-.12&&phi<=spec.phiBounds[1]+.12;
}

export function addObservedContext({group,home,spec,textures,state}) {
  const profiles=spec.illustrativeContext?.buildings || [];
  for(const building of profiles) {
    const world=contextBuildingWorld(spec,building,home.floor.y+home.eyeHeight);
    if(world.size.some(n=>!Number.isFinite(n)||n<=0))throw Error('Invalid illustrative building dimensions');
    const canvas=document.createElement('canvas');canvas.width=192;canvas.height=384;
    const ctx=canvas.getContext('2d');ctx.fillStyle=building.wallColor;ctx.fillRect(0,0,192,384);
    const columns=Math.max(2,Math.min(60,building.windowColumns)),rows=Math.max(2,Math.min(60,building.windowRows));
    const dx=192/columns,dy=384/rows;
    ctx.fillStyle=building.windowColor;
    for(let y=0;y<rows;y++)for(let x=0;x<columns;x++)ctx.fillRect((x+.22)*dx,(y+.24)*dy,.53*dx,.5*dy);
    const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;textures.push(texture);
    const mesh=new THREE.Mesh(new THREE.BoxGeometry(...world.size),new THREE.MeshBasicMaterial({map:texture,toneMapped:false,depthWrite:false}));
    mesh.position.fromArray(world.position);mesh.rotation.y=world.rotationY;mesh.renderOrder=-89;group.add(mesh);
    state.anchors.push([...world.position]);
  }
  return profiles.length;
}
