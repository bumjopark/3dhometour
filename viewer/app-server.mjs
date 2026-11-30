import { createServer } from 'node:http';
import { createServer as createLock } from 'node:net';
import { createHash, randomUUID } from 'node:crypto';
import { execFile } from 'node:child_process';
import { createReadStream } from 'node:fs';
import { mkdir, open, readFile, readdir, realpath, rename, stat, statfs, unlink } from 'node:fs/promises';
import { dirname, extname, join, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';
import { PRIVATE_EXTENSIONS } from './private-extensions.mjs';
import {localUpload, removeUpload, videoExtensions, videoUpload} from './app-uploads.mjs';
import {liveReader,frameFile} from './app-live.mjs';
import { BuildQueue, inputError, readJson } from './app-queue.mjs';

const root=dirname(dirname(fileURLToPath(import.meta.url))), dist=join(root,'viewer/dist'), app=join(root,'viewer/app');
const maxPlan=30*1024*1024;
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css','.json':'application/json',
  '.mp4':'video/mp4','.webp':'image/webp','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.svg':'image/svg+xml','.woff2':'font/woff2','.txt':'text/plain'};
const homeId=/^[a-z0-9][a-z0-9-]{1,63}$/;
const uploadId=/^[a-f0-9-]{36}\.[a-z]{2,5}$/;
const problem=(status,code)=>Object.assign(new Error(code),{status});
async function regular(path) {
  try { return await realpath(path)===path && (await stat(path)).isFile(); } catch { return false; }
}
function json(req,res,status,obj) {
  res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
  res.end(req.method==='HEAD'?undefined:JSON.stringify(obj));
}
async function send(req,res,file) {
  if (!await regular(file)) throw problem(404,'not-found');
  const {size}=await stat(file);
  let start=0,end=size-1,status=200;
  const headers={'Content-Type':mime[extname(file)]||'application/octet-stream','Accept-Ranges':'bytes','Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'};
  if (req.headers.range) {
    const m=/^bytes=(\d*)-(\d*)$/.exec(req.headers.range);
    if (m && (m[1]||m[2])) {
      start=m[1]?Number(m[1]):Math.max(0,size-Number(m[2]));
      end=m[1]&&m[2]?Math.min(end,Number(m[2])):end;
    }
    if (!m || (!m[1]&&!m[2]) || !Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start>end) {
      res.setHeader('Content-Range','bytes */'+size);throw problem(416,'invalid-range');
    }
    status=206;headers['Content-Range']='bytes '+start+'-'+end+'/'+size;
  }
  headers['Content-Length']=Math.max(0,end-start+1);
  res.writeHead(status,headers);
  if (!size||req.method==='HEAD') return res.end();
  const stream=createReadStream(file,{start,end});stream.on('error',()=>res.destroy());res.once('close',()=>stream.destroy());stream.pipe(res);
}

async function body(req,limit,handle,onChunk) {
  if (Number(req.headers['content-length'])>limit) throw problem(413,'too-large');
  let size=0;const chunks=[];
  for await (const chunk of req.iterator({destroyOnReturn:false})) {
    if ((size+=chunk.length)>limit) throw problem(413,'too-large');
    if(onChunk)await onChunk(size);
    if (handle) await handle.writeFile(chunk); else chunks.push(chunk);
  }
  if (!size) throw problem(400,'empty-input');
  return handle?null:Buffer.concat(chunks);
}

export async function startApp({port=4180,python,config,work,command,ledger,prefix=[]}) {
  if (!await regular(join(dist,'index.html'))) throw Error('Run npm ci and npm run build in viewer first.');
  if (!work.startsWith(root+sep) || !python || !config) throw Error('Invalid app settings');
  const uploads=join(work,'app/uploads');
  await mkdir(uploads,{recursive:true});
  if (await realpath(uploads)!==uploads) throw Error('Invalid upload directory');
  const suffixes=JSON.parse(await readFile(join(root,'configs/automation/input-raster.json'),'utf8')).accepted_suffixes;
  const guard=createLock(s=>s.end());
  const lockName='\0roomtour-'+createHash('sha256').update(work).digest('hex');
  await new Promise((ok,no)=>guard.once('error',no).listen(lockName,ok));
  let queue,server;
  try {
    queue=new BuildQueue({root,work,python,config,command,ledger});
    const snapshot=liveReader({root,work,python,prefix});
    async function catalogue() {
      const built=readJson(join(dist,'homes/index.json'));
      if (!Array.isArray(built)) throw Error('Invalid catalogue');
      const rows=[];
      for (const item of built) if (homeId.test(item.id) && await regular(join(dist,'homes',item.id+'.json'))) {
        rows.push({...item,replay:await regular(join(dist,'replay',item.id+'.json'))});
      }
      const privateRoot=join(work,'homes');
      if (await realpath(privateRoot).catch(()=>null)!==privateRoot) return rows;
      for (const id of (await readdir(privateRoot)).sort().reverse()) {
        if (!homeId.test(id)||id==='index'||await regular(join(dist,'homes',id+'.json'))) continue;
        const dir=join(privateRoot,id),home=readJson(join(dir,'home.json'));
        if (!home || home.id!==id || !await regular(join(dir,'replay.json')) || !await regular(join(dir,'plan.webp'))) continue;
        const s=readJson(join(work,'inputs',id,'summary.json'));
        rows.push({id,label:home.title||id,url:'./homes/'+id+'.json',mine:true,replay:true,rooms:home.rooms.length,plan:'./my/'+id+'/plan.webp',
          videos:new Set((home.videos||[]).map(v=>v.youtubeId||v.file||v.id).filter(Boolean)).size,
          seconds:s?.wall_seconds??null,cost:s?.estimated_cost_usd??null,
          ...(await regular(join(dir,'exterior.json'))?{exterior:'./my/'+id+'/exterior.json'}:{})});
      }
      return rows;
    }
    let checkPending;
    const reservations=new Map();
    async function reserve(name,bytes){
      const disk=await statfs(uploads);
      reservations.set(name,bytes);
      if([...reservations.values()].reduce((sum,v)=>sum+v,0)>disk.bavail*disk.bsize)throw problem(507,'video-space');
    }
    server=createServer(async(req,res)=>{
      res.setHeader('Cross-Origin-Resource-Policy','same-origin');
      res.setHeader('Content-Security-Policy',"frame-ancestors 'self'");
      try {
        const host=req.headers.host,actual=server.address().port;
        if (!['localhost:'+actual,'127.0.0.1:'+actual].includes(host)) throw problem(403,'forbidden');
        if (['POST','PUT','DELETE','PATCH'].includes(req.method) && (req.headers.origin!=='http://'+host || req.headers['x-roomtour']!=='1')) throw problem(403,'forbidden');
        const raw=req.url.split('?')[0];
        let path;try {path=decodeURIComponent(raw);} catch {throw problem(404,'not-found');}
        if(/^\/(?:my|api)\//.test(path) && req.headers['sec-fetch-site']==='cross-site')throw problem(403,'forbidden');
        if (!path.startsWith('/')||path.includes('//')||/[\\\x00-\x1f]/.test(path)||path.split('/').some(p=>p.startsWith('.'))||PRIVATE_EXTENSIONS.has(extname(path).toLowerCase())) throw problem(404,'not-found');
        const read=req.method==='GET'||req.method==='HEAD';
        if(req.method==='DELETE' && path==='/api/video-uploads'){
          const token=new URL(req.url,'http://localhost').searchParams.get('upload')||'';
          if(!videoUpload.test(token))throw problem(400,'invalid-video');
          if(queue.owns(token))throw problem(409,'upload-in-use');
          removeUpload(uploads,token);return json(req,res,200,{removed:true});
        }
        if (!read && req.method!=='POST') throw problem(405,'method-not-allowed');
        if (['/api/uploads','/api/video-uploads'].includes(path) && req.method==='POST') {
          const video=path==='/api/video-uploads',limit=video?4*1024**3:maxPlan;
          const ext=new URL(req.url,'http://localhost').searchParams.get('ext');
          if (video?!videoExtensions.has(ext):!suffixes.includes(ext)) throw problem(400,video?'invalid-video':'bad-plan');
          const id=randomUUID()+ext,tmp=join(uploads,id+'.part'),file=await open(tmp,'wx',0o600);
          try {
            const declared=Number(req.headers['content-length']||0);
            if(declared>limit)throw problem(413,'too-large');
            let checked=0;
            if(video)await reserve(id,2*declared);
            await body(req,limit,file,video?async size=>{
              if(!declared && (checked===0 || size-checked>=8*1024**2)){
                await reserve(id,2*size);checked=size;
              }
            }:null);
            await file.close();await rename(tmp,join(uploads,id));
          }
          catch(e){await file.close();await unlink(tmp).catch(()=>{});throw e;}
          finally{reservations.delete(id);}
          return json(req,res,201,{upload:id});
        }
        if (path==='/api/jobs'&&req.method==='POST') {
          let input;const data=await body(req,16384);
          try {input=JSON.parse(data);} catch {throw problem(400,'bad-input');}
          const reason=inputError(input);
          if(reason)throw problem(400,reason);
          if (typeof input.upload!=='string'||!uploadId.test(input.upload)||!await regular(join(uploads,input.upload))) throw problem(400,'bad-input');
          if(!suffixes.includes(extname(input.upload)))throw problem(400,'bad-plan');
          const files=input.videos.filter(localUpload);
          for(const v of files)if(!await regular(join(uploads,v.upload)))throw problem(400,'invalid-video');
          if(files.some(v=>queue.owns(v.upload)))throw problem(400,'upload-in-use');
          return json(req,res,201,queue.add(input));
        }
        const live=path.match(/^\/api\/jobs\/(home-\d{8}-\d{6})\/(live|frame)(?:\/([^/]+))?$/);
        if(live){
          if(!read)throw problem(405,'method-not-allowed');
          const [,id,kind,name]=live,job=queue.jobs.get(id);
          if(!job)throw problem(404,'not-found');
          if(kind==='live' && !name){
            const inputs=join(work,'inputs',id);
            const result=await snapshot(job);
            return json(req,res,200,{...result,job:queue.describe(job),manifestReady:await regular(join(inputs,'manifest.json')),
              prepare:readJson(join(inputs,'prepare.json'))});
          }
          if(kind==='live' && ['sheet.webp','plan.webp'].includes(name))return await send(req,res,join(work,'app/live',id,name));
          if(kind==='frame' && /^(?:0|[1-9]\d*)$/.test(name)){
            const file=await frameFile(root,work,id,Number(name));
            if(file)return await send(req,res,file);
          }
          throw problem(404,'not-found');
        }
        const job=path.match(/^\/api\/jobs\/(home-\d{8}-\d{6})(\/cancel)?$/);
        if (job) {
          const row=queue.jobs.get(job[1]);if (!row) throw problem(404,'not-found');
          if (job[2] ? req.method!=='POST' : !read) throw problem(405,'method-not-allowed');
          return json(req,res,200,job[2]?queue.cancel(row):queue.describe(row));
        }
        if (!read || path==='/api/uploads') throw problem(405,'method-not-allowed');
        if (path==='/api/jobs') return json(req,res,200,[...queue.jobs.values()].reverse().map(j=>queue.describe(j)));
        if (path==='/api/check') {
          checkPending??=promisify(execFile)(python,['scripts/roomtour.py','check','--model-config',config],{cwd:root,timeout:150000})
            .catch(e=>({stdout:e.stdout})).then(({stdout})=>{try{return JSON.parse(stdout);}catch{return {passed:false,issues:['check']};}}).finally(()=>{checkPending=null;});
          return json(req,res,200,await checkPending);
        }
        if (path==='/' || path==='/homes.html') {
          const params=new URL(req.url,'http://localhost').searchParams;
          if (!params.has('home')) {
            const lang=params.get('lang');
            res.writeHead(302,{Location:'/app/'+(['ko','en'].includes(lang)?'?lang='+lang:'')});
            return res.end();
          }
          path='/index.html';
        }
        if (path==='/homes/index.json') return json(req,res,200,await catalogue());
        if (path==='/app') { res.writeHead(308,{Location:'/app/'});return res.end(); }
        if (path.startsWith('/app/')) {
          const name=path.slice(5)||'index.html';
          if (!['index.html','app.js','app.css','messages.js','live.html','live.css','about.html','about.js','landing.json','step-input.webp','step-build.webp','step-walk.webp'].includes(name)) throw problem(404,'not-found');
          return await send(req,res,join(app,name));
        }
        if (path.startsWith('/my/')) {
          const [, ,id,name,...rest]=path.split('/');
          if(homeId.test(id) && name==='video' && rest.length===1 && /^[1-5]$/.test(rest[0])){
            const n=Number(rest[0]), dir=join(work,'inputs',id);
            const list=readJson(join(dir,'local-videos.json'));
            if(!list?.videos?.some(v=>v.number===n) || !await regular(join(work,'homes',id,'home.json')) ||
                await regular(join(dist,'homes',id+'.json')))throw problem(404,'not-found');
            return await send(req,res,join(dir,'video'+n+'.mp4'));
          }
          if (rest.length||!homeId.test(id)||!['plan.webp','outside.webp','exterior.json'].includes(name) ||
              await regular(join(dist,'homes',id+'.json'))) throw problem(404,'not-found');
          return await send(req,res,join(work,'homes',id,name));
        }
        if (/^\/(?:api|work)(?:\/|$)/.test(path)) throw problem(404,'not-found');
        const file=join(dist,path.endsWith('/')?path+'index.html':path);
        if (await regular(file)) return await send(req,res,file);
        const m=path.match(/^\/(homes|replay)\/([a-z0-9][a-z0-9-]{1,63})\.json$/);
        if (!m || await regular(join(dist,'homes',m[2]+'.json'))) throw problem(404,'not-found');
        return await send(req,res,join(work,'homes',m[2],m[1]==='homes'?'home.json':'replay.json'));
      } catch(e) {
        if (res.headersSent) return res.destroy();
        json(req,res,e.status||500,{error:e.status?e.message:'internal-error'});req.resume();
      }
    });
    await new Promise((ok,no)=>server.once('error',no).listen(port,'127.0.0.1',ok));
  } catch(e){guard.close();throw e;}
  return {server, async close(){const stopped=new Promise(ok=>server.close(ok));server.closeIdleConnections();await queue.close();await stopped;guard.close();}};
}

if (process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const [port,python,config,work,ledger,prefix]=process.argv.slice(2);
  try {
    const app=await startApp({port:Number(port),python,config,work,ledger,prefix:JSON.parse(prefix||'[]')});
    console.log('http://127.0.0.1:'+app.server.address().port+'/app/');
    let closing=false;
    const stop=()=>{if (!closing){closing=true;void app.close();}};
    process.on('SIGHUP',stop);process.on('SIGTERM',stop);process.on('SIGINT',stop);
  } catch(e){console.error(e.code==='EADDRINUSE'?'App port or queue is already in use':e.message);process.exitCode=1;}
}
