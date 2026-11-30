import { readFile, lstat, realpath, readdir } from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import { createHash } from 'node:crypto';
import { resolve, relative } from 'node:path';
import { pathToFileURL } from 'node:url';
import { validateHome } from './src/validate-home.js';

function localFile(root,url) {
  if(typeof url!=='string'||/[:\\%?#]/.test(url)||url.startsWith('//'))throw new Error('Only local public asset paths are supported');
  const file=resolve(root,url.replace(/^\.\//,'').replace(/^\//,''));
  if(relative(root,file).startsWith('..'))throw new Error('Asset outside public');
  return file;
}
async function digest(file) {
  const h=createHash('sha256');
  for await(const bytes of createReadStream(file))h.update(bytes);
  return h.digest('hex');
}

export async function checkData({publicRoot=resolve('public'),allowMissingArtifacts=false,homeOverrides=null,log=console.log}={}) {
const root=await realpath(publicRoot);
const index=JSON.parse(await readFile(resolve(root,'homes/index.json'),'utf8'));
const quality=JSON.parse(await readFile(new URL('../configs/visual/photo-quality.json',import.meta.url),'utf8'));
if(!Array.isArray(index)||!index.length)throw new Error('Home index must be a nonempty array');
const overrides=new Map();
if(homeOverrides){
  const directory=await realpath(homeOverrides);
  for(const name of await readdir(directory)){
    if(!name.endsWith('.json'))continue;
    const id=name.slice(0,-5);if(!index.some(h=>h.id===id))throw Error('Override is not a catalog home: '+id);
    const file=resolve(directory,name),info=await lstat(file);if(!info.isFile()||info.isSymbolicLink())throw Error('Unsafe home override');
    overrides.set(id,file);
  }
}
const seen=new Set();
const checked=new Map(),missing=new Set();
async function artifact(url,expectedSha) {
  const file=localFile(root,url);
  if(expectedSha!==undefined&&!/^[a-f0-9]{64}$/.test(expectedSha))throw new Error(`Invalid artifact SHA256: ${url}`);
  const key=relative(root,file);
  let info;
  try{info=await lstat(file);}catch(error){
    if(error.code!=='ENOENT'||!allowMissingArtifacts)throw error;
    missing.add(key);return;
  }
  if(!info.isFile()||info.isSymbolicLink()||relative(root,await realpath(file)).startsWith('..'))throw new Error(`Unsafe artifact file: ${url}`);
  let actual=checked.get(key);
  if(expectedSha&&!actual){actual=await digest(file);checked.set(key,actual);}
  else if(!checked.has(key))checked.set(key,null);
  if(expectedSha&&actual!==expectedSha)throw new Error(`Artifact SHA256 mismatch: ${url}`);
}
for (const item of index) {
  if(typeof item.label!=='string'||!item.label.trim()||seen.has(item.id))throw new Error('Invalid/duplicate index entry');
  seen.add(item.id);
  const home=validateHome(JSON.parse(await readFile(overrides.get(item.id)??localFile(root,item.url),'utf8')));
  if(item.id!==home.id)throw new Error('Index id and home id differ');
  if(home.splat)await artifact(home.splat.url,home.splat.sha256);
  if(home.bakedMesh)await artifact(home.bakedMesh.url,home.bakedMesh.sha256);
  for(const fixture of home.meshInterior?.fixtures||[])if(fixture.material?.textureUrl)await artifact(fixture.material.textureUrl,fixture.material.textureSha256);
  for(const [id,url] of Object.entries(quality.homes[home.id] || {})) {
    if(!home.meshInterior?.fixtures.some(f=>f.id===id&&f.type==='photo-panel'))throw new Error(`Unknown quality-mask face: ${home.id}/${id}`);
    await artifact(url,quality.hashes?.[url]);
  }
  log(`${home.id}: schema valid ${home.kind}, ${home.rooms.length} rooms (render unverified)`);
}
const summary={mode:allowMissingArtifacts?'source-checkout':'strict',homes:seen.size,
  presentArtifacts:checked.size,hashedArtifacts:[...checked.values()].filter(Boolean).length,
  missingArtifacts:missing.size,missingPaths:[...missing].sort(),renderVerified:false};
log(JSON.stringify(summary));
return summary;
}

if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
  const args=process.argv.slice(2);
  const at=args.indexOf('--home-overrides'),homeOverrides=at>=0?args[at+1]:null;
  const flags=args.filter((_,i)=>at<0||(i!==at&&i!==at+1));
  if(at>=0&&!homeOverrides||flags.some(arg=>arg!=='--allow-missing-artifacts'))throw new Error('Usage: node check-data.mjs [--allow-missing-artifacts] [--home-overrides DIRECTORY]');
  await checkData({allowMissingArtifacts:args.includes('--allow-missing-artifacts'),homeOverrides});
}
