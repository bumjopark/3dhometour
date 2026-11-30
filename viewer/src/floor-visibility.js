import * as THREE from 'three';
import {lensCrop,unprojectRay} from './lens.js';
import {pointInFootprint} from './navigation.js';
import {roomPolygon,structuralRoom} from './room-boundaries.js';
import rules from '../../configs/automation/draft-screening.json' with {type:'json'};

// Read-only image-space measurement, called only by explicit capture tooling.
// A regular grid in the displayed (including Panini) canvas counts the first
// visible opaque surface, so beds, walls and adjacent-room floors do not count.
export function visibleRoomFloor(scene,camera,home,roomId,lens,{columns=120,rows=44}={}) {
  const room=home.rooms.find(r=>r.id===roomId);if(!room)return null;
  scene.updateMatrixWorld(true);camera.updateMatrixWorld(true);
  const poly=roomPolygon(structuralRoom(home,room,rules)),meshes=[];
  scene.traverseVisible(n=>{if(n.isMesh&&!n.userData.exportSkip){const m=Array.isArray(n.material)?n.material:[n.material];if(m.some(v=>v.visible&&(!v.transparent||v.opacity>=.5)))meshes.push(n);}});
  const ray=new THREE.Raycaster(),direction=new THREE.Vector3(),crop=lensCrop(lens,camera.aspect,camera.fov);let visible=0;
  // A floor hit must intersect this conservative room/slab envelope. Skip rays
  // that cannot reach it before testing the thousands of illustrative meshes.
  const floorBounds=new THREE.Box3(new THREE.Vector3(Math.min(...poly.map(p=>p[0])),home.floor.y-.060001,Math.min(...poly.map(p=>p[1]))),new THREE.Vector3(Math.max(...poly.map(p=>p[0])),home.floor.y+.060001,Math.max(...poly.map(p=>p[1]))));
  const slabHit=new THREE.Vector3();
  for(let j=0;j<rows;j++)for(let i=0;i<columns;i++){
    const [x,y]=unprojectRay((2*(i+.5)/columns-1)*crop*camera.aspect,(1-2*(j+.5)/rows)*crop,lens);
    direction.set(x,y,-1).normalize().applyQuaternion(camera.quaternion);ray.set(camera.position,direction);
    if(!ray.ray.intersectBox(floorBounds,slabHit))continue;
    const hit=ray.intersectObjects(meshes,false)[0];
    if(hit&&Math.abs(hit.point.y-home.floor.y)<.06&&pointInFootprint({x:hit.point.x,z:hit.point.z},poly))visible++;
  }
  direction.set(0,0,-1).applyQuaternion(camera.quaternion);ray.set(camera.position,direction);
  const center=ray.intersectObjects(meshes,false)[0];
  const centerHit=center?{distance_m:center.distance,point:center.point.toArray(),wall:Number.isFinite(center.object.userData.fullHeight),object_name:center.object.name||null}:null;
  return {room:roomId,button:room.name,visible_samples:visible,total_samples:columns*rows,fraction:visible/(columns*rows),grid:[columns,rows],center_hit:centerHit,method:'First opaque rendered surface within 6cm of floor, inside structural room polygon; displayed lens rays; center hit uses the displayed optical axis. Read-only measurement.'};
}
