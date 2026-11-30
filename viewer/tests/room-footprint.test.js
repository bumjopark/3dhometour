import test from 'node:test';
import assert from 'node:assert/strict';
import {rectangleInsidePolygon,fixtureInsideRoomFloor} from '../src/room-footprint.js';
test('full rectangle containment rejects an L shaft and a notch missed by corner-only tests',()=>{
 const l=[[0,0],[4,0],[4,2],[2,2],[2,4],[0,4]];
 assert.ok(rectangleInsidePolygon([.1,.1,1.9,3.9],l));
 assert.equal(rectangleInsidePolygon([2.1,2.1,3,3],l),false);
 const notch=[[0,0],[4,0],[4,4],[2.2,4],[2.2,1],[1.8,1],[1.8,4],[0,4]];
 assert.equal(rectangleInsidePolygon([1.5,.5,2.5,2],notch),false);
 assert.ok(rectangleInsidePolygon([0,0,4,1],notch));
});
test('bathroom containment subtracts real wall thickness and preserves missing-polygon bounds fallback',()=>{
 const h={walls:[{from:[2,0],to:[2,4],thickness:.2}]};
 const room={bounds:[0,0,4,4],polygon:[[0,0],[4,0],[4,4],[0,4]]};
 const item={kind:'toilet',x:1.8,z:1,rotation:0};
 assert.equal(fixtureInsideRoomFloor(h,room,item),false);
 assert.ok(fixtureInsideRoomFloor(h,room,{...item,x:1.6}));
 assert.ok(fixtureInsideRoomFloor(h,{bounds:room.bounds},item));
 assert.equal(fixtureInsideRoomFloor(h,{bounds:room.bounds},{...item,x:.1}),false);
});
