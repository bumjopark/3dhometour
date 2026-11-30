import test from 'node:test';
import assert from 'node:assert/strict';
import {selectCatalogHome} from '../src/catalog-selection.js';
const homes=[{id:'first',url:'./homes/first.json',label:'First'},{id:'current',url:'./homes/current.json',label:'Current'}];
test('listed and default selections require no extra fetch',async()=>{
 const fetcher=()=>{throw Error('unexpected fetch')};assert.equal(await selectCatalogHome(homes,'current',fetcher),homes[1]);assert.equal(await selectCatalogHome(homes,null,fetcher),homes[0]);
});
test('hidden exact-id local file opens while staying out of discovery catalog',async()=>{
 const before=JSON.stringify(homes);let fetched;const row=await selectCatalogHome(homes,'old-v1',async url=>{fetched=url;return {ok:true,json:async()=>({id:'old-v1',title:'Old'})}});assert.equal(fetched,'./homes/old-v1.json');assert.equal(row.id,'old-v1');assert.equal(row.hiddenFromCatalog,true);assert.equal(JSON.stringify(homes),before);
});
test('unsafe path, unrelated id, missing file and fetch failure cannot select arbitrary resources',async()=>{
 let calls=0;for(const id of ['../secret','%2e%2e','http://host','a/b','a\\b','a?x=1','__proto__'])assert.equal(await selectCatalogHome(homes,id,()=>{calls++;throw Error()}),homes[0]);assert.equal(calls,0);
 for(const fetcher of [async()=>({ok:false}),async()=>({ok:true,json:async()=>({id:'wrong',title:'Wrong'})}),async()=>{throw Error('offline')}])assert.equal(await selectCatalogHome(homes,'old-v1',fetcher),homes[0]);
});
