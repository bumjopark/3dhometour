import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

import {cleanStale,localUpload,removeUpload} from './app-uploads.mjs';

export function readJson(file) {
  try { if (realpathSync(file) === file) return JSON.parse(readFileSync(file, 'utf8')); } catch {}
  return null;
}

export function inputError(input) {
  if (!input || typeof input.title !== 'string' || !input.title.trim() || [...input.title].length > 80 ||
      /[\p{Cc}<>]/u.test(input.title)) return 'bad-input';
  if (!Array.isArray(input.videos) || input.videos.length < 1 || input.videos.length > 5) return 'video-count';
  const seen = new Set();
  for (const value of input.videos) {
    const id=localUpload(value)?value.upload:youtubeId(value);
    if (!id) return 'invalid-video';
    if (id.startsWith('local-')) return 'reserved-video-id';
    if (seen.has(id)) return 'duplicate-video';
    seen.add(id);
  }
  return null;
}
export const validateInput = input => !inputError(input);
function youtubeId(value){
  if(typeof value!=='string' || value.length>2048)return null;
  let id=value;
  if(!/^[\w-]{11}$/.test(value)){
    let u;try{u=new URL(value);}catch{return null;}
    if(!['http:','https:'].includes(u.protocol)||u.username||u.password||u.port)return null;
    if(['youtu.be','www.youtu.be'].includes(u.hostname))id=u.pathname.slice(1);
    else if(['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'].includes(u.hostname)){
      if(u.pathname==='/watch' && u.searchParams.getAll('v').length===1)id=u.searchParams.get('v');
      else id=u.pathname.match(/^\/(?:shorts|embed|live)\/([\w-]{11})\/?$/)?.[1];
    }else return null;
  }
  return id && /^[\w-]{11}$/.test(id)?id:null;
}

const pending = new Set(['queued', 'building']);
export class BuildQueue {
  constructor({ root, work, python, config, ledger = join(work,'vlm-usage.jsonl'), command = [python, 'scripts/roomtour.py'] }) {
    Object.assign(this, { root, work, config, command, ledger, python });
    this.dir = join(work, 'app', 'jobs');
    mkdirSync(this.dir, { recursive: true });
    if (realpathSync(this.dir) !== this.dir) throw Error('Invalid job directory');
    this.jobs = new Map();
    this.uploads=join(work,'app','uploads');
    mkdirSync(this.uploads,{recursive:true});
    if(realpathSync(this.uploads)!==this.uploads)throw Error('Invalid upload directory');
    for (const name of readdirSync(this.dir).sort()) {
      if (!/^home-\d{8}-\d{6}\.json$/.test(name)) continue;
      const j = readJson(join(this.dir, name));
      if (!j || name !== j.id + '.json') throw Error('Invalid saved job');
      this.jobs.set(j.id, j);
      if (pending.has(j.status)) this.save(j, {status:'interrupted', ended:Date.now()});
      else this.releaseUploads(j);
    }
    cleanStale(this.uploads,new Set());
  }
  owns(name) {
    return [...this.jobs.values()].some(j=>j.videos?.some(v=>localUpload(v)&&v.upload===name));
  }
  releaseUploads(job){
    for(const v of job.videos||[])if(localUpload(v))removeUpload(this.uploads,v.upload);
  }
  save(job, fields) {
    Object.assign(job, fields);
    const file = join(this.dir, job.id + '.json'), tmp = file + '.' + randomUUID();
    writeFileSync(tmp, JSON.stringify(job), {flag:'wx', mode:0o600});
    renameSync(tmp, file);
    if(!pending.has(job.status))this.releaseUploads(job);
  }
  add({title, videos, upload}) {
    if (this.closed) throw Error('Queue is closing');
    let id;
    for (let stamp=Date.now(); ; stamp+=1000) {
      const iso = new Date(stamp).toISOString();
      id = 'home-' + iso.slice(0,10).replaceAll('-','') + '-' + iso.slice(11,19).replaceAll(':','');
      if (!this.jobs.has(id) && !['inputs','runs','homes'].some(d=>existsSync(join(this.work,d,id))) &&
          !existsSync(join(this.root,'viewer/dist/homes',id+'.json'))) break;
    }
    const job = {id, runId:randomUUID().replaceAll('-',''), title, videos, upload, status:'queued', created:Date.now()};
    this.save(job, {}); this.jobs.set(id, job); this.next(); return this.describe(job);
  }
  cost(j) {
    if (!j.runId) return j.cost ?? null;
    try {
      const file = statSync(this.ledger, {bigint:true});
      const stamp = [file.ino,file.size,file.mtimeNs].join('/');
      if (stamp !== this.ledgerStamp) {
        const totals = new Map();
        for (const line of readFileSync(this.ledger,'utf8').split('\n')) {
          if (!line.trim()) continue;
          const {run_id, estimated_cost_usd:usd} = JSON.parse(line);
          const sum = totals.has(run_id) ? totals.get(run_id) : 0;
          totals.set(run_id, sum === null || !Number.isFinite(usd) ? null : sum + usd);
        }
        this.totals = totals;
        this.ledgerStamp = stamp;
      }
      return this.totals.has(j.runId) ? this.totals.get(j.runId) : 0;
    } catch (e) { return e.code === 'ENOENT' ? 0 : null; }
  }
  describe(j) {
    const run = join(this.work, 'runs', j.id);
    const report = j.status==='building' ? readJson(join(run,'report.json')) : null;
    if (report) j.lastStage = report.stages?.at(-1)?.stage || report.stage || null;
    const stage = j.status==='building' && existsSync(join(run,'window-view')) ? 'window-view' : j.lastStage ?? null;
    if(stage!==j.displayStage || !j.stageStarted){
      j.displayStage=stage;
      const time=Date.parse(report?.stages?.at(-1)?.started_at);
      j.stageStarted=stage!=='window-view' && Number.isFinite(time) && time>=j.started && time<=Date.now()?time:Date.now();
    }
    return {id:j.id,title:j.title,status:j.status,stage, stageSeconds:j.status==='building'?(Date.now()-j.stageStarted)/1000:null,
      seconds:j.started ? Math.max(0, ((j.ended ?? Date.now()) - j.started)/1000) : 0, cost:this.cost(j), reason:j.reason??null};
  }
  next() {
    if (this.closed || this.active) return;
    const j = [...this.jobs.values()].find(x=>x.status==='queued');
    if (!j) return;
    this.save(j,{status:'building',started:Date.now()});
    const args = [...this.command.slice(1),'build','--model-config',this.config,'--id',j.id,'--plan',join(this.work,'app','uploads',j.upload),
      '--title='+j.title,...j.videos.map(v=>'--video='+(localUpload(v)?join(this.uploads,v.upload):v))];
    const proc = spawn(this.python, ['scripts/app_build_guard.py',join(this.dir,'build.lock'),this.command[0],...args], {
      cwd:this.root, detached:true, stdio:['pipe','pipe','ignore'], env:{...process.env, ROOMTOUR_USAGE_RUN_ID:j.runId},
    });
    let last='';
    proc.stdout.setEncoding('utf8').on('data',chunk=>{last=(last+chunk).slice(-32768);});
    this.active={j,proc};
    proc.on('error',()=>{}); // close follows both spawn failure and ordinary exit.
    proc.once('close', code=>{
      const active=this.active;
      let summary=readJson(join(this.work,'inputs',j.id,'summary.json'));
      if (!summary) try { summary=JSON.parse(last.trim().split('\n').at(-1)); } catch {}
      const status=active.final || (code===0 && summary?.outcome==='완성' ? 'completed' :
        summary?.outcome==='입력 보류' ? 'held':'failed');
      this.save(j,{status,ended:Date.now(),cost:summary?.estimated_cost_usd??null,
        reason:status==='failed'||status==='held' ? String(summary?.reason || summary?.issues?.join(', ') || 'build-failed').slice(0,400):null});
      this.active=null; active.done?.(); this.next();
    });
  }
  stopActive(status) {
    const active=this.active;
    if (!active || active.final) return;
    active.final=status;
    active.proc.stdin.end();
  }
  cancel(j) {
    if (j.status==='queued') this.save(j,{status:'canceled',ended:Date.now()});
    else if (this.active?.j===j) this.stopActive('canceled');
    return this.describe(j);
  }
  async close() {
    this.closed=true;
    for (const j of this.jobs.values()) if (j.status==='queued') this.save(j,{status:'interrupted',ended:Date.now()});
    if (this.active) {
      const done=new Promise(resolve=>{this.active.done=resolve;});
      this.stopActive('interrupted'); await done;
    }
  }
}
