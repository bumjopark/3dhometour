import test from 'node:test';
import assert from 'node:assert/strict';
import { createLensEffect } from '../src/lens-effect.js';

test('warp preserves finished pixels until replacement and restores renderer after errors',()=>{
  for(const autoClear of [true,false])for(const fail of [false,true]) {
    const events=[];
    const renderer={autoClear,getDrawingBufferSize:s=>s.set(32,24),getRenderTarget:()=>null,
      copyFramebufferToTexture:()=>events.push('copy'),
      render:()=>{events.push('warp');assert.equal(renderer.autoClear,false);if(fail)throw Error('draw failed');}};
    const effect=createLensEffect(renderer,'panini50',{sourceMode:'legacy'});
    const draw=()=>{events.push('scene');assert.equal(renderer.autoClear,autoClear);};
    const run=()=>effect.render({aspect:4/3,fov:70},draw);
    if(fail)assert.throws(run,/draw failed/);else run();
    assert.deepEqual(events,['scene','copy','warp']);assert.equal(renderer.autoClear,autoClear);
    effect.dispose();
  }
});

test('supersampled target restores caller framebuffer on scene failure',()=>{
  const original={name:'caller'};let target=original;
  const renderer={getDrawingBufferSize:s=>s.set(800,300),getRenderTarget:()=>target,
    setRenderTarget:t=>{target=t;},outputColorSpace:'srgb'};
  const effect=createLensEffect(renderer,'panini50');
  assert.throws(()=>effect.render({aspect:8/3,fov:70},()=>{
    assert.notEqual(target,original);assert.ok(target.width>800);throw Error('scene failed');
  }),/scene failed/);
  assert.equal(target,original);effect.dispose();
});
