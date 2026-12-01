import {messages} from './messages.js';
const browseOnly=document.documentElement.hasAttribute('data-browse-only');
const $=id=>document.getElementById(id), tabs=browseOnly?['library']:['library','build','queue'];
let lang=new URLSearchParams(location.search).get('lang')||localStorage.getItem('roomtour-app-lang');
if (!['ko','en'].includes(lang)) lang='ko';
let tab=tabs.includes(location.hash.slice(1))?location.hash.slice(1):'library', homes=[],jobs=[],feedback='',faults=[],help=[];
const tr=(k,n)=>(messages[lang][k]??k).replace('{n}',String(n??''));
const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
function button(key,action,cls='action'){const b=node('button',tr(key),cls);b.type='button';b.onclick=action;return b;}
function link(text,href,cls){const a=node('a',text,cls);a.href=href;return a;}
function select(t){if(!tabs.includes(t))return;tab=t;history.replaceState(null,'','#'+t);render();}
function empty(title,help){const e=node('div',undefined,'empty');e.append(node('h2',tr(title)),node('p',tr(help)),button('build',()=>select('build'),'primary'));return e;}
function duration(seconds) {
  const whole=Math.floor(seconds);
  return tr('duration').replace('{m}',Math.floor(whole/60)).replace('{s}',whole%60);
}
function metrics(seconds,cost){return [seconds==null?null:duration(seconds),cost==null?tr('unknownCost'):tr('usd',Number(cost).toFixed(3))].filter(Boolean);}
const setText=(e,text)=>{if(e.textContent!==text)e.textContent=text;};
function reconcile(parent,items,make,update,emptyKeys) {
  const keys=new Map(Array.from(parent.children,e=>[e.dataset.id,e]));
  for(const [i,data] of items.entries()){
    const e=keys.get(data.id)||make(data);
    e.dataset.id=data.id; keys.delete(data.id);
    if(parent.children[i]!==e)parent.insertBefore(e,parent.children[i]??null);
    update(e,data);
  }
  if(items.length) {for(const e of keys.values())e.remove();}
  else if(parent.dataset.emptyLang!==lang||parent.firstChild?.className!=='empty'){
    parent.replaceChildren(empty(...emptyKeys));parent.dataset.emptyLang=lang;
  }
}
const sections = new Map();
function makeCard() {
  const e=node('article',undefined,'home-card'), thumb=node('div',undefined,'thumb'), img=node('img');
  const body=node('div',undefined,'card-body'), title=node('h3'), note=node('p',undefined,'card-note');
  const meta=node('p',undefined,'meta'), actions=node('div',undefined,'actions');
  const tour=link('','','primary'), replay=link('','','action');
  title.dataset.homeName=''; img.alt='';
  thumb.append(img); actions.append(tour,replay); body.append(title,note,meta,actions); e.append(thumb,body);
  e.parts={img,title,note,meta,tour,replay};return e;
}
function updateCard(e,h) {
  const {img,title,note,meta,tour,replay}=e.parts, base='/?home='+encodeURIComponent(h.id);
  tour.href=base+'&view=walk&lang='+lang;
  replay.href=base+'&replay=1&lang='+lang;replay.hidden=h.replay!==true;
  const src=new URL(h.plan,location.origin+'/').href;
  if(img.src!==src)img.src=src;
  setText(title,h.label.split(' · ')[0]);setText(tour,tr('tour'));setText(replay,tr('replay'));
  setText(note,h.note?.[lang]||'');note.hidden=!note.textContent;
  setText(meta,[tr('rooms',h.rooms),h.videos?tr(h.videos===1?'oneVideo':'videoCount',h.videos):null,...(h.mine?metrics(h.seconds,h.cost):[])].filter(Boolean).join(' · '));
}
function renderLibrary() {
  $('build-invite').hidden=browseOnly||homes.some(h=>h.mine);
  for(const key of ['mine','auto','draft','hand']){
    const items=homes.filter(h=>key==='mine'?h.mine:!h.mine&&h.kind===key);
    if(!items.length){sections.get(key)?.remove();sections.delete(key);continue;}
    let group=sections.get(key);
    if(!group){
      group=node('section',undefined,'home-group');group.dataset.kind=key;
      const title=node('h2'),count=node('span',undefined,'group-count'),intro=node('p',undefined,'group-intro');
      const heading=node('div',undefined,'group-heading'),grid=node('div',undefined,'card-grid');
      heading.append(title,count);group.append(heading,intro,grid);group.parts={title,count,intro,grid};
      sections.set(key,group);
    }
    const {title,count,intro,grid}=group.parts;
    setText(title,tr(key+'Group'));setText(count,String(items.length));setText(intro,tr(key+'Info'));
    reconcile(grid,items,makeCard,updateCard);
  }
  let position=0;
  for(const key of ['mine','auto','draft','hand']){
    const group=sections.get(key);
    if(!group)continue;
    const current=$('cards').children[position++];
    if(current!==group)$('cards').insertBefore(group,current||null);
  }
}
function makeJob(j){
  const e=node('article',undefined,'job'),info=node('div'),badge=node('span',undefined,'badge'),title=node('h3'),meta=node('p',undefined,'meta');
  title.dataset.userText='';
  const details=['stage','reason','cancelInfo'].map(()=>node('p',undefined,'detail'));
  const actions=node('div',undefined,'actions'),live=link('','','action'),cancel=button('cancel',async()=>{try{await request('/api/jobs/'+j.id+'/cancel',{method:'POST'});await refresh();}catch{showError();}});
  actions.append(live,cancel);info.append(badge,title,meta,...details);e.append(info,actions);e.parts={badge,title,meta,details,cancel,live};return e;
}
function updateJob(e,j){
  const {badge,title,meta,details,cancel,live}=e.parts;
  setText(badge,tr(j.status));setText(title,j.title);setText(meta,metrics(j.seconds,j.cost).join(' · '));
  const values=[j.status==='building'?tr('stage')+' · '+tr(j.stage||'preparing'):'',j.reason?tr('reason')+' · '+tr(j.reason):'',
    ['building','interrupted','canceled'].includes(j.status)?tr('cancelInfo'):''];
  details.forEach((d,i)=>{d.hidden=!values[i];setText(d,values[i]);});
  cancel.hidden=!['building','queued'].includes(j.status);setText(cancel,tr('cancel'));
  live.href='/app/live.html?id='+j.id+'&lang='+lang;setText(live,tr('watchBuild'));live.hidden=j.status!=='building';
}
function render(){
  document.documentElement.lang=lang;document.title=tr(tab)+' · '+tr('brand');$('brand').textContent=tr('brand');
  for(const l of ['ko','en']){$(l).textContent=tr(l);$(l).setAttribute('aria-pressed',String(lang===l));}
  document.querySelectorAll('[data-t]').forEach(e=>e.textContent=tr(e.dataset.t));
  if (browseOnly) {
    const link = document.createElement('a');
    link.href = 'https://github.com/bumjopark/3dhometour';
    link.textContent = lang === 'en' ? 'GitHub repository' : 'GitHub 저장소';
    document.querySelector('[data-t=browseOnly]').append(' ', link);
  }
  document.querySelectorAll('[data-tab]').forEach(e=>{const k=e.dataset.tab;e.textContent=tr(k);e.setAttribute('aria-current',tab===k?'page':'false');$(k).hidden=tab!==k;});
  $('about-link').href='./about.html?lang='+lang;
  renderLibrary();
  if(browseOnly)return;
  $('filename').textContent=$('plan').files[0]?.name||tr('noFile');
  reconcile($('jobs'),jobs,makeJob,updateJob,['queueEmpty','queueHelp']);
  renderUploads();
  $('feedback').textContent=feedback?tr(feedback)+(faults.length?' · '+faults.join(', '):'')+(help.length?' · '+tr('fixHelp')+' '+help.join(' / '):''):'';
}
async function request(url,options={}) {
  const r=await fetch(url,{...options,headers:{...(options.method?{'X-Roomtour':'1'}:{}),...options.headers}});
  const data=await r.json();if(!r.ok)throw Error(data.error||'error');return data;
}
function showError(){$('network').textContent=tr('network');}
let refreshing=false;
async function refresh(){
  if(refreshing)return;
  refreshing=true;
  try{
    const [catalog,queue]=await Promise.all([request('/homes/index.json'),browseOnly?[]:request('/api/jobs')]);
    homes=catalog.filter(h=>h.mine||h.kind);jobs=queue;render();$('network').textContent='';
  }catch{showError();}finally{refreshing=false;}
}
for(const l of ['ko','en'])$(l).onclick=()=>{lang=l;localStorage.setItem('roomtour-app-lang',l);const u=new URL(location.href);u.searchParams.set('lang',l);history.replaceState(null,'',u);render();};
document.querySelectorAll('[data-tab]').forEach(e=>e.onclick=()=>select(e.dataset.tab));
window.addEventListener('hashchange',()=>{tab=tabs.includes(location.hash.slice(1))?location.hash.slice(1):'library';render();});
const uploads=[];
let submitting=false;
function renderUploads(){
  for(const row of uploads){
    setText(row.label,row.error?tr(row.error):row.token?tr('fileReady'):tr('uploadPercent',row.percent));
    setText(row.remove,tr('removeFile'));row.remove.disabled=submitting;
    row.progress.hidden=!!(row.token||row.error);row.progress.value=row.percent;
  }
  $('submit').disabled=submitting||uploads.some(r=>!r.token);
}
async function discard(token){
  if(token)await request('/api/video-uploads?upload='+encodeURIComponent(token),{method:'DELETE'}).catch(()=>{});
}
function addFile(file){
  const item=node('li'), info=node('div'), name=node('strong',file.name), label=node('small'),progress=node('progress');
  progress.max=100;
  name.dataset.userText='';
  const row={label,progress,percent:0,token:null,removed:false};
  row.remove=button('removeFile',()=>{
    row.removed=true;row.xhr?.abort();void discard(row.token);
    uploads.splice(uploads.indexOf(row),1);item.remove();renderUploads();
  });
  info.append(name,label,progress);item.append(info,row.remove);uploads.push(row);$('upload-list').append(item);
  const ext=file.name.match(/\.[a-z0-9]+$/i)?.[0]?.toLowerCase();
  if(!['.mp4','.m4v','.mov','.webm','.mkv'].includes(ext))row.error='invalid-video';
  else if(file.size>4*1024**3)row.error='video-large';
  if(row.error){renderUploads();return;}
  const xhr=new XMLHttpRequest();row.xhr=xhr;
  xhr.open('POST','/api/video-uploads?ext='+encodeURIComponent(ext));xhr.setRequestHeader('X-Roomtour','1');xhr.responseType='json';
  xhr.upload.onprogress=e=>{
    if(e.lengthComputable)row.percent=Math.min(99,Math.floor(100*e.loaded/e.total));
    renderUploads();
  };
  xhr.onload=()=>{
    if(xhr.status===201 && xhr.response?.upload){
      row.token=xhr.response.upload;if(row.removed)void discard(row.token);
    }else row.error=xhr.status===413?'video-large':xhr.response?.error==='video-space'?'video-space':'invalid-video';
    renderUploads();
  };
  xhr.onerror=()=>{row.error='network';renderUploads();};xhr.send(file);renderUploads();
}
function bindBuildControls(){
  $('build-invite').querySelector('a').onclick=e=>{e.preventDefault();select('build');};
  $('check').onclick=async()=>{feedback='checking';faults=[];help=[];$('check').disabled=true;render();try{const d=await request('/api/check');feedback=d.passed?'ready':'checkFailed';faults=d.issues;help=d.help||[];}catch{feedback='network';}finally{$('check').disabled=false;render();}};
  $('video-files').onchange=e=>{
    for(const file of e.target.files){
      if(uploads.length===5){feedback='video-count';break;}
      addFile(file);
    }
    e.target.value='';render();
  };
  $('plan').onchange=render;
  $('form').onsubmit=async e=>{e.preventDefault();const file=$('plan').files[0];faults=[];help=[];feedback='uploading';submitting=true;render();
    try{if(!file)throw Error('missingFile');if(file.size>30*1024*1024)throw Error('too-large');const ext=file.name.match(/\.[a-z]+$/i)?.[0]?.toLowerCase()||'';
      const videos=[...$('videos').value.split(/\r?\n/).map(v=>v.trim()).filter(Boolean),...uploads.map(r=>({upload:r.token}))];
      if(!videos.length||videos.length>5)throw Error('video-count');
      const {upload}=await request('/api/uploads?ext='+encodeURIComponent(ext),{method:'POST',body:file});
      const job=await request('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({upload,title:$('title').value,videos})});
      $('form').reset();feedback='';location.assign('/app/live.html?id='+job.id+'&lang='+lang);
    }catch(err){feedback=messages[lang][err.message]?err.message:'error';}finally{submitting=false;render();}
  };
}
if(browseOnly){
  document.querySelectorAll('[data-tab=build],[data-tab=queue]').forEach(b=>b.hidden=true);
  document.querySelector('[data-t=browseOnly]').hidden=false;
}else{
  bindBuildControls();
}
render();void refresh();
if(!browseOnly)setInterval(refresh,2000);
