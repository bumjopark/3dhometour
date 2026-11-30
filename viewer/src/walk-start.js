import { roomView } from './viewpoints.js';

const number=(params,key)=>{
  const raw=params.get(key);
  if(raw===null || raw.trim()==='')return null;
  const value=Number(raw);return Number.isFinite(value)?value:null;
};
// Public tour links use existing, validated room spawns. Arbitrary x/z positions
// are intentionally not part of the URL interface.
export function walkStart(params,rooms) {
  if(params.get('view')!=='walk')return null;
  const requested=params.get('room');
  const kind=r=>r.autoKind??r.id.replace(/\d+$/,'');
  const room=rooms.find(r=>r.id===requested)??rooms.find(r=>kind(r)===requested)
    ??rooms.find(r=>kind(r)==='living')??rooms[0];
  if(!room)return null;
  const pose=roomView(room),heading=number(params,'heading'),pitch=number(params,'pitch');
  if(heading!==null)pose.yaw=Math.atan2(Math.sin(heading),Math.cos(heading));
  if(pitch!==null)pose.pitch=Math.max(-1.35,Math.min(1.35,pitch));
  return {room:room.id,...pose};
}
