import test from 'node:test';import assert from 'node:assert/strict';import * as THREE from 'three';
import {visibleRoomFloor} from '../src/floor-visibility.js';
test('floor measurement follows displayed rays, room footprint, and foreground occlusion',()=>{
 const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(70,2.8,.1,100);camera.position.set(0,1.6,2);camera.lookAt(0,0,-2);
 const floor=new THREE.Mesh(new THREE.PlaneGeometry(20,20),new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));floor.rotation.x=-Math.PI/2;scene.add(floor);
 const poly=[[-5,-5],[5,-5],[5,5],[-5,5]],home={floor:{y:0,footprint:poly},walls:[],rooms:[{id:'room',name:'침실',spawn:[0,2],polygon:poly}]};
 const before=camera.position.toArray(),a=visibleRoomFloor(scene,camera,home,'room','panini50',{columns:40,rows:20});assert.ok(a.fraction>.3&&a.fraction<1);
 const wall=new THREE.Mesh(new THREE.PlaneGeometry(20,20),new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));wall.position.z=1.7;scene.add(wall);
 const b=visibleRoomFloor(scene,camera,home,'room','panini50',{columns:40,rows:20});assert.equal(b.fraction,0);assert.deepEqual(camera.position.toArray(),before);
 wall.visible=false;assert.equal(visibleRoomFloor(scene,camera,home,'room','panini50',{columns:40,rows:20}).fraction,a.fraction);
});

test('start audit measures the nearest opaque surface, excluding transparent glass',()=>{
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(70,2.8,.1,100);
  camera.position.set(0,1.6,0);
  const wall=new THREE.Mesh(new THREE.BoxGeometry(4,3,.2),new THREE.MeshBasicMaterial());
  wall.position.set(0,1.5,-2);wall.userData.fullHeight=3;scene.add(wall);
  const glass=new THREE.Mesh(new THREE.BoxGeometry(4,3,.02),new THREE.MeshBasicMaterial({transparent:true,opacity:.1}));
  glass.position.set(0,1.5,-1);scene.add(glass);
  const home={floor:{y:0},rooms:[{id:'room',name:'방',bounds:[-3,-4,3,1]}],walls:[]};
  const before=JSON.stringify(home);
  let result=visibleRoomFloor(scene,camera,home,'room','perspective',{columns:3,rows:3});
  assert.ok(Math.abs(result.center_hit.distance_m-1.9)<1e-6);assert.equal(result.center_hit.wall,true);
  assert.equal(result.fraction,0);assert.equal(JSON.stringify(home),before);
  glass.material.opacity=1;
  result=visibleRoomFloor(scene,camera,home,'room','perspective',{columns:3,rows:3});
  assert.ok(Math.abs(result.center_hit.distance_m-.99)<1e-6);assert.equal(result.center_hit.wall,false);
});
