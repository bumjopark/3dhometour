import * as THREE from 'three';
import {createBuildReplay,formatClock} from './build-replay.js';
import {stageTitle,stageIds,describeStage,liveText} from './replay-text.js';
import {liveStages} from './live-stages.js';
import {messages} from '../app/messages.js';

const params=new URLSearchParams(location.search),id=params.get('id'),lang=(params.get('lang')||localStorage.getItem('roomtour-app-lang'))==='en'?'en':'ko';
const $=key=>document.getElementById(key), t=k=>liveText[lang][k]??messages[lang][k]??k;
const set=(el,v)=>{if(el.textContent!==String(v))el.textContent=v;};
document.documentElement.lang=lang;
for(const l of ['ko','en']){
 $(l).setAttribute('aria-pressed',String(lang===l));
 $(l).onclick=()=>{localStorage.setItem('roomtour-app-lang',l);params.set('lang',l);location.search=params;};
}
for(const [el,key] of Object.entries({back:'queue','stage-heading':'heading','current-label':'stage','elapsed-label':'elapsed','total-label':'total','cost-label':'cost',cancel:'cancel',tour:'tour',replay:'replay','cancel-note':'cancelInfo',waiting:'waiting'}))set($(el),t(key));
$('back').href='/app/?lang='+lang+'#queue';
const base='/api/jobs/'+encodeURIComponent(id);
let epoch,previous=[],actor,scene,camera,renderer,shown=0,limit=0,lastTime=0,first=true,current,lastStage='',lastBoxes='',lastFrames='';
const viewport=$('world');
function initialize(floor){
 if(!renderer){
   renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));viewport.prepend(renderer.domElement);
   scene=new THREE.Scene();scene.background=new THREE.Color('#edf1ee');scene.add(new THREE.HemisphereLight(0xffffff,0xb3bbae,2.2));
   const sun=new THREE.DirectionalLight(0xfff4de,2);sun.position.set(12,25,14);scene.add(sun);
 }
 const w=viewport.clientWidth||1,h=viewport.clientHeight||1,cx=(floor.minX+floor.maxX)/2,cz=(floor.minZ+floor.maxZ)/2;
 const span=Math.max((floor.maxX-floor.minX)*1.25*h/w,(floor.maxZ-floor.minZ)*1.3,1);
 camera??=new THREE.OrthographicCamera();Object.assign(camera,{left:-span*w/h/2,right:span*w/h/2,top:span/2,bottom:-span/2,near:.1,far:200});
 camera.position.set(cx,floor.y+35,cz+15);camera.lookAt(cx,floor.y,cz);camera.updateProjectionMatrix();camera.updateMatrixWorld();renderer.setSize(w,h,false);
}
function reset(){actor?.dispose();actor=null;previous=[];limit=shown=0;lastBoxes='';lastFrames='';}
const stageKey=s=>JSON.stringify(s);
function drawing(s){
 const revision=JSON.stringify(s.epoch),rows=s.stages||[];
 if(epoch!==revision || previous.some((r,i)=>r!==stageKey(rows[i])))reset();
 epoch=revision;
 const useWorld=!!s.floor && rows.some(row=>row.id==='read');
 viewport.hidden=!useWorld;$('sheet').hidden=useWorld;$('waiting').hidden=!!s.preview||useWorld;
 if(!useWorld && s.preview){
   const {image,size,words}=s.preview, key=JSON.stringify([revision,size,words]);
   const url=new URL(image,location.href).href;
   if($('plan-image').src!==url)$('plan-image').src=url;
   $('plan-image').hidden=false;
   if(key!==lastBoxes){
     lastBoxes=key;$('boxes').setAttribute('viewBox','0 0 '+size.join(' '));
     $('boxes').replaceChildren(...words.map(word=>{
       const [x,y,x2,y2]=word.box,r=document.createElementNS('http://www.w3.org/2000/svg','rect');
       for(const [k,v] of Object.entries({x,y,width:x2-x,height:y2-y}))r.setAttribute(k,v);
       return r;
     }));
   }
 }
 if(useWorld){
   if(!actor){
     initialize(s.floor);
     const starting=first?rows:rows.slice(0,1);
     actor=createBuildReplay({scene,camera,viewport,log:{...s,stages:starting,schema:1},lang,live:true});
     actor.start(0);limit=actor.schedule.stages.at(-1).end;shown=first?limit:actor.schedule.intro;
     previous=starting.map(stageKey);
   }
   for(const row of rows.slice(previous.length)){
     actor.append(row,s.exterior);previous.push(stageKey(row));limit=actor.schedule.stages.at(-1).end;
   }
 }
 if(useWorld)actor.updateExterior(s.exterior);
 current=s;
}
function drawFrame(now){
 if(actor && !viewport.hidden){
   const was=shown;shown=Math.min(limit,shown+Math.max(0,(now-lastTime)/1000));
   if(was!==shown || now-lastRender>750){actor.hold(shown);actor.update(0);renderer.render(scene,camera);if(current)updateCaption(current);lastRender=now;}
 }
 lastTime=now;requestAnimationFrame(drawFrame);
}
let lastRender=-Infinity;
requestAnimationFrame(drawFrame);
new ResizeObserver(()=>{if(actor && current?.floor){initialize(current.floor);lastRender=-Infinity;}}).observe(viewport);
function updateCaption(s,next=$('stages').querySelector('[aria-current="step"]')?.dataset.stage){
 if(s.job.status==='building' && s.manifestReady===false){
   const info=s.prepare,title=$('now'),desc=$('description');
   title.dataset.stage=desc.dataset.stage='prepare';set(title,t('videoPrep'));
   set(desc,info?t(info.phase==='convert'?'convert':'downloadVideo')+' '+info.number+'/'+info.total+(info.phase==='convert'?' · '+info.percent+'%':''):'');
   return;
 }
 const playing=shown<limit && actor?.schedule.stages.find(r=>r.start<=shown && shown<r.end);
 const row=playing && s.stages.find(r=>r.id===playing.id);
 const windowGroup={search:'ext-search',download:'ext-search',scan:'ext-scan',frames:'ext-scan',
   neighbors:'ext-room',room:'ext-room',view:'ext-room',photo:'ext-photo'}[s.progress?.window?.current];
 const id=row?.id || (s.job.status==='building' && (windowGroup || next)) || s.stages.at(-1)?.id;
 const title=$('now'),description=$('description');
 title.dataset.stage=description.dataset.stage=id||'preview';
 set(title,id?stageTitle(row||s.stages.find(r=>r.id===id)||{id},lang):t('preview'));
 set(description,row?describeStage(row,lang):'');
}
function updateStages(s){
 const rows=s.stages||[], active=s.job.status==='building';
 const {ids,received,next}=liveStages(stageIds,rows,active,s.manifestReady);
 const sig=JSON.stringify([rows.map(r=>[r.id,r.title]),next,active,s.manifestReady]);
 if(sig!==lastStage){
   lastStage=sig;
   $('stages').replaceChildren(...ids.map(id=>{
     const li=document.createElement('li'),name=document.createElement('span'),status=document.createElement('small');
     li.dataset.stage=id;
     name.textContent=id==='prepare'?t('videoPrep'):stageTitle(received.get(id)??{id},lang);
     li.setAttribute('aria-current',id===next?'step':'false');
     status.textContent=t(received.has(id)?'done':id===next?'now':'pending');li.append(name,status);return li;
   }));
 }
 const window=s.progress?.window,video=s.progress?.video,group=window?.steps.at(-1);
 updateCaption(s,next);
 let counts='';
 if(window){
   counts=t('window')+' · '+t(window.current||window.outcome||'search');
   if(window.submitted!=null)counts+=' · '+t('submittedVideos')+' '+window.submitted;
   if(group)counts+=' · '+t(group.id)+' ('+t('done')+') · '+Object.entries(group.counts).map(([k,v])=>t(k)+' '+v).join(' · ');
 }else if(video)counts=t('scenes')+' · '+video.completed+' / '+(video.total??'—');
 $('progress').hidden=!counts;set($('counts'),counts);
 const frames=video?.frames||[];const frameKey=JSON.stringify(frames);
 if(lastFrames!==frameKey){
   lastFrames=frameKey;
   $('frames').replaceChildren(...frames.map(f=>{
     const item=document.createElement('figure'),im=document.createElement('img'),caption=document.createElement('figcaption');
     im.alt='';im.src=base+'/frame/'+f.index;caption.textContent=formatClock(f.seconds)+' · '+t(f.room);
     item.append(im,caption);return item;
   }));
 }
}
function update(s){
 drawing(s);const j=s.job;document.title=j.title+' · Roomtour';set($('title'),j.title);set($('status'),t(j.status));
 set($('total'),formatClock(j.seconds));set($('elapsed'),j.stageSeconds==null?'—':formatClock(j.stageSeconds));
 set($('cost'),j.cost==null?t('unknownCost'):'$'+Number(j.cost).toFixed(4));set($('reason'),j.reason?t('reason')+' · '+t(j.reason):'');
 $('cancel').hidden=!['queued','building'].includes(j.status);$('cancel-note').hidden=!['building','canceled','interrupted'].includes(j.status);
 $('tour').hidden=$('replay').hidden=j.status!=='completed';$('tour').href='/?home='+id+'&view=walk'+(lang==='en'?'&lang=en':'');$('replay').href='/?home='+id+'&replay=1&lang='+lang;
 set($('current-stage'),j.status==='building'?t(j.stage||'preparing'):t(j.status));
 updateStages(s);first=false;
}
$('cancel').onclick=async()=>{await fetch(base+'/cancel',{method:'POST',headers:{'X-Roomtour':'1'}});};
async function poll(){
 try{const r=await fetch(base+'/live',{cache:'no-store'});if(!r.ok)throw Error();update(await r.json());set($('network'),'');}
 catch{set($('network'),t('network'));}
 setTimeout(poll,1500);
}
if(/^home-\d{8}-\d{6}$/.test(id))void poll();
