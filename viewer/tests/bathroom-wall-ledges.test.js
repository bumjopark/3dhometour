import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {addRequiredFixtures} from '../src/automatic-fixtures.js';
import {bathroomWallLedges} from '../src/bathroom-wall-ledges.js';

const json=path=>JSON.parse(readFileSync(new URL(path,import.meta.url)));
const settings=json('../../configs/automation/required-fixtures.json');
const start=json('../../configs/automation/default-rules.json').furniture.start_view;
const wall=(id,from,to)=>({id,from,to,thickness:.16,height:2.4});

function testHome(width) {
  const home=json('../public/homes/demo.json');
  Object.assign(home,{floor:{minX:0,minZ:0,maxX:5,maxZ:6,y:0},start:{x:3,z:4.8,yaw:0},
    automation:{},exclusions:[],furnishings:[],rooms:[
      {id:'bath',name:'욕실',autoKind:'bath',bounds:[.265,.09,width-.095,2.51],spawn:[width-.5,1.4],color:'#eeeeee',evidence:'test'},
      {id:'living',name:'거실',autoKind:'living',bounds:[.1,2.65,4.9,5.9],spawn:[3,4.8],color:'#eeeeee',evidence:'test'}],
    walls:[wall('west',[0,0],[0,6]),wall('east',[5,0],[5,6]),wall('north',[0,0],[5,0]),wall('south',[0,6],[5,6]),
      wall('side',[width,0],[width,2.52]),wall('jamb',[0,2.5],[width-.86,2.5]),wall('strip',[.18,.80],[.18,2.52])]});
  return home;
}
function furnish(home,rule=settings) {
  return addRequiredFixtures(home,rule,start,{source:'vlm-card',fallbackToSizeRule:true,
    rows:[{room:'bath',status:'matched',name:'욕실',water_kind:'bathtub',kindRule:'vlm-card'}]});
}
const oldRules={...settings,bath:{...settings.bath,wall_ledge:null}};

test('zero requested layouts can recover a bathtub, toilet and basin behind a backed strip',()=>{
  const original=testHome(1.64);
  assert.ok(furnish(structuredClone(original),oldRules).bathrooms[0].nameRuleHeld);
  const report=furnish(original);
  assert.deepEqual(report.bathroomWallLedges.map(x=>x.wall),['strip']);
  assert.deepEqual(original.furnishings.map(x=>x.kind).sort(),['basin','bathtub','toilet']);
  assert.ok(original.walls.some(w=>w.id==='west'));
});
test('an unsuccessful ledge retry retains the wall and the previous fixtures byte for byte',()=>{
  const home=testHome(1.28);
  home.furnishings.push({id:'old-basin',room:'bath',kind:'basin',x:.65,z:.45,rotation:0,source:'typical',evidence:{note:'test'}});
  const original=structuredClone(home);
  assert.ok(furnish(original,oldRules).bathrooms[0].nameRuleHeld);
  assert.ok(bathroomWallLedges(original,original.rooms[0],settings.bath.wall_ledge).length);
  assert.equal(furnish(home).bathroomWallLedges,undefined);
  assert.ok(home.furnishings.some(f=>f.id==='old-basin'));
  assert.equal(JSON.stringify(home),JSON.stringify(original));
});
test('a feasible requested layout leaves the adjacent strip in place',()=>{
  const home=testHome(2.1),original=structuredClone(home);
  assert.equal(furnish(original,oldRules).bathrooms[0].requestedWaterKind,'bathtub');
  assert.ok(bathroomWallLedges(original,original.rooms[0],settings.bath.wall_ledge).length);
  assert.equal(furnish(home).bathroomWallLedges,undefined);
  assert.equal(JSON.stringify(home),JSON.stringify(original));
});
test('a high coverage ratio alone cannot remove a wall with an unsupported end',()=>{
  const home=testHome(1.64);
  home.walls.find(w=>w.id==='west').to[1]=2.5;
  home.walls=home.walls.filter(w=>w.id!=='jamb');
  assert.deepEqual(bathroomWallLedges(home,home.rooms[0],settings.bath.wall_ledge),[]);
});
