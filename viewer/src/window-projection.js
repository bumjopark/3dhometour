import * as THREE from 'three';
import {projectRay,lensCrop} from './lens.js';

function clip(poly,axis,limit,sign) {
  const out=[];
  for(let i=0;i<poly.length;i++) {
    const a=poly[i],b=poly[(i+1)%poly.length],va=sign*(a[axis]-limit),vb=sign*(b[axis]-limit);
    if(va>=0)out.push(a);
    if((va>=0)!==(vb>=0)){const t=va/(va-vb);out.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);}
  }
  return out;
}
/** Read-only geometric window coverage, including the viewer's curved lens.
 * Occlusion by furniture/walls is not inferred; visual review must confirm it.
 */
export function windowScreenProjection(win,camera,lens) {
  camera.updateMatrixWorld();
  const a=win.rotationY??0,t=[Math.cos(a),0,-Math.sin(a)],p=win.position,w=win.size[0]/2,h=win.size[1]/2;
  const corners=[[-w,-h],[w,-h],[w,h],[-w,h]],poly=[];
  for(let i=0;i<4;i++)for(let k=0;k<12;k++){
    const b=corners[i],c=corners[(i+1)%4],x=b[0]+(c[0]-b[0])*k/12,y=b[1]+(c[1]-b[1])*k/12;
    const v=new THREE.Vector3(p[0]+t[0]*x,p[1]+y,p[2]+t[2]*x).applyMatrix4(camera.matrixWorldInverse);
    if(v.z>=-camera.near)return {id:win.id,fraction:null,reason:'crosses or behind camera near plane',polygon:[]};
    const [u,z]=projectRay(v.x/-v.z,v.y/-v.z,lens),crop=lensCrop(lens,camera.aspect,camera.fov);
    poly.push([.5+u/(2*crop*camera.aspect),.5-z/(2*crop)]);
  }
  let visible=poly;for(const [axis,limit,sign]of [[0,0,1],[0,1,-1],[1,0,1],[1,1,-1]])visible=clip(visible,axis,limit,sign);
  const area=Math.abs(visible.reduce((s,p,i)=>{const q=visible[(i+1)%visible.length];return s+p[0]*q[1]-q[0]*p[1];},0))/2;
  return {id:win.id,fraction:area,polygon:visible,unclippedPolygon:poly,occlusionTested:false};
}

/** Glazing only for line metrics; geometry-derived margins exclude frame and handle. */
export function glazingScreenProjections(win,camera,lens) {
  const [w,h]=win.size,a=win.rotationY??0;
  return [[-w/2+.06,-.035],[w*.04+.03,w/2-.06]].filter(([l,r])=>r>l).map(([l,r],i)=>{
    const x=(l+r)/2;
    return windowScreenProjection({...win,id:win.id+'-pane-'+i,
      position:[win.position[0]+Math.cos(a)*x,win.position[1],win.position[2]-Math.sin(a)*x],size:[r-l,h-.12,win.size[2]]},camera,lens);
  });
}

/** Actual frame/handle mesh bounds for measurement exclusion, including depth. */
export function windowOccluderProjections(win,structure,camera,lens) {
  const group=structure?.getObjectByName(win.id);if(!group)return [];
  group.updateWorldMatrix(true,true);camera.updateMatrixWorld();const crop=lensCrop(lens,camera.aspect,camera.fov),result=[];
  const records=group.userData.windowOccluderBounds??[];
  if(!records.length)group.traverse(mesh=>{
    if(!mesh.isMesh||!mesh.visible||['kitchen-window-glass','living-window-glass'].includes(mesh.material?.name))return;
    mesh.geometry.computeBoundingBox();const b=mesh.geometry.boundingBox;
    records.push({min:b.min.toArray(),max:b.max.toArray(),matrixWorld:mesh.matrixWorld.toArray(),material:mesh.material?.name??''});
  });
  for(const record of records){
    const matrix=new THREE.Matrix4().fromArray(record.matrixWorld),points=[];
    for(let axis=0;axis<3;axis++)for(const a of [0,1])for(const c of [0,1])for(let k=0;k<=8;k++){
      const t=[0,0,0];t[axis]=k/8;t[(axis+1)%3]=a;t[(axis+2)%3]=c;
      const v=new THREE.Vector3(...t.map((n,i)=>record.min[i]*(1-n)+record.max[i]*n)).applyMatrix4(matrix).applyMatrix4(camera.matrixWorldInverse);
      if(v.z>=-camera.near)continue;
      const [u,y]=projectRay(v.x/-v.z,v.y/-v.z,lens);points.push([.5+u/(2*crop*camera.aspect),.5-y/(2*crop)]);
    }
    if(points.length)result.push({points,material:record.material,kind:'rendered-frame-or-handle-bounds'});
  }
  return result;
}
