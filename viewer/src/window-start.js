import {canOccupy} from './navigation.js';
import {automaticStart,photoWindowStart} from './automatic-view.js';
import photoStart from '../../configs/visual/photo-room-start.json' with {type:'json'};
import published from '../../configs/visual/exterior-published.json' with {type:'json'};
import rules from '../../configs/automation/default-rules.json' with {type:'json'};

export function largestRoomWindow(home,room) {
  const b=room.bounds;
  return (home.meshInterior?.fixtures??[]).filter(f=>['window','living-window'].includes(f.type)&&f.position[0]>=b[0]-.2&&f.position[0]<=b[2]+.2&&f.position[2]>=b[1]-.2&&f.position[2]<=b[3]+.2)
    .sort((a,b)=>b.size[0]*b.size[1]-a.size[0]*a.size[1]||a.id.localeCompare(b.id))[0];
}

// Automatic houses only. A rejected search leaves the original room and home
// start byte-for-byte intact. Only the explicit photo-room study uses the
// approved room-sized clearance rule; other defaults retain the 3m gate.
export function applyWindowStarts(home,{viewpoint='approved',photos=published}={}) {
  const reports=[];
  if(!home.automation || viewpoint==='original')return reports;
  const spec=photos.homes[home.id],approved=spec?.automaticPhotoApproved?spec:null;
  for(const room of home.rooms) {
    const ids=Object.entries(approved?.windowRooms??{}).filter(([id,r])=>r===room.id&&approved.photos[id]&&!approved.photos[id].comparisonOnly).map(([id])=>id);
    const window=ids.length?(home.meshInterior?.fixtures??[]).filter(f=>ids.includes(f.id)).sort((a,b)=>b.size[0]*b.size[1]-a.size[0]*a.size[1])[0]
      :viewpoint==='window'&&room.autoKind==='living'?largestRoomWindow(home,room):null;
    if(!window)continue;
    try {
      const promoted=viewpoint==='approved'&&(photoStart.approved_rooms?.[home.id]??[]).includes(room.id);
      const study=(viewpoint===photoStart.viewpoint||promoted)&&ids.length&&photoStart.room_kinds.includes(room.autoKind);
      const report=study?photoWindowStart(home,rules.furniture.start_view,{roomId:room.id,window,clearance_slack:photoStart.clearance_slack}):automaticStart(home,rules.furniture.start_view,{roomId:room.id,window});
      const p=report.selected;room.spawn=[p.x,p.z];room.yaw=p.yaw;room.pitch=p.pitch;
      if(room.autoKind==='living')home.start={x:p.x,z:p.z,yaw:p.yaw,pitch:p.pitch};
      reports.push({...report,window:window.id,status:'applied',scope:promoted?'approved-photo-room':ids.length?'approved-photo':'comparison'});
    }catch(error){reports.push({room:room.id,window:window.id,status:'held',reason:error.message});}
  }
  return reports;
}

// Explicit comparison pose only; never used as a default room start. The normal
// WO-56 3m start rule remains unchanged. A one-metre viewing position may not
// satisfy that rule by design, but must lie inside the room and be collision free.
export function applyNearWindowPose(home,{roomId,windowId=null}={}) {
  if(!home.automation||!roomId)return null;
  const room=home.rooms.find(r=>r.id===roomId);if(!room)return null;
  const win=windowId?(home.meshInterior?.fixtures??[]).find(f=>f.id===windowId&&['window','living-window'].includes(f.type)):largestRoomWindow(home,room);
  if(!win)return {room:roomId,status:'held',reason:'No room window'};
  const [x0,z0,x1,z1]=room.bounds,a=win.rotationY??0,normal=[Math.sin(a),Math.cos(a)];
  const tangent=[Math.cos(a),-Math.sin(a)],offsets=[0];
  for(let step=.25;step<=Math.hypot(x1-x0,z1-z0);step+=.25)offsets.push(-step,step);
  const choices=offsets.flatMap(offset=>[-1,1].map(sign=>({x:win.position[0]+sign*normal[0]+offset*tangent[0],z:win.position[2]+sign*normal[1]+offset*tangent[1],sign,offset})))
    .filter(p=>p.x>x0&&p.x<x1&&p.z>z0&&p.z<z1&&canOccupy(p,home));
  if(!choices.length)return {room:roomId,window:win.id,status:'held',reason:'No safe interior position at one metre'};
  const p=choices[0],yaw=Math.atan2(p.x-win.position[0],p.z-win.position[2]);
  room.spawn=[p.x,p.z];room.yaw=yaw;room.pitch=0;
  return {room:roomId,window:win.id,status:'applied',pose:'window-near-1m',position:p,yaw,pitch:0,distance:1,distanceDefinition:'perpendicular to glazing plane',centreDistance:Math.hypot(p.x-win.position[0],p.z-win.position[2]),tangentOffset:p.offset};
}
