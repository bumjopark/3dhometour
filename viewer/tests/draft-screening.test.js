import test from 'node:test';import assert from 'node:assert/strict';
import {screenDraft} from '../src/draft-screening.js';
const base=()=>({id:'test',floor:{minX:0,maxX:8,minZ:0,maxZ:6},start:{yaw:0},walls:[],openings:[],furnishings:[],rooms:[{id:'living',autoKind:'living',bounds:[0,0,4,6],spawn:[2,3],yaw:0},{id:'kitchen',autoKind:'kitchen',bounds:[4,0,8,6],spawn:[6,3],yaw:0}]});
test('appliances require the correct room and their complete footprint inside it',()=>{
 const h=base();assert.equal(screenDraft(h).passed,true);
 h.furnishings=[{id:'fridge',kind:'fridge',room:'living',x:1,z:1,rotation:0}];
 assert.equal(screenDraft(h).furniture[0].kitchen_in_kitchen_or_dining,false);
 h.furnishings[0].room='kitchen';assert.equal(screenDraft(h).furniture[0].inside_room,false);
 h.furnishings[0].x=6;assert.equal(screenDraft(h).furniture[0].passed,true);
});
test('an enclosed bedroom without an identified passable doorway is held',()=>{
 const h=base();h.rooms[0].autoKind='bedroom';
 assert.ok(screenDraft(h).errors.some(e=>e.type==='missing-door-opening'));
});
test('a room button starting in front of a wall does not pass with an open house route',()=>{
 const h=base();h.walls=[{id:'close',from:[1,2.7],to:[3,2.7],thickness:.1,height:2.5}];
 assert.ok(screenDraft(h).errors.some(e=>e.type==='blocked-room-start'&&e.room==='living'));
});
