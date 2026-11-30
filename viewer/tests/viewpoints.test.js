import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { tourFov, roomView, overviewView } from '../src/viewpoints.js';
import { viewerFov } from '../src/viewer-projection.js';
import { readFileSync } from 'node:fs';
import { validateHome } from '../src/validate-home.js';

test('wide view is vertical 70 degrees at all aspect ratios; default lens is unchanged', () => {
  for (const aspect of [.5,1,16/9,2.8,4]) {
    assert.equal(tourFov(aspect,false),viewerFov(aspect));
    assert.equal(tourFov(aspect,true),70);
  }
});
test('room buttons retain configured direction and support old room records', () => {
  assert.deepEqual(roomView({spawn:[2,3],yaw:1.4,pitch:-.1}),{x:2,z:3,yaw:1.4,pitch:-.1});
  assert.deepEqual(roomView({spawn:[2,3]}),{x:2,z:3,yaw:0,pitch:0});
});
test('invalid room directions are rejected before opening the home', () => {
  for(const [key,value] of [['yaw',NaN],['pitch',2]]) {
    const home=JSON.parse(readFileSync(new URL('../public/homes/foreon84a-mesh-v1.json',import.meta.url)));
    home.rooms[0][key]=value;
    assert.throws(()=>validateHome(home),new RegExp(key));
  }
});
test('overview fits all house corners at narrow, standard and wide viewports', () => {
  const floor={minX:-.2,maxX:14,minZ:0,maxZ:11,y:0};
  for(const aspect of [.6,1,16/9,3]) {
    const fov=tourFov(aspect,false),v=overviewView(floor,aspect,fov);
    const camera=new THREE.PerspectiveCamera(fov,aspect,.01,100);
    camera.position.fromArray(v.position);camera.lookAt(...v.target);camera.updateMatrixWorld();
    let extent=0;
    for(const x of [floor.minX,floor.maxX])for(const z of [floor.minZ,floor.maxZ])for(const y of [0,2.1]) {
      const p=new THREE.Vector3(x,y,z).project(camera);
      assert.ok(Math.abs(p.x)<=.91 && Math.abs(p.y)<=.91);
      extent=Math.max(extent,Math.abs(p.x),Math.abs(p.y));
    }
    assert.ok(extent>.85,'house fills the viewport rather than remaining distant');
  }
});
test('overview fills and centers an L-shaped floor without fitting its empty corner', () => {
  const floor={minX:-.14,maxX:13.68,minZ:-.2,maxZ:10.64,y:0,
    footprint:[[-.14,-.2],[9.46,-.2],[9.46,2.96],[13.68,2.96],[13.68,10.64],[-.14,10.64]]};
  for(const aspect of [.6,16/9,3]) {
    const fov=tourFov(aspect,false),view=overviewView(floor,aspect,fov),camera=new THREE.PerspectiveCamera(fov,aspect,.01,100);
    camera.position.fromArray(view.position);camera.lookAt(...view.target);camera.updateMatrixWorld();
    const points=floor.footprint.flatMap(([x,z])=>[0,2.1].map(y=>new THREE.Vector3(x,y,z).project(camera)));
    for(const p of points)assert.ok(Math.abs(p.x)<=.91&&Math.abs(p.y)<=.91,'outline and furniture fit');
    const x=points.map(p=>p.x),y=points.map(p=>p.y);
    assert.ok(Math.max(Math.max(...x)-Math.min(...x),Math.max(...y)-Math.min(...y))>1.8,'actual outline spans over90% of one axis');
    assert.ok(Math.abs(Math.max(...x)+Math.min(...x))<.12&&Math.abs(Math.max(...y)+Math.min(...y))<.12,'outline is centered');
  }
});
