#!/usr/bin/env node
/** WO-166: the room start the viewer will use once a window photo is adopted.

viewer/src/window-start.js aims an adopted photo room's start at its window with
automaticStart(home, rules.furniture.start_view, {roomId, window}). The window-view
adoption check measures the photo from that same pose, so it judges what people
will see. A room with no window-facing start keeps its stored start (status held).
Usage: window_start_pose.mjs HOME.json ROOM_ID WINDOW_ID [RULES.json]
*/
import {readFileSync} from 'node:fs';
import {automaticStart} from '../viewer/src/automatic-view.js';

export function windowStartPose(home,roomId,windowId,rules){
  const room=home.rooms.find(r=>r.id===roomId),window=(home.meshInterior?.fixtures??[]).find(f=>f.id===windowId);
  if(!room||!window)throw Error('Unknown room or window');
  try{
    const p=automaticStart(home,rules.furniture.start_view,{roomId,window}).selected;
    return {status:'window-facing',x:p.x,z:p.z,yaw:p.yaw,pitch:p.pitch};
  }catch(error){
    return {status:'held',reason:error.message,x:room.spawn[0],z:room.spawn[1],yaw:room.yaw??0,pitch:room.pitch??0};
  }
}

if(import.meta.url===`file://${process.argv[1]}`){
  const [homePath,roomId,windowId,rulesPath='configs/automation/default-rules.json']=process.argv.slice(2);
  if(!homePath||!roomId||!windowId)throw Error('Usage: HOME.json ROOM_ID WINDOW_ID [RULES.json]');
  console.log(JSON.stringify(windowStartPose(JSON.parse(readFileSync(homePath)),roomId,windowId,JSON.parse(readFileSync(rulesPath)))));
}
