/** A route endpoint must identify its intended room even within arrival tolerance. */
import {canOccupy,roomAt} from './navigation.js';
export function validRoomTarget(point,room,home,margin=.13) {
  const [x0,z0,x1,z1]=room.bounds;
  return point.x>=x0+margin && point.x<=x1-margin && point.z>=z0+margin && point.z<=z1-margin
    && roomAt(point,home)?.id===room.id && canOccupy(point,home);
}
export function chooseRoomWalkTarget(room,home,reachablePoints,margin=.13) {
  const original={x:room.spawn[0],z:room.spawn[1]};
  if(validRoomTarget(original,room,home,margin))return {target:original,changed:false,margin};
  const candidates=reachablePoints.filter(p=>validRoomTarget(p,room,home,margin));
  candidates.sort((a,b)=>Math.hypot(a.x-original.x,a.z-original.z)-Math.hypot(b.x-original.x,b.z-original.z)||a.x-b.x||a.z-b.z);
  return candidates.length?{target:candidates[0],changed:true,original,margin}:null;
}
