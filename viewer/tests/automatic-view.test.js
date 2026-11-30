import test from 'node:test';
import assert from 'node:assert/strict';
import {automaticView,centralViewClearance,applyAutomaticStart} from '../src/automatic-view.js';
import {canOccupy} from '../src/navigation.js';

test('automatic initial view looks into free interior instead of a nearby boundary',()=>{
 const home={floor:{minX:0,maxX:4,minZ:0,maxZ:6},walls:[],furnishings:[]};
 const view=automaticView({x:2,z:.4},home);
 assert.ok(Math.cos(view.yaw)<-.7,'look away from the nearby north boundary');
 assert.ok(view.clearDistance>5);
 assert.deepEqual(view,automaticView({x:2,z:.4},home),'deterministic tie handling');
});

test('unsafe initial positions and unbounded sampling are rejected',()=>{
 const home={floor:{minX:0,maxX:4,minZ:0,maxZ:6},walls:[]};
 assert.throws(()=>automaticView({x:0,z:0},home),/safe position/);
 assert.throws(()=>automaticView({x:2,z:2},home,{directions:100000}),/parameters/);
});

test('central sector detects furniture beside a clear centre ray',()=>{
 const home={floor:{minX:0,maxX:10,minZ:0,maxZ:10},walls:[],furnishings:[{id:'tv',kind:'tv-console',x:5.9,z:3.8,rotation:Math.PI/2}]};
 const c=centralViewClearance({x:5,z:5},0,home);
 assert.ok(c.centre.distance>=5-1e-6);assert.ok(c.sector.distance<2);assert.equal(c.sector.hit.id,'tv');
});

test('automatic living start clears the full central sector without changing furniture or other rooms',()=>{
 const home={floor:{minX:0,maxX:7,minZ:0,maxZ:8},eyeHeight:1.6,walls:[],furnishings:[{id:'tv',kind:'tv-console',x:3,z:5,rotation:0}],rooms:[{id:'living',autoKind:'living',bounds:[0,0,7,8],spawn:[3,6],yaw:0,pitch:-.04},{id:'bed',autoKind:'bedroom',bounds:[0,0,1,1],spawn:[.5,.5],yaw:1}],start:{x:3,z:6,yaw:0}};
 const original=structuredClone(home),params={grid_step:.25,directions:32,sector_degrees:60,minimum_distance:2,maximum:8,navigation_radius:.34,room_margin:.35,pitch:-.04};
 const result=applyAutomaticStart(home,params);
 assert.ok(result.selected.sector.distance>=2);assert.ok(canOccupy(home.start,home,.34));
 assert.deepEqual(home.furnishings,original.furnishings);assert.deepEqual(home.rooms[1],original.rooms[1]);assert.equal(home.eyeHeight,1.6);
 assert.deepEqual(result,applyAutomaticStart(structuredClone(original),params));
});
