import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {validateStripsOutput} from '../../scripts/assign_entrance_strips.mjs';

// WO-164 A: a plan-stage start or room spawn that already touches a wall is recorded for the
// furniture stage instead of stopping the run; every other home check still applies.
const wall=(id,from,to)=>({id,from,to,thickness:.16,height:2.4});
function home(){
  const h=JSON.parse(readFileSync(new URL('../public/homes/demo.json',import.meta.url)));
  Object.assign(h,{floor:{minX:0,minZ:0,maxX:6,maxZ:4,y:0},exclusions:[],furnishings:[],
    rooms:[{id:'kitchen1',autoKind:'kitchen',name:'주방',bounds:[.1,.1,2.9,3.9],spawn:[1.5,2],color:'#eeeeee',evidence:'test'},
           {id:'living1',autoKind:'living',name:'거실',bounds:[3.1,.1,5.9,3.9],spawn:[4.5,2],color:'#eeeeee',evidence:'test'}],
    walls:[wall('n',[0,0],[6,0]),wall('s',[0,4],[6,4]),wall('w',[0,0],[0,4]),wall('e',[6,0],[6,4]),wall('mid',[3,0],[3,1.5])],
    start:{x:1.5,z:2,yaw:0}});
  delete h.meshInterior;delete h.bakedMesh;
  return h;
}

test('a valid home records nothing and is not changed', () => {
  const h=home(),before=JSON.stringify(h);
  assert.deepEqual(validateStripsOutput(h),[]);assert.equal(JSON.stringify(h),before);
});

test('a label point on a wall is recorded and left for the furniture stage', () => {
  const h=home();h.rooms[0].spawn=[2.85,1];h.start={x:2.85,z:1,yaw:0};  // 0.07 m from the wall face
  const before=JSON.stringify(h),recorded=validateStripsOutput(h);
  assert.deepEqual(recorded.map(r=>[r.point,r.room]),[['room spawn','kitchen1'],['start','kitchen1']]);
  assert.equal(JSON.stringify(h),before);  // the home itself keeps its points
});

test('other home errors still stop the step', () => {
  const h=home();h.rooms[1].spawn=[9,9];  // outside every room
  assert.throws(()=>validateStripsOutput(h));
});
