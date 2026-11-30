import {build} from '../viewer/node_modules/esbuild/lib/main.js';
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),output=resolve(process.argv[2] || '');
const overrideIndex=process.argv.indexOf('--panorama-config'),override=overrideIndex<0?null:resolve(process.argv[overrideIndex+1]);
const baselineIndex=process.argv.indexOf('--baseline-exterior-config'),baseline=baselineIndex<0?null:resolve(process.argv[baselineIndex+1]);
const layersIndex=process.argv.indexOf('--layers-config'),layers=layersIndex<0?null:resolve(process.argv[layersIndex+1]);
const controlIndex=process.argv.indexOf('--source-control'),controlPath=controlIndex<0?null:resolve(process.argv[controlIndex+1]);
if(controlPath&&!controlPath.startsWith(root+'/data/experiments/'))throw Error('Private control required');
const control=controlPath?JSON.parse(readFileSync(controlPath,'utf8')):null;
const overrides=[['exterior-panorama',override],['exterior-published',baseline],['exterior-layers',layers]].filter(([,path])=>path);
if(overrides.some(([,path])=>!path.startsWith(root+'/data/experiments/')))throw Error('Private experiment override required');
if(!output.startsWith(root+'/data/experiments/') || existsSync(output))throw Error('Use a new private data/experiments output directory');
mkdirSync(output,{recursive:true});
const r=await build({absWorkingDir:root+'/viewer',entryPoints:['src/main.js','src/experiments.js'],bundle:true,splitting:true,format:'esm',outdir:output+'/assets',minify:true,sourcemap:true,target:['es2022'],metafile:true,
  plugins:[...(control?[{name:'private-control',setup(b){b.onLoad({filter:/\.(js|json)$/},args=>{if(args.path!==root+'/'+control.file)return null;const before=readFileSync(args.path,'utf8');if(before.split(control.from).length!==2)throw Error('Control must replace exactly one occurrence');return {contents:before.replace(control.from,control.to),loader:args.path.endsWith('.json')?'json':'js'};});}}]:[]),... (overrides.length?[{name:'private-panorama',setup(b){b.onLoad({filter:/exterior-(panorama|published|layers)\.json$/},args=>{const match=overrides.find(([name])=>args.path===root+'/configs/visual/'+name+'.json');return match?{contents:readFileSync(match[1],'utf8'),loader:'json'}:null;});}}]:[])]});
writeFileSync(output+'/meta.json',JSON.stringify(r.metafile,null,2)+'\n');
const inputs=Object.entries(r.metafile.inputs).map(([key,metadata])=>{
  // esbuild appends import attributes to a module's display key, not its disk path.
  const suffix=key.lastIndexOf(' with {');
  const path=metadata.with && suffix>=0 ? key.slice(0,suffix) : key;
  return {path,...(metadata.with ? {metafile_key:key,attributes:metadata.with} : {}),
    sha256:createHash('sha256').update(readFileSync(resolve(root+'/viewer',path))).digest('hex')};
});
writeFileSync(output+'/inputs.json',JSON.stringify({inputs,control:controlPath?{path:controlPath,sha256:createHash('sha256').update(readFileSync(controlPath)).digest('hex'),...control}:null,overrides:overrides.map(([name,path])=>({original:'configs/visual/'+name+'.json',path,sha256:createHash('sha256').update(readFileSync(path)).digest('hex')}))},null,2)+'\n');
console.log('Private assets:',output+'/assets');
