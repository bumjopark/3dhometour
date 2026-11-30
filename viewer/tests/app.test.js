import test from 'node:test';
import assert from 'node:assert/strict';
import {messages} from '../app/messages.js';
import {validateInput} from '../app-queue.mjs';

test('both app languages have complete translations and matching substitutions',()=>{
  assert.deepEqual(Object.keys(messages.ko).sort(),Object.keys(messages.en).sort());
  for (const [key,value] of Object.entries(messages.ko)) {
    assert.ok(value.trim() && messages.en[key].trim(),key);
    assert.equal(value.includes('{n}'),messages.en[key].includes('{n}'),key);
  }
});
test('build requests accept a leading dash and one to five YouTube videos',()=>{
  const input={title:'-84',videos:['-abcdefghij']};
  assert.ok(validateInput(input));
  assert.ok(validateInput({...input,videos:['https://www.youtube.com/watch?v=-abcdefghij']}));
  for (const videos of [[],Array(6).fill('-abcdefghij'),['incorrect']]) assert.equal(validateInput({...input,videos}),false);
  for (const title of ['','<>','a'.repeat(81),'two\nlines']) assert.equal(validateInput({...input,title}),false);
});

import {liveText, replayText} from '../src/replay-text.js';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp, readFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

test('live and replay text have the same nonempty entries in both languages',()=>{
  for(const table of [liveText,replayText]){
    assert.deepEqual(Object.keys(table.ko).sort(),Object.keys(table.en).sort());
    for(const language of Object.values(table))for(const value of Object.values(language)){
      assert.ok(typeof value==='function' || value.trim());
    }
  }
});

test('losing the app process ends the build group without restarting the app',async()=>{
  const work=await mkdtemp(join(tmpdir(),'roomtour-app-test-'));
  const pidFile=join(work,'group');
  const task="import os,sys,subprocess,time; from pathlib import Path; subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']); Path(sys.argv[1]).write_text(str(os.getpgrp())); time.sleep(30)";
  const module=new URL('../app-queue.mjs',import.meta.url).href;
  const app=spawn(process.execPath,['--input-type=module','-e',`
    import {BuildQueue} from ${JSON.stringify(module)};
    const q=new BuildQueue({root:process.cwd(),work:process.argv[1],python:'python3',config:'offline',
      command:['python3','-c',process.argv[2],process.argv[3]]});
    q.add({title:'test',videos:['abcdefghijk'],upload:'plan.png'});
  `,work,task,pidFile],{cwd:new URL('../../',import.meta.url),stdio:'ignore'});
  const ended=once(app,'exit');
  async function until(check,ms){
    const end=Date.now()+ms;
    do{if(await check())return true;await delay(30);}while(Date.now()<end);
    return false;
  }
  try{
    let group;
    assert.ok(await until(async()=>{try{group=Number(await readFile(pidFile));return group>0;}catch{return false;}},10000));
    const start=Date.now();app.kill('SIGKILL');await ended;
    assert.ok(await until(()=>{try{process.kill(-group,0);return false;}catch(e){return e.code==='ESRCH';}},10000-(Date.now()-start)));
  }finally{if(app.exitCode===null && app.signalCode===null)app.kill('SIGKILL');await rm(work,{recursive:true,force:true});}
});

import {liveStages} from '../src/live-stages.js';
import {inputError} from '../app-queue.mjs';
test('only video preparation is current until the manifest exists',()=>{
  const ids=['card','read','rooms'];
  for(const [ready,expected] of [[false,'prepare'],[true,'card'],[undefined,'card']]){
    const state=liveStages(ids,[],true,ready);
    assert.deepEqual(state.ids.filter(id=>id===state.next),[expected]);
    assert.equal(state.received.has('prepare'),ready===true);
  }
});
test('each video input error has its own message in both app languages',()=>{
  for(const [videos,expected] of [[[],'video-count'],[['local-abcde'],'reserved-video-id'],
    [['abcdefghijk','https://youtu.be/abcdefghijk'],'duplicate-video'],[['invalid!'],'invalid-video']]){
    assert.equal(inputError({title:'home',videos}),expected);
    for(const table of Object.values(messages))assert.ok(table[expected].trim());
  }
  for(const lang of Object.keys(messages))for(const k of ['videoPrep','convert','downloadVideo'])
    assert.ok(messages[lang][k].trim());
});
