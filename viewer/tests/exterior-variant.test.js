import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {selectExteriorVariant} from '../src/exterior-variant.js';
const read=name=>JSON.parse(readFileSync(new URL('../../configs/visual/'+name,import.meta.url)));
const published=read('exterior-published.json'),candidate=read('exterior-photos.json'),contexts=read('exterior-context.json');
test('omitted or unrecognized exterior choice preserves the published source set without experimental buildings',()=>{
  for(const value of [undefined,null,'','typo','published']){
    const selected=selectExteriorVariant(value,published,candidate,contexts);
    assert.equal(selected.photos,published);assert.equal(selected.contexts,null);
    assert.equal(selected.photos.homes['pyeongchon84b-mesh-v21'],undefined);
  }
});
test('explicit window-context comparison retains every reviewed candidate window and profile',()=>{
  const selected=selectExteriorVariant('window-context',published,candidate,contexts);
  assert.equal(selected.photos,candidate);assert.equal(selected.contexts,contexts);
  assert.ok(selected.photos.homes['pyeongchon84b-mesh-v21'].photos['living-window']);
  assert.ok(selected.contexts.homes['pyeongchon84b-mesh-v21'].windows['master-balcony-exterior']);
});
test('legacy whole-home promotion never silently promotes an unreviewed facade',()=>{
  const panorama={homes:{pass:{promotion:{passed:true}},fail:{promotion:{passed:false}},pending:{promotion:{}}}};
  for(const home of ['fail','pending','absent'])assert.equal(selectExteriorVariant('auto',published,candidate,contexts,panorama,home).photos,published);
  assert.equal(selectExteriorVariant('auto',published,candidate,contexts,panorama,'pass').photos,published);
  assert.equal(selectExteriorVariant('published',published,candidate,contexts,panorama,'pass').photos,published);
  assert.equal(selectExteriorVariant('facade-panorama',published,candidate,contexts,panorama,'fail').photos,panorama);
});
test('approved facade replaces only its own photos and preserves north-side scenery',()=>{
  const base={homes:{h:{photos:{south:{url:'old-south'},north:{url:'old-north'}},skyTop:'original',groundBelowFloor:9}}};
  const pano={homes:{h:{skyTop:'changed',facades:{s:{status:'candidate',url:'new-south',windows:['south'],promotion:{passed:true}},n:{status:'candidate',url:'new-north',windows:['north'],promotion:{passed:false}}}}}};
  const choice=selectExteriorVariant('auto',base,null,null,pano,'h');
  assert.equal(choice.variant,'promoted-facades');assert.deepEqual(Object.keys(choice.photos.homes.h.facades),['s']);
  assert.deepEqual(choice.photos.homes.h.photos,{north:{url:'old-north'}});
  assert.equal(choice.photos.homes.h.skyTop,'original');assert.equal(choice.photos.homes.h.groundBelowFloor,9);
  assert.equal(base.homes.h.photos.south.url,'old-south');
});
test('a new unapproved comparison keeps the previously approved facade byte references',()=>{
  const approved={status:'candidate',url:'approved.webp',windows:['south'],promotion:{passed:true}};
  const source={homes:{h:{approvedFacades:{south:approved},facades:{south:{...approved,url:'experimental.webp',promotion:{passed:false}}}}}};
  const base={homes:{h:{photos:{south:{url:'older.webp'}}}}};
  assert.equal(selectExteriorVariant('auto',base,null,null,source,'h').photos.homes.h.facades.south.url,'approved.webp');
  assert.equal(selectExteriorVariant('facade-panorama',base,null,null,source,'h').photos.homes.h.facades.south.url,'experimental.webp');
});
test('depth layers are explicit-only and preserve approved default plus other facades',()=>{
  const approved={status:'candidate',url:'approved.webp',windows:['south'],promotion:{passed:true}};
  const pano={homes:{h:{approvedFacades:{south:approved}}}};
  const base={homes:{h:{photos:{north:{url:'north.webp'}},skyTop:'sky'}}};
  const replacement={...approved,url:'layer0.webp',layers:[{url:'layer0.webp',radius:110}],promotion:{passed:false}};
  const layers={homes:{h:{facades:{south:replacement}}}};
  const before=JSON.stringify({base,pano,layers});
  assert.equal(selectExteriorVariant('auto',base,null,null,pano,'h',layers).photos.homes.h.facades.south.url,'approved.webp');
  const selected=selectExteriorVariant('depth-layers',base,null,null,pano,'h',layers);
  assert.equal(selected.photos.homes.h.facades.south.url,'layer0.webp');
  assert.deepEqual(selected.photos.homes.h.photos,base.homes.h.photos);
  assert.equal(selected.photos.homes.h.skyTop,'sky');
  assert.equal(JSON.stringify({base,pano,layers}),before);
  assert.deepEqual(selectExteriorVariant('depth-layers',base,null,null,pano,'h',{homes:{}}),selectExteriorVariant('auto',base,null,null,pano,'h'));
});
test('approved depth replaces only its facade; previous-approved URL preserves every previous facade',()=>{
  const panoramas=read('exterior-panorama.json'),layers=read('exterior-layers.json'),home='onebailey84a-mesh-v1';
  const before=JSON.stringify({published,panoramas,layers});
  const old=selectExteriorVariant('approved-facades',published,candidate,contexts,panoramas,home,layers);
  const current=selectExteriorVariant('auto',published,candidate,contexts,panoramas,home,layers);
  assert.equal(current.variant,'depth-layers');assert.equal(current.promoted,true);
  assert.equal(current.photos.homes[home].facades['face-2'].layers.length,3);
  assert.equal(old.photos.homes[home].facades['face-2'].url,panoramas.homes[home].approvedFacades['face-2'].url);
  const withoutSouth=h=>({...h,facades:Object.fromEntries(Object.entries(h.facades).filter(([id])=>id!=='face-2'))});
  assert.deepEqual(withoutSouth(current.photos.homes[home]),withoutSouth(old.photos.homes[home]));
  for(const id of Object.keys(published.homes).filter(id=>id!==home)){
    assert.deepEqual(selectExteriorVariant('auto',published,candidate,contexts,panoramas,id,layers),
      selectExteriorVariant('approved-facades',published,candidate,contexts,panoramas,id,layers));
  }
  assert.equal(JSON.stringify({published,panoramas,layers}),before);
});

test('automatic single photos are explicit URL-only and absent candidates retain approved depth defaults',()=>{
  const published={homes:{a:{photos:{}}}},candidate={homes:{}},panoramas={homes:{}},contexts={homes:{}};
  const layers={homes:{a:{facades:{south:{status:'candidate',url:'/depth.webp',windows:['w'],promotion:{passed:true}}}}}};
  const photos={homes:{a:{photos:{w:{url:'/single.webp',comparisonOnly:true}},groundBelowFloor:18}}};
  const baseline=selectExteriorVariant('auto',published,candidate,contexts,panoramas,'a',layers);
  assert.deepEqual(selectExteriorVariant('auto',published,candidate,contexts,panoramas,'a',layers,photos),baseline);
  assert.equal(selectExteriorVariant('auto-photo',published,candidate,contexts,panoramas,'a',layers,photos).variant,'auto-photo');
  assert.deepEqual(selectExteriorVariant('auto-photo',published,candidate,contexts,panoramas,'a',layers,{homes:{}}),baseline);
  assert.equal(selectExteriorVariant('auto-photo',published,candidate,contexts,panoramas,'manual',layers,photos).variant,'published');
});

test('the removed Ujeong drone photo stays out of the default view, and the comparison address keeps its windows',()=>{
  // 2026-11-08 user decision (WO-163): the published Ujeong photo (1085 s) is a drone shot, so the home shows the example view.
  const home='ujeonghanyang84-auto-v1',photos=read('exterior-auto-photo.json');
  const current=selectExteriorVariant('auto',published,candidate,contexts,null,home,null,photos);
  assert.equal(current.photos.homes[home],undefined);
  const compare=selectExteriorVariant('auto-photo',published,candidate,contexts,null,home,null,photos);
  assert.equal(Object.keys(compare.photos.homes[home].photos).length,7);
});
test('an approved automatic photo is restricted to the reviewed window',()=>{
  const home='example',approved={homes:{[home]:{automaticPhotoApproved:true,photos:{south:{url:'/approved.webp'}}}}};
  const study={homes:{[home]:{photos:{south:{url:'/candidate.webp'},north:{url:'/other.webp'}}}}};
  const current=selectExteriorVariant('auto',approved,candidate,contexts,null,home,null,study);
  assert.deepEqual(current.photos.homes[home],approved.homes[home]);
  assert.deepEqual(Object.keys(current.photos.homes[home].photos),['south']);
});
