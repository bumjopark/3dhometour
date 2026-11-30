import test from 'node:test';
import assert from 'node:assert/strict';
import {applianceAnchors} from '../src/wall-appliances.js';
test('appliance back touches an actual wall with the recorded gap',()=>{
 const home={walls:[{id:'north',from:[0,0],to:[4,0],thickness:.2}]},room={bounds:[0,0,4,4]};
 const anchors=applianceAnchors(home,room,[.9,1.8,.7]);
 assert.ok(anchors.length);for(const p of anchors){assert.equal(p.wall,'north');assert.ok(Math.abs(p.z-.48)<1e-9);assert.ok(Math.abs(p.rotation)<1e-9);}
});
test('a glass backing and short wall cannot anchor a fridge',()=>{
 const home={walls:[{id:'glass',from:[0,0],to:[4,0],thickness:.2},{id:'short',from:[0,4],to:[.6,4],thickness:.2}],meshInterior:{fixtures:[{type:'window',position:[2,1.5,0],size:[4,2,.1]}]}};
 assert.deepEqual(applianceAnchors(home,{bounds:[0,0,4,4]},[.9,1.8,.7]),[]);
});
