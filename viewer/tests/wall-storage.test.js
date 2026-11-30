import test from 'node:test';
import assert from 'node:assert/strict';
import {storageWallSupport,storageAnchors} from '../src/wall-storage.js';
import {furniturePlacementPoses} from '../src/furniture-placement.js';
const wall=(from,to)=>({id:'back',from,to,height:2.4,thickness:.16});
const item={kind:'wardrobe',x:2,z:.4,rotation:0};
test('storage requires its whole back, not its centre or a short partition end',()=>{
 const h={walls:[wall([0,0],[4,0])]};assert.ok(storageWallSupport(h,item).supported);
 h.walls=[wall([1.9,0],[2.1,0])];assert.equal(storageWallSupport(h,item).supported,false);
 h.walls=[wall([1.6,0],[2.6,0])];assert.equal(storageWallSupport(h,item).supported,false);
 h.walls=[wall([0,0],[4,0])];assert.equal(storageWallSupport(h,{...item,rotation:Math.PI}).supported,false);
 assert.equal(storageWallSupport(h,{...item,z:.5}).supported,false);
});
test('storage anchors reject glass, short walls and low partitions at every rotation',()=>{
 const h={walls:[wall([0,0],[4,0]),wall([0,0],[0,4])]},r={bounds:[0,0,4,4]};
 const a=storageAnchors(h,r,'wardrobe');assert.ok(a.length>3);
 for(const pose of a)assert.ok(storageWallSupport(h,{...item,...pose}).supported);
 h.walls.forEach(w=>w.height=1);assert.equal(storageAnchors(h,r,'wardrobe').length,0);
 h.walls=[wall([0,0],[4,0])];h.meshInterior={fixtures:[{type:'window',position:[2,1.2,0],size:[4,2,.1]}]};
 assert.equal(storageAnchors(h,r,'wardrobe').length,0);
});
test('generator uses wall support for wardrobes without changing bed/desk candidates',()=>{
 const room={bounds:[0,0,4,4]},parameters={wall_margin:.18},home={walls:[]};
 assert.equal(furniturePlacementPoses(home,room,'wardrobe',parameters).length,0);
 assert.equal(furniturePlacementPoses(home,room,'bed-single',parameters).length,32);
 assert.equal(furniturePlacementPoses(home,room,'desk',parameters).length,32);
});

import {storageRoomFit} from '../src/wall-storage.js';
test('wall-supported storage may extend to its wall face but not through walls or another room',()=>{
 const r={id:'bedroom1',name:'침실1',bounds:[.3,.3,3.7,3.7]},h={rooms:[r],walls:[wall([0,0],[4,0])]},f={kind:'wardrobe',x:2,z:.4,rotation:0};
 const good=storageRoomFit(h,r,f);assert.equal(good.passed,true);assert.ok(good.outsideRoomCm[1]>0);
 assert.equal(storageRoomFit(h,r,{...f,z:.2}).passed,false);
 h.rooms.push({id:'other',name:'다른 방',bounds:[1,.08,3,.25]});assert.equal(storageRoomFit(h,r,f).passed,false);h.rooms.pop();
 h.walls.push({...wall([1.8,0],[1.8,1]),id:'cross'});assert.equal(storageRoomFit(h,r,f).passed,false);
});
