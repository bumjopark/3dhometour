import test from 'node:test';
import assert from 'node:assert/strict';
import {wallCells} from '../src/outside-geometry.js';
test('aperture subtracts only union of overlapping windows, keeping wall volume',()=>{
 const wall={from:[0,0],to:[4,0],height:3,thickness:.2};
 const window={position:[2,1.5,.1],size:[2.07,1.07,.02]};
 const before=JSON.stringify([wall,window]);const r=wallCells(wall,[window,window]);
 const volume=r.cells.reduce((v,c)=>v+c.size.reduce((a,b)=>a*b,1),0);
 assert.ok(Math.abs(volume-(4*3-2)*.2)<1e-8);assert.equal(JSON.stringify([wall,window]),before);
});
test('does not cut distant or perpendicular walls and respects vertical wall orientation',()=>{
 const wall={from:[0,0],to:[0,4],height:3,thickness:.2};
 const f={position:[.1,1.5,2],size:[2,1,.02]};
 assert.equal(wallCells(wall,[f]),null);assert.ok(wallCells(wall,[{...f,rotationY:Math.PI/2}]));
 assert.equal(wallCells(wall,[{...f,position:[1,1.5,2],rotationY:Math.PI/2}]),null);
});
