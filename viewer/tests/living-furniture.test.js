import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {livingFurnitureCandidates, livingPairMetrics, clearsLivingWindows,livingCandidateInsideRoom,insetLivingAnchor} from '../src/living-furniture.js';
const settings=JSON.parse(readFileSync(new URL('../../configs/automation/default-rules.json',import.meta.url))).furniture.living_pair;
const room={id:'living',bounds:[0,0,5,4.5]};
const home={walls:[{id:'north',from:[0,0],to:[5,0],thickness:.2},{id:'south',from:[0,4.5],to:[5,4.5],thickness:.2}]};
test('living pair backs solid walls and faces screen at a valid distance',()=>{
 const {pairs}=livingFurnitureCandidates(home,room,settings);
 assert.ok(pairs.length);assert.ok(pairs[0].sofaWallBacked);
 for(const p of pairs){
  assert.ok(['north','south'].includes(p.tv.wall));
  const t=p.tv.item, n=[Math.sin(t.rotation),Math.cos(t.rotation)],back=[t.x-n[0]*.2,t.z-n[1]*.2];
  const face=p.tv.wall==='north'?.1:4.4;
  assert.ok(Math.abs(Math.abs(back[1]-face)-.03)<1e-8);
  assert.ok(p.metrics.facingDot<-.9999);assert.ok(p.metrics.screenToSofaFront>=2&&p.metrics.screenToSofaFront<=4);
 }
});
test('open room boundaries cannot back a TV; fully glazed anchors are omitted',()=>{
 assert.equal(livingFurnitureCandidates({walls:[]},room,settings).pairs.length,0);
 const glazed={...home,meshInterior:{fixtures:[0,4.5].map(z=>({type:'window',position:[2.5,1,z],size:[5,2,.1],rotationY:0}))}};
 assert.equal(livingFurnitureCandidates(glazed,room,settings).televisions.length,0);
});
test('rotated side window clearance excludes a sofa blocking the glass',()=>{
 const h={meshInterior:{fixtures:[{type:'window',position:[0,1,2],size:[2,2,.1],rotationY:Math.PI/2}]}};
 assert.equal(clearsLivingWindows(h,{kind:'sofa',x:.8,z:2,rotation:Math.PI/2},.6),false);
 assert.equal(clearsLivingWindows(h,{kind:'sofa',x:2,z:2,rotation:Math.PI/2},.6),true);
});
test('same-facing furniture is detected; range measures screen to sofa front',()=>{
 const tv={x:0,z:0,rotation:0},sofa={x:0,z:3,rotation:Math.PI};
 assert.ok(Math.abs(livingPairMetrics(tv,sofa).screenToSofaFront-2.5035)<1e-9);
 assert.equal(livingPairMetrics(tv,{...sofa,rotation:0}).facingDot,1);
});

test('wallward overrun is corrected by movement without enlarging the room or relaxing the gap limit',()=>{
 const h={walls:[{id:'left',from:[0,0],to:[0,4],thickness:.2},{id:'right',from:[5,0],to:[5,4],thickness:.2}]};
 const tv={kind:'tv-console',x:.33,z:2,rotation:Math.PI/2};
 for(const edge of [.14,.18,.19]){
  const r={bounds:[edge,0,4.7,4]};
  assert.equal(livingCandidateInsideRoom(h,r,tv,'left'),false);
  assert.equal(livingCandidateInsideRoom(h,r,tv),false);
  const moved=insetLivingAnchor(r,{item:tv,wall:'left',backGap:.03},.10);
  assert.ok(moved);assert.ok(livingCandidateInsideRoom(h,r,moved.item));
  assert.ok(Math.abs(moved.item.x-(edge+.2))<1e-12);
  assert.equal(moved.item.z,tv.z);assert.equal(moved.item.rotation,tv.rotation);
  assert.ok(Math.abs(moved.backGap-(edge-.1))<1e-12);
 }
 assert.equal(insetLivingAnchor({bounds:[.201,0,4.7,4]},{item:tv,wall:'left',backGap:.03},.10),null,'gap above the fixed cap');
 for(const [r,f] of [[{bounds:[.18,0,4.7,4]},{...tv,z:.5}],[{bounds:[.18,0,.4,4]},tv]]){
  const moved=insetLivingAnchor(r,{item:f,wall:'left',backGap:.03},.10);
  assert.equal(livingCandidateInsideRoom(h,r,moved.item),false,'along-wall / inward edges stay strict');
 }
 const unchanged={item:tv,wall:'left',backGap:.03};assert.equal(insetLivingAnchor({bounds:[0,0,5,4]},unchanged,.1),unchanged);
});

test('all four backing directions move inward and record the physical wall gap',()=>{
 const r={id:'living',bounds:[.18,.18,4.82,4.82]},h={walls:[
  {id:'west',from:[0,0],to:[0,5],thickness:.2},{id:'east',from:[5,0],to:[5,5],thickness:.2},
  {id:'north',from:[0,0],to:[5,0],thickness:.2},{id:'south',from:[0,5],to:[5,5],thickness:.2}]};
 const anchors=livingFurnitureCandidates(h,r,settings).televisions;
 for(const wall of h.walls){
  const a=anchors.find(a=>a.wall===wall.id);assert.ok(a);
  const [nx,nz]=[Math.sin(a.item.rotation),Math.cos(a.item.rotation)];
  const back=[a.item.x-nx*.2,a.item.z-nz*.2];
  const actual=(back[0]-wall.from[0])*nx+(back[1]-wall.from[1])*nz-wall.thickness/2;
  assert.ok(Math.abs(actual-.08)<1e-12);assert.ok(Math.abs(actual-a.backGap)<1e-12);
  assert.ok(livingCandidateInsideRoom(h,r,a.item));
 }
});
