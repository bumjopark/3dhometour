import test from 'node:test';import assert from 'node:assert/strict';
import {resolveBathroomCard,resolveVlmBathroomCard,applyBathroomCardNames} from '../src/bathroom-card.js';
const room=(id,name,bounds)=>({id,name,bounds,autoKind:'bath'});
const home={rooms:[room('bath1','화면 이름',[0,0,2,2]),room('bath2','다른 욕실',[3,0,5,2])]};
const audit={originPixel:[10,20],scale:{meters_per_pixel_axes:[.1,.2]},labels:[{id:'wrong-id',kind:'bath',name:'욕실 2',position:[20,25]},{id:'bath1',kind:'bath',name:'공용욕실',position:[50,25]}]};
test('VLM kind wins by OCR location, a single known kind complements the second, unknowns use printed names',()=>{
 const printed=[{name:'욕실2',water_kind:'shower'},{name:'공용욕실',water_kind:'bathtub'}];
 const result=resolveVlmBathroomCard(home,{bathrooms:[{name:'욕실2',water_kind:'bathtub'},{name:'공용욕실',water_kind:'unknown'}],printed_name_bathrooms:printed},audit);
 assert.deepEqual(result.rows.map(r=>[r.room,r.water_kind,r.kindRule]),[['bath1','bathtub','vlm-card'],['bath2','shower','other-of-two']]);
 const fallback=resolveVlmBathroomCard(home,{bathrooms:printed.map(e=>({...e,water_kind:'unknown'})),printed_name_bathrooms:printed},audit);
 assert.deepEqual(fallback.rows.map(r=>r.kindRule),['printed-name-rule','printed-name-rule']);
 const size=resolveVlmBathroomCard(home,{bathrooms:[],printed_name_bathrooms:[]},audit);
 assert.equal(size.rows.length,0);assert.equal(size.unmatched_model_baths.length,2);assert.equal(size.fallbackToSizeRule,true);
 const omitted=resolveVlmBathroomCard(home,{bathrooms:[{name:'욕실2',water_kind:'bathtub'}]},audit);
 assert.deepEqual(omitted.rows.map(r=>r.water_kind),['bathtub','shower']);assert.equal(omitted.rows[1].kindRule,'other-of-two');
});
test('duplicate printed bath names discard all model kinds without list-order guessing',()=>{
 const r=resolveVlmBathroomCard(home,{bathrooms:[{name:'욕실',water_kind:'bathtub'},{name:'욕 실',water_kind:'shower'}],printed_name_bathrooms:[{name:'욕실2',water_kind:'shower'},{name:'공용욕실',water_kind:'bathtub'}]},audit);
 assert.equal(r.duplicate_names_ignored,true);assert.deepEqual(r.rows.map(x=>x.kindRule),['printed-name-rule','printed-name-rule']);
});
test('card maps printed source text through OCR coordinates, not old room ID or button name',()=>{
 const before=JSON.stringify(home),r=resolveBathroomCard(home,{bathrooms:[{name:'욕실2',water_kind:'shower'},{name:'가족욕실',water_kind:'bathtub'}]},audit);
 assert.deepEqual(r.rows.map(x=>x.room),['bath1','bath2']);assert.equal(r.rows[1].ocr_alias,true);assert.equal(r.unmatched,0);assert.equal(JSON.stringify(home),before);
});
test('missing and ambiguous label containment never chooses a convenient nearby bath',()=>{
 const h={rooms:[...home.rooms,room('overlap','겹친 욕실',[.5,.5,1.5,1.5])]};const r=resolveBathroomCard(h,{bathrooms:[{name:'욕실2',water_kind:'bathtub'},{name:'없는 이름',water_kind:'shower'}]},{...audit,labels:[audit.labels[0]]});
 assert.equal(r.unmatched,2);assert.equal(r.rows[0].room,null);assert.equal(r.rows[1].room,null);
 const missing=resolveBathroomCard(home,{bathrooms:Array.from({length:4},(_,i)=>({name:'없는'+i,water_kind:'shower'}))},audit);assert.equal(missing.gate_passed,false);
});

test('elimination requires one missing card, one unused bath label and one unassigned containing bath',()=>{
 const card={bathrooms:[{name:'욕실2',water_kind:'bathtub'},{name:'욕실1',water_kind:'shower'}]};
 const result=resolveBathroomCard(home,card,audit);
 assert.equal(result.unmatched,0);assert.equal(result.rows[1].status,'matched-by-elimination');assert.equal(result.rows[1].room,'bath2');assert.equal(result.rows[1].label.name,'공용욕실');
 const negative=[
  [home,{bathrooms:[...card.bathrooms,{name:'욕실3',water_kind:'shower'}]},audit],
  [home,card,{...audit,labels:[...audit.labels,{id:'extra',kind:'bath',name:'욕실?',position:[51,25]}]}],
  [home,card,{...audit,labels:[audit.labels[0],{...audit.labels[1],position:[90,25]}]}],
  [{rooms:[...home.rooms,room('overlap','겹침',[3,0,5,2])]},card,audit],
  [home,card,{...audit,labels:[audit.labels[0],{...audit.labels[1],position:[20,25]}]}],
 ];
 for(const [h,c,a] of negative)assert.equal(resolveBathroomCard(h,c,a).rows[1].status,'unmatched');
});
test('a correctly read label outside all bathrooms is not replaced by an unused label',()=>{
 const a={...audit,labels:[{...audit.labels[0],position:[90,25]},audit.labels[1]]};
 const r=resolveBathroomCard(home,{bathrooms:[{name:'욕실2',water_kind:'shower'}]},a);
 assert.equal(r.rows[0].status,'unmatched');assert.equal(r.rows[0].reason,'No containing bathroom');
});
test('matched printed names swap atomically and duplicate final buttons fail without mutation',()=>{
 const h={rooms:[room('left','욕실2',[0,0,2,2]),room('right','욕실1',[3,0,5,2])]},before=structuredClone(h);
 const a={...audit,labels:[{...audit.labels[0],name:'욕실t'}, {...audit.labels[1],name:'욕실2'}]},card={bathrooms:[{name:'욕실1',water_kind:'bathtub'},{name:'욕실2',water_kind:'shower'}]},r=resolveBathroomCard(h,card,a);
 assert.equal(r.rows[0].status,'matched-by-elimination');
 assert.equal(applyBathroomCardNames(h,r).length,2);assert.deepEqual(h.rooms.map(r=>r.name),['욕실1','욕실2']);
 for(let i=0;i<h.rooms.length;i++)assert.deepEqual({...h.rooms[i],name:before.rooms[i].name},before.rooms[i]);
 const blocked={rooms:[...structuredClone(before.rooms),{id:'other',name:'욕실1',autoKind:'dress',bounds:[8,0,9,1]}]},raw=JSON.stringify(blocked);
 assert.throws(()=>applyBathroomCardNames(blocked,resolveBathroomCard(blocked,card,a)),/Duplicate final room button name/);assert.equal(JSON.stringify(blocked),raw);
 assert.deepEqual(applyBathroomCardNames(h,null),[]);
});
test('card without values needs no audit and rejects coordinates, duplicate names and unsupported types',()=>{
 assert.equal(resolveBathroomCard(home,{},null),null);assert.equal(resolveBathroomCard(home,{bathrooms:[]},null),null);
 for(const bathrooms of [[{name:'욕실2',water_kind:'shower',x:1}],[{name:'욕실2',water_kind:'shower-compact'}],[{name:'욕실2',water_kind:'shower'},{name:'욕실 2',water_kind:'bathtub'}]])assert.throws(()=>resolveBathroomCard(home,{bathrooms},audit));
});
test('OCR points use the retained home scale and refuse a different original plan',()=>{
 const h={rooms:[room('scaled','욕실',[3.5,1,4.5,3])],scaleEstimation:{metersPerPixelAxes:[.4,.4]},automation:{sourcePlanSha256:'source'}};
 const a={...audit,source_plan_sha256:'source'},card={bathrooms:[{name:'욕실2',water_kind:'shower'}]};
 assert.equal(resolveBathroomCard(h,card,a).rows[0].room,'scaled');
 assert.throws(()=>resolveBathroomCard(h,card,{...a,source_plan_sha256:'different'}));
});
