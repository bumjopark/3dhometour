import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,mkdir,rm,readFile,symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {checkData} from '../check-data.mjs';

async function fixture(t){
  const root=await mkdtemp(join(tmpdir(),'roomtour-checkout-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const home=JSON.parse(await readFile(new URL('../public/homes/pyeongchon84b-mesh-v13.json',import.meta.url),'utf8'));
  const bytes=Buffer.from('synthetic hash fixture, not a GLB render');
  home.bakedMesh.url='./asset.glb';home.bakedMesh.sha256=createHash('sha256').update(bytes).digest('hex');
  for(const f of home.meshInterior.fixtures)delete f.material.textureUrl;
  await mkdir(join(root,'homes'));
  const save=()=>writeFile(join(root,'homes/home.json'),JSON.stringify(home));
  await save();await writeFile(join(root,'homes/index.json'),JSON.stringify([{id:home.id,label:'fixture',url:'./homes/home.json'}]));
  return {root,home,bytes,save,options:{publicRoot:root,log:()=>{}}};
}

test('checkout mode reports omitted binaries; strict mode still rejects them',async t=>{
  const f=await fixture(t);
  await assert.rejects(checkData(f.options),/ENOENT/);
  const result=await checkData({...f.options,allowMissingArtifacts:true});
  assert.equal(result.homes,1);assert.equal(result.missingArtifacts,1);
  assert.deepEqual(result.missingPaths,['asset.glb']);assert.equal(result.renderVerified,false);
});

test('both modes validate actual hashes when an artifact is present',async t=>{
  const f=await fixture(t);await writeFile(join(f.root,'asset.glb'),f.bytes);
  assert.equal((await checkData(f.options)).hashedArtifacts,1);
  await writeFile(join(f.root,'asset.glb'),'corrupted');
  for(const allowMissingArtifacts of [false,true])await assert.rejects(checkData({...f.options,allowMissingArtifacts}),/SHA256 mismatch/);
});

test('checkout mode does not excuse invalid home schema or missing catalog metadata',async t=>{
  const f=await fixture(t);f.home.rooms=[];await f.save();
  await assert.rejects(checkData({...f.options,allowMissingArtifacts:true}),/Invalid home data/);
  await rm(join(f.root,'homes/home.json'));
  await assert.rejects(checkData({...f.options,allowMissingArtifacts:true}),/ENOENT/);
});

test('checkout mode refuses artifact symlinks instead of treating them as omitted',async t=>{
  const f=await fixture(t);await writeFile(join(f.root,'real.bin'),f.bytes);
  await symlink('real.bin',join(f.root,'asset.glb'));
  await assert.rejects(checkData({...f.options,allowMissingArtifacts:true}),/Unsafe artifact/);
});
