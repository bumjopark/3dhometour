import test from 'node:test';import assert from 'node:assert/strict';
import {parseSky,skyMaskFor,clearSkySettings} from '../src/clear-sky.js';
import {readFileSync} from 'node:fs';
test('clear sky is default; original remains an explicit rollback',()=>{
 for(const v of [null,undefined,'','auto','CLEAR','cloudy','clear'])assert.equal(parseSky(v),'clear');
 assert.equal(parseSky('original'),'original');assert.equal(clearSkySettings.enabled_by_default,true);
 assert.equal(skyMaskFor('/visual/outside/missing.webp','original'),undefined);
});
test('photographed blue sky retains the reviewed preservation classification and has no replacement mask',()=>{
 const registry=JSON.parse(readFileSync(new URL('../../configs/visual/clear-sky-assets.json',import.meta.url)));
 const preserved=Object.entries(registry.assets).filter(([,a])=>a.classification==='observed-blue');
 assert.ok(preserved.length>0);
 for(const [url,asset] of preserved){assert.ok(!asset.maskUrl);assert.equal(skyMaskFor(url,parseSky(null)).classification,'observed-blue');assert.ok(!skyMaskFor(url,'clear').maskUrl);}
});

test('comparison-local sky masks use shared shader and original-sky rollback without registry writes',async()=>{
 const {installSkyMask}=await import('../src/clear-sky.js');
 const spec={url:'/visual/outside/comparison.webp',skyMask:{maskUrl:'/visual/outside/comparison-mask.webp',classification:'observed-overcast'}};
 const loaded=[];const load=(loader,url,apply)=>loaded.push(url);
 const effect=installSkyMask({material:{},spec,variant:'clear',load,center:{}});
 assert.equal(effect.classification,'observed-overcast');assert.deepEqual(loaded,[spec.skyMask.maskUrl]);
 assert.equal(installSkyMask({material:{},spec,variant:'original',load,center:{}}),null);
 assert.equal(skyMaskFor(spec.url,'clear'),undefined);
});
