import test from 'node:test';import assert from 'node:assert/strict';
import {chooseRoomWalkTarget,validRoomTarget} from '../src/room-walk-target.js';
import {roomAt} from '../src/navigation.js';
const home={floor:{minX:0,maxX:6,minZ:0,maxZ:4},walls:[],rooms:[{id:'bath',bounds:[0,0,3,4],spawn:[2.9995,2]},{id:'dress',bounds:[3,0,6,4],spawn:[4.5,2]}]};
test('arrival tolerance near a room boundary cannot leave the player in the next room',()=>{
 const room=home.rooms[0],frozen=structuredClone(home),choice=chooseRoomWalkTarget(room,home,[{x:3.1,z:2},{x:2.8,z:2}]);
 assert.equal(choice.changed,true);assert.deepEqual(choice.target,{x:2.8,z:2});
 for(const dx of [-.115,.115])assert.equal(roomAt({x:choice.target.x+dx,z:2},home).id,'bath');
 assert.deepEqual(home,frozen);
});
test('unclear room ownership or no interior route target fails instead of relabelling a route',()=>{
 assert.equal(chooseRoomWalkTarget(home.rooms[0],home,[{x:3.1,z:2}]),null);
 const overlap={...home,rooms:[{id:'other',bounds:[0,0,3,4]},...home.rooms]};
 assert.equal(validRoomTarget({x:2,z:2},home.rooms[0],overlap),false);
});
