import test from 'node:test';
import assert from 'node:assert/strict';
import {contextBuildingWorld,contextCoversPoint} from '../src/exterior-observed-context.js';

test('observed silhouette blocks stay at their configured world anchor and bearing',()=>{
  const spec={anchor:[4,9],rotationY:0,phiBounds:[-.4,.4],illustrativeContext:{buildings:[{}]}};
  const block={angle:0,distance:65,depth:6,width:12,topAboveEye:30,bottomAboveEye:-20};
  const world=contextBuildingWorld(spec,block,1.6);
  assert.deepEqual(world.position,[4,6.6,-59]);
  assert.deepEqual(world.size,[12,50,6]);
  assert.equal(contextCoversPoint(spec,4,-40),true);
  assert.equal(contextCoversPoint(spec,4,40),false);
  assert.equal(contextCoversPoint({...spec,illustrativeContext:null},4,-40),false);
});
