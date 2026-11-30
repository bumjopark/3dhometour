// Mobile chrome only. Camera, house selection and collision stay in main.js.
import { t } from './tour-text.js';

export function installMobileTour({viewport,onMenuChange}) {
  const $=id=>document.getElementById(id),body=document.body;
  const narrow=matchMedia('(pointer:coarse) and (max-width:700px)');
  const short=matchMedia('(max-height:599px)');
  const buttons={rooms:$('mobile-rooms'),options:$('mobile-options'),home:$('mobile-home-menu')};
  let active=null;
  function close(focus=false) {
    const previous=active;active=null;
    for(const [name,button] of Object.entries(buttons)) {
      body.classList.remove('mobile-'+name+'-open');button.setAttribute('aria-expanded','false');
    }
    if(previous)onMenuChange(false);
    if(focus&&previous)buttons[previous].focus({preventScroll:true});
  }
  for(const [name,button] of Object.entries(buttons))button.addEventListener('click',()=>{
    if(!narrow.matches)return;
    const opening=active!==name;close();
    if(opening){active=name;body.classList.add('mobile-'+name+'-open');button.setAttribute('aria-expanded','true');onMenuChange(true);}
  });
  $('rooms').addEventListener('click',e=>{if(e.target.closest('.room-button'))close();});
  $('home-select').addEventListener('change',()=>close());
  for(const id of ['room-video','overview','walk','reset'])$(id).addEventListener('click',()=>close());
  $('mobile-evidence').addEventListener('click',()=>{close();$('evidence').click();});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&active){close(true);e.preventDefault();}});
  document.addEventListener('pointerdown',e=>{
    if(active&&!e.target.closest('.sidebar,.stage-toolbar'))close();
  });
  const fullscreen=$('tour-fullscreen');
  function syncFullscreen() {
    const entered=document.fullscreenElement===viewport;
    fullscreen.hidden=!(document.fullscreenEnabled&&viewport.requestFullscreen&&(narrow.matches||entered));
    fullscreen.setAttribute('aria-label',entered?t('fullscreenExit'):t('fullscreenEnter'));
    fullscreen.title=fullscreen.getAttribute('aria-label');
    fullscreen.setAttribute('aria-pressed',String(entered));
  }
  fullscreen.addEventListener('click',async()=>{
    close();
    try {
      if(document.fullscreenElement===viewport)await document.exitFullscreen();
      else await viewport.requestFullscreen();
      $('mobile-ui-status').textContent='';
    } catch {
      $('mobile-ui-status').textContent=t('fullscreenUnavailable');
    }
    syncFullscreen();
  });
  document.addEventListener('fullscreenchange',syncFullscreen);
  for(const media of [narrow,short])media.addEventListener('change',()=>{close();syncFullscreen();});
  syncFullscreen();
  return {isOpen:()=>active!==null};
}
