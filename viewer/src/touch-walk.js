// Touch input supplies the same movement intents as the keyboard. Navigation
// and collision remain owned by the viewer's single movement loop.
export function installTouchWalk({viewport, pad, isWalking, isBlocked, rotate}) {
  const held = new Set(), pointers = new Map();
  let look = null;
  const refresh = () => {
    held.clear();
    for (const direction of pointers.values()) held.add(direction);
    for (const button of pad.querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(held.has(button.dataset.move)));
    }
  };
  const clear = () => { pointers.clear(); look=null; refresh(); };
  pad.addEventListener('pointerdown', event => {
    const button=event.target.closest('button[data-move]');
    if (!button || !isWalking() || isBlocked()) return;
    event.preventDefault(); event.stopPropagation();
    button.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, button.dataset.move); refresh();
  });
  const release = event => { pointers.delete(event.pointerId); refresh(); };
  for (const type of ['pointerup','pointercancel','lostpointercapture']) pad.addEventListener(type,release);
  viewport.addEventListener('pointerdown',event => {
    if (!['touch','pen'].includes(event.pointerType) || event.target.tagName!=='CANVAS' || !isWalking() || isBlocked() || look) return;
    event.preventDefault(); viewport.focus({preventScroll:true});
    viewport.setPointerCapture(event.pointerId);
    look={id:event.pointerId,x:event.clientX,y:event.clientY};
  });
  viewport.addEventListener('pointermove',event => {
    if (!look || event.pointerId!==look.id || !isWalking() || isBlocked()) return;
    event.preventDefault(); rotate(event.clientX-look.x,event.clientY-look.y);
    look.x=event.clientX;look.y=event.clientY;
  });
  for(const type of ['pointerup','pointercancel','lostpointercapture'])viewport.addEventListener(type,event=>{if(look?.id===event.pointerId)look=null;});
  return {held,clear};
}
