import test from 'node:test';import assert from 'node:assert/strict';
import {mkdtemp,mkdir,readFile,writeFile,rm} from 'node:fs/promises';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {checkData} from '../check-data.mjs';
test('strict-data override is actually validated and leaves the baseline file untouched',async()=>{
 const root=await mkdtemp(join(tmpdir(),'roomtour-overrides-'));
 try{
  await mkdir(join(root,'homes'));await mkdir(join(root,'candidate'));
  const raw=await readFile(new URL('../public/homes/onebailey84a-auto-v1.json',import.meta.url),'utf8'),home=JSON.parse(raw);
  await writeFile(join(root,'homes/index.json'),JSON.stringify([{id:home.id,label:'Private override control',url:'./homes/'+home.id+'.json'}]));
  await writeFile(join(root,'homes',home.id+'.json'),raw);
  await writeFile(join(root,'candidate',home.id+'.json'),JSON.stringify({...home,id:'wrong-home'}));
  await assert.rejects(()=>checkData({publicRoot:root,homeOverrides:join(root,'candidate'),allowMissingArtifacts:true,log:()=>{}}),/Index id and home id differ/);
  assert.equal(await readFile(join(root,'homes',home.id+'.json'),'utf8'),raw);
 }finally{await rm(root,{recursive:true,force:true});}
});
test('an override for a home outside the retained catalog is rejected',async()=>{
 const root=await mkdtemp(join(tmpdir(),'roomtour-overrides-'));
 try{
  await mkdir(join(root,'homes'));await mkdir(join(root,'candidate'));
  await writeFile(join(root,'homes/index.json'),JSON.stringify([{id:'known',label:'Known',url:'./homes/known.json'}]));
  await writeFile(join(root,'candidate/unknown.json'),'{}');
  await assert.rejects(()=>checkData({publicRoot:root,homeOverrides:join(root,'candidate'),log:()=>{}}),/not a catalog home/);
 }finally{await rm(root,{recursive:true,force:true});}
});
