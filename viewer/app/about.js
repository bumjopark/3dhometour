import {messages} from './messages.js';

const browseOnly=document.documentElement.hasAttribute('data-browse-only');
const params=new URLSearchParams(location.search);
let lang=(params.get('lang')||localStorage.getItem('roomtour-app-lang'))==='en'?'en':'ko';
const films=document.getElementById('films');
function translate(){
  const t=messages[lang];
  document.documentElement.lang=lang;document.title=t.about+' · Roomtour';
  document.querySelectorAll('[data-t]').forEach(el=>{el.textContent=t[el.dataset.t];});
  if (browseOnly) {
    const link = document.createElement('a');
    link.href = 'https://github.com/bumjopark/3dhometour';
    link.textContent = lang === 'en' ? 'GitHub repository' : 'GitHub 저장소';
    document.querySelector('[data-t=browseOnly]').append(' ', link);
  }
  document.querySelectorAll('[data-alt]').forEach(el=>{el.alt=t[el.dataset.alt];});
  document.querySelectorAll('[data-film]').forEach(el=>{el.title=t[el.dataset.film];});
  document.querySelectorAll('[data-destination]').forEach(a=>{a.href='./?lang='+lang+'#'+a.dataset.destination;});
  document.getElementById('brand').href='./?lang='+lang;
  for(const l of ['ko','en'])document.getElementById(l).setAttribute('aria-pressed',String(lang===l));
}
for(const l of ['ko','en'])document.getElementById(l).onclick=()=>{
  lang=l;localStorage.setItem('roomtour-app-lang',l);
  const u=new URL(location.href);u.searchParams.set('lang',l);history.replaceState(null,'',u);translate();
};
if(browseOnly){
  document.querySelector('[data-destination=build]').hidden=true;
  document.querySelector('[data-t=browseOnly]').hidden=false;
}
translate();
const response=await fetch('./landing.json');
if(response.ok){
  const videos=await response.json();
  for(const key of ['build','walk']){
    const id=videos[key];if(typeof id!=='string'||!/^[-_a-zA-Z0-9]{11}$/.test(id))continue;
    const card=document.createElement('button'),image=document.createElement('img'),label=document.createElement('span');
    image.src='./step-'+key+'.webp';image.alt='';label.dataset.t=key+'Film';
    card.type='button';card.append(image,label);films.append(card);films.hidden=false;
    card.onclick=()=>{
      const player=document.createElement('iframe');
      player.dataset.film=label.dataset.t;player.title=messages[lang][label.dataset.t];
      player.src='https://www.youtube-nocookie.com/embed/'+id+'?autoplay=1';
      player.allow='autoplay; encrypted-media; picture-in-picture';player.allowFullscreen=true;
      card.replaceWith(player);
    };
  }
  translate();
}
