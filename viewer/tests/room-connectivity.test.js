import test from 'node:test';
import assert from 'node:assert/strict';
import {roomConnections,preservesRoomConnections} from '../src/room-connectivity.js';
function home(){return {floor:{minX:0,minZ:0,maxX:8,maxZ:4},walls:[{id:'isolated-entry-wall',from:[2,0],to:[2,4],thickness:.16}],rooms:[{id:'entry',name:'현관',spawn:[1,2]},{id:'a',name:'방A',spawn:[3,2]},{id:'b',name:'방B',spawn:[7,2]}],start:{x:1,z:2},furnishings:[]};}
test('isolated entrance cannot hide a newly blocked route in another component',()=>{
 const before=home(),after=structuredClone(before);after.obstacles=[{bounds:[4.9,0,5.1,4]}];
 const a=roomConnections(before),b=roomConnections(after);
 assert.deepEqual(a.reachable,b.reachable); // The old start-only guard misses this break.
 assert.deepEqual(a.groups,[['a','b'],['entry']]);assert.equal(preservesRoomConnections(a,b),false);
});
test('start changes do not change the room-to-room preservation obligation',()=>{
 const a=home(),b=structuredClone(a);b.start={x:3,z:2};
 const before=roomConnections(a),after=roomConnections(b);
 assert.deepEqual(before.groups,after.groups);assert.notDeepEqual(before.reachable,after.reachable);assert.equal(preservesRoomConnections(before,after),true);
});
test('new connections are permitted but blocking an isolated target is rejected',()=>{
 const a=home(),opened=structuredClone(a);opened.walls=[];
 assert.equal(preservesRoomConnections(roomConnections(a),roomConnections(opened)),true);
 const blocked=structuredClone(a);blocked.obstacles=[{bounds:[.5,1.5,1.5,2.5]}];
 assert.equal(preservesRoomConnections(roomConnections(a),roomConnections(blocked)),false);
});
test('configured and physical radius snapshots cannot be mixed or reduced',()=>{
 const h=home();assert.throws(()=>roomConnections(h,{radius:.21}));
 assert.throws(()=>preservesRoomConnections(roomConnections(h),roomConnections(h,{radius:.34})));
});
