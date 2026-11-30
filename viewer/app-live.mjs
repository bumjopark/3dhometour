import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {extname, join, resolve, sep} from 'node:path';
import {realpath, stat} from 'node:fs/promises';
import {readJson} from './app-queue.mjs';

const exec = promisify(execFile);
const sources = ['report.json','ocr-result/ocr.json','plan/plan-audit.json','plan/home.json',
  'required-fixtures/home.json','furnished/home.json','home.json','navigation.json',
  'video-classification/progress.json','video-fusion/coarse/progress.json','window-view/report.json','window-view/scan/input/job.json','window-view/neighbor-scan/input/job.json'];

export function liveReader({root,work,python,prefix=[]}) {
  const records = new Map();
  let serial = Promise.resolve();
  async function version(id,job) {
    const run = join(work,'runs',id);
    const paths = [run,...sources.map(p=>join(run,p)),join(work,'inputs',id),join(work,'homes',id,'outside.webp'),join(work,'app/uploads',job.upload)];
    return (await Promise.all(paths.map(async p=>{
      try {const s=await stat(p,{bigint:true});return [s.ino,s.size,s.mtimeNs].join('.');} catch{return '-';}
    }))).join('/');
  }
  return async job=>{
    const id=job.id, entry=records.get(id) ?? {};
    records.set(id,entry);
    if(entry.pending)return entry.pending;
    const stamp=await version(id,job);
    if(stamp===entry.stamp)return entry.snapshot;
    if(entry.pending)return entry.pending;
    const execute=async()=>{
      const argv=[...prefix,python,'scripts/roomtour.py','live','--id',id];
      try {
        const {stdout}=await exec(argv[0],argv.slice(1),{cwd:root,maxBuffer:8*1024*1024,timeout:30000});
        entry.snapshot=JSON.parse(stdout);entry.stamp=stamp;
      } catch {
        // A writer may have just replaced the plan directory or truncated a JSON file.
      }
      return entry.snapshot ?? {epoch:null,stages:[],preview:null,progress:{}};
    };
    entry.pending=serial.then(execute).finally(()=>{entry.pending=null;});
    serial=entry.pending.catch(()=>{});
    return entry.pending;
  };
}

export async function frameFile(root,work,id,index) {
  if(!Number.isSafeInteger(index) || index<0)return null;
  const dir=join(work,'runs',id,'video-fusion','coarse');
  const row=readJson(join(dir,'progress.json'))?.rows?.[index];
  if(typeof row?.image!=='string')return null;
  const path=resolve(root,row.image);
  if(!path.startsWith(dir+sep) || extname(path)!=='.jpg' || await realpath(path).catch(()=>null)!==path)return null;
  return path;
}
