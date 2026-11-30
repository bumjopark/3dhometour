/** Conservative fixtures inferred from the observed floor plan. */
import {canOccupy,moveWithCollisions,pointInFootprint} from './navigation.js';
import {validateHome} from './validate-home.js';
import {FURNISHING_CATALOG} from './furnishing-catalog.js';
import {applianceAnchors} from './wall-appliances.js';
import {applyAutomaticStart} from './automatic-view.js';
import {arrangeBathroom,trimBathroomCorridors,fitBathroomWallBounds} from './bathroom-layout.js';
import {applyBathroomViews} from './bathroom-view.js';
import {bathroomWallLedges} from './bathroom-wall-ledges.js';
import {bathroomCardMatched,applyBathroomCardNames,waterKind} from './bathroom-card.js';

const inside=(p,r)=>p.x>=r.bounds[0]&&p.x<=r.bounds[2]&&p.z>=r.bounds[1]&&p.z<=r.bounds[3];
const clear=(home,a,b,radius)=>{const p=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},home,radius);return Math.hypot(p.x-b.x,p.z-b.z)<1e-6;};
const distanceToRoom=(p,r)=>Math.hypot(Math.max(r.bounds[0]-p.x,0,p.x-r.bounds[2]),Math.max(r.bounds[1]-p.z,0,p.z-r.bounds[3]));

export function wallGaps(home,rules) {
  const groups=[];
  for(const wall of home.walls){
    const vertical=Math.abs(wall.from[0]-wall.to[0])<1e-8,axis=vertical?1:0,fixed=wall.from[1-axis];
    const lo=Math.min(wall.from[axis],wall.to[axis]),hi=Math.max(wall.from[axis],wall.to[axis]);
    if(hi-lo<rules.minimum_flank_length)continue;
    let group=groups.find(g=>g.axis===axis&&Math.abs(g.fixed-fixed)<=rules.collinear_tolerance);
    if(!group){group={axis,fixed,segments:[]};groups.push(group);}
    group.segments.push({lo,hi,wall});
  }
  const gaps=[];
  for(const g of groups){
    const merged=[];
    for(const s of g.segments.sort((a,b)=>a.lo-b.lo||a.hi-b.hi)){
      const last=merged.at(-1);
      if(last&&s.lo<=last.hi+1e-7){if(s.hi>last.hi){last.hi=s.hi;last.endWall=s.wall;}}
      else merged.push({...s,endWall:s.wall});
    }
    for(let i=1;i<merged.length;i++){
      const a=merged[i-1],b=merged[i],width=b.lo-a.hi;
      if(width<rules.minimum_width||width>rules.maximum_width)continue;
      const from=g.axis===0?[a.hi,g.fixed]:[g.fixed,a.hi],to=g.axis===0?[b.lo,g.fixed]:[g.fixed,b.lo];
      const p={x:(from[0]+to[0])/2,z:(from[1]+to[1])/2};
      gaps.push({from,to,width,axis:g.axis,position:p,thickness:Math.max(a.endWall.thickness,b.wall.thickness),walls:[a.endWall.id,b.wall.id]});
    }
  }
  // Common door jamb: a short partition terminates near a perpendicular wall.
  // Its intersection supplies the second flank without inventing a wall.
  for(const a of home.walls){
    const axis=Math.abs(a.from[0]-a.to[0])<1e-8?1:0;
    if(Math.hypot(a.to[0]-a.from[0],a.to[1]-a.from[1])<rules.minimum_flank_length)continue;
    for(const b of home.walls){
      const otherAxis=Math.abs(b.from[0]-b.to[0])<1e-8?1:0;if(otherAxis===axis)continue;
      const fixed=a.from[1-axis],cross=b.from[axis];
      if(fixed<Math.min(b.from[1-axis],b.to[1-axis])||fixed>Math.max(b.from[1-axis],b.to[1-axis]))continue;
      const lo=Math.min(a.from[axis],a.to[axis]),hi=Math.max(a.from[axis],a.to[axis]);
      const end=cross<lo?lo:cross>hi?hi:null;if(end===null)continue;
      const width=Math.abs(cross-end);if(width<rules.minimum_width||width>rules.maximum_width)continue;
      const from=axis===0?[Math.min(cross,end),fixed]:[fixed,Math.min(cross,end)],to=axis===0?[Math.max(cross,end),fixed]:[fixed,Math.max(cross,end)];
      const position={x:(from[0]+to[0])/2,z:(from[1]+to[1])/2};
      if(gaps.some(g=>Math.hypot(g.position.x-position.x,g.position.z-position.z)<.1))continue;
      gaps.push({from,to,width,axis,position,thickness:Math.max(a.thickness,b.thickness),walls:[a.id,b.id],jamb:'perpendicular-wall'});
    }
  }
  return gaps;
}

export function doorCandidates(home,rules){
  const accepted=[],rejected=[];
  for(const gap of wallGaps(home,rules)){
    const p=gap.position,normal=gap.axis===0?{x:0,z:1}:{x:1,z:0};
    const sides=[-1,1].map(sign=>({x:p.x+normal.x*.32*sign,z:p.z+normal.z*.32*sign}));
    if(!sides.every(s=>canOccupy(s,home,.22))||!clear(home,sides[0],sides[1],.22)){
      rejected.push({...gap,reason:'Gap crossing is blocked or exterior'});continue;
    }
    const rooms=[-1,1].map(sign=>{
      for(const d of rules.probe_distances){
        const q={x:p.x+normal.x*d*sign,z:p.z+normal.z*d*sign};
        if(!clear(home,p,q,.22))break;
        const found=home.rooms.filter(r=>inside(q,r)&&distanceToRoom(p,r)<=rules.maximum_room_edge_distance);
        if(found.length===1)return found[0];
      }
      // A plan may leave the hall unlabeled. Only use a nearby open room with
      // a straight, collision-free connection on this side of the gap.
      const nearest=home.rooms.filter(r=>['living','kitchen','entry'].includes(r.autoKind)).map(r=>{
        const q={x:Math.max(r.bounds[0]+.25,Math.min(r.bounds[2]-.25,p.x+normal.x*sign)),z:Math.max(r.bounds[1]+.25,Math.min(r.bounds[3]-.25,p.z+normal.z*sign))};
        return {r,q,d:Math.hypot(q.x-p.x,q.z-p.z)};
      }).filter(a=>a.d<=rules.neighbor_search_distance&&(a.q.x-p.x)*normal.x*sign+(a.q.z-p.z)*normal.z*sign>0&&clear(home,p,a.q,.22)).sort((a,b)=>a.d-b.d);
      return nearest[0]?.r;
    });
    if(rooms.some(r=>!r)||rooms[0].id===rooms[1].id||!rooms.some(r=>rules.closed_kinds.includes(r.autoKind))){
      rejected.push({...gap,reason:'Two distinct adjoining rooms, including a closed room, were not established'});continue;
    }
    if(accepted.some(a=>Math.hypot(a.position.x-p.x,a.position.z-p.z)<.2))continue;
    accepted.push({...gap,connects:rooms.map(r=>r.id)});
  }
  return {accepted,rejected};
}

export function reachableRooms(home,radius,step=.15){
  const w=Math.floor((home.floor.maxX-home.floor.minX)/step)+1,h=Math.floor((home.floor.maxZ-home.floor.minZ)/step)+1;
  const points=Array.from({length:w*h},(_,i)=>({x:home.floor.minX+i%w*step,z:home.floor.minZ+Math.floor(i/w)*step}));
  const valid=points.map(p=>canOccupy(p,home,radius)),seen=new Uint8Array(points.length),q=[];
  for(let i=0;i<points.length;i++)if(valid[i]&&Math.hypot(points[i].x-home.start.x,points[i].z-home.start.z)<=step*2&&clear(home,home.start,points[i],radius)){q.push(i);seen[i]=1;}
  for(let k=0;k<q.length;k++)for(const [dx,dz] of [[1,0],[-1,0],[0,1],[0,-1]]){
    const i=q[k],x=i%w+dx,z=Math.floor(i/w)+dz,j=z*w+x;
    if(x<0||x>=w||z<0||z>=h||!valid[j]||seen[j]||!clear(home,points[i],points[j],radius))continue;
    seen[j]=1;q.push(j);
  }
  return home.rooms.filter(r=>points.some((p,i)=>seen[i]&&Math.hypot(p.x-r.spawn[0],p.z-r.spawn[1])<=step*2&&clear(home,p,{x:r.spawn[0],z:r.spawn[1]},radius))).map(r=>r.id);
}

export function bathPreference(room,rules){
  const sides=[room.bounds[2]-room.bounds[0],room.bounds[3]-room.bounds[1]].sort((a,b)=>a-b);
  return sides[0]>=rules.bathtub_minimum_short_side&&sides[1]>=rules.bathtub_minimum_long_side?'bathtub':'shower';
}

export function bathAnchors(home,room,size,rules,step){
  const base=applianceAnchors(home,room,size,{gap:rules.wall_gap,endMargin:rules.wall_end_margin}),out=[...base],seen=new Set(base.map(a=>`${a.wall}:${a.x.toFixed(5)}:${a.z.toFixed(5)}`));
  // Inferred room rectangles can cut across a longer wall. Sample along the
  // same supported wall rather than moving existing fixtures or room spawns.
  for(const a of base){
    const w=home.walls.find(w=>w.id===a.wall),length=Math.hypot(w.to[0]-w.from[0],w.to[1]-w.from[1]),tx=(w.to[0]-w.from[0])/length,tz=(w.to[1]-w.from[1])/length;
    for(let d=step;d<length;d+=step)for(const sign of [-1,1]){
      const x=a.x+tx*d*sign,z=a.z+tz*d*sign,along=(x-w.from[0])*tx+(z-w.from[1])*tz;
      if(along<size[0]/2+rules.wall_end_margin||along>length-size[0]/2-rules.wall_end_margin||!inside({x,z},room))continue;
      const key=`${a.wall}:${x.toFixed(5)}:${z.toFixed(5)}`;if(seen.has(key))continue;seen.add(key);out.push({...a,x,z});
    }
  }
  return out;
}

/** A card kind first; kinds from printed names (WO-162) fall back to the size rule when no layout fits. */
export function arrangeCardBathroom(home,room,gaps,bathSettings,preserve,cardEntry=null,fallbackToSizeRule=false){
  const result=arrangeBathroom(home,room,gaps,cardEntry?{...bathSettings,requested_water_kind:cardEntry.water_kind}:bathSettings,preserve);
  if(result.status!=='held-card-layout'||!fallbackToSizeRule)return result;
  const held={requestedWaterKind:result.requestedWaterKind,reason:result.reason};
  if(result.navigationRejected>=bathSettings.maximum_navigation_attempts && !(room.polygon??room.footprint))held.searchLimitReached=true;
  return {...arrangeBathroom(home,room,gaps,bathSettings,preserve),nameRuleHeld:held};
}

function placeRequiredFixtures(home,settings,startParameters,bathroomCard){
  if(!home.automation||!home.rooms.every(r=>r.autoKind))throw Error('Required fixtures only support automatic homes');
  const report={status:'needs-review',manualCoordinates:0,openings:[],placements:[],omitted:[],rules:settings};
  if(bathroomCard)report.bathroomNames=applyBathroomCardNames(home,bathroomCard);
  const original=structuredClone(home),nav=settings.navigation;
  if(settings.bath.joint_layout){
    home.openings=(home.openings??[]).filter(o=>!o.id.startsWith('auto-door-'));
    if(home.meshInterior)home.meshInterior.fixtures=home.meshInterior.fixtures.filter(f=>!f.id.startsWith('auto-door-'));
    report.bathroomBoundaries=trimBathroomCorridors(home,wallGaps(home,settings.door),settings.bath.boundary);
    report.bathroomWallBounds=fitBathroomWallBounds(home,settings.bath);
    validateHome(home);
  }
  const radii=[nav.actual_radius,nav.preferred_radius];
  const before=radii.map(radius=>({radius,rooms:reachableRooms(home,radius,nav.grid_step)}));report.beforeNavigation=before;
  const spawns=radii.map(radius=>home.rooms.filter(r=>canOccupy({x:r.spawn[0],z:r.spawn[1]},home,radius)).map(r=>r.id));
  const preserve=()=>radii.every((radius,i)=>{
    if(settings.bath.joint_layout&&radius>nav.actual_radius)return true; // Preferred 34cm clearance remains a reported comfort measure, not the real 22cm collider.
    if(home.rooms.some(r=>spawns[i].includes(r.id)&&!canOccupy({x:r.spawn[0],z:r.spawn[1]},home,radius)))return false;
    const after=reachableRooms(home,radius,nav.grid_step);return before[i].rooms.every(id=>after.includes(id));
  });
  const doors=doorCandidates(home,settings.door);report.rejectedGaps=doors.rejected;
  for(const d of doors.accepted){
    const id=`auto-door-${report.openings.length}`,height=settings.door.frame_height;
    const opening={id,kind:'doorway',from:d.from,to:d.to,connects:d.connects,evidence:'자동 벽 틈과 인접 공간에서 추정한 방문. 실제 문짝 방향 미확인.'};
    // Posts sit inside existing flanks; the observed clear gap is unchanged.
    const frame={id:id+'-frame',type:'door-frame',position:[d.position.x,height/2,d.position.z],size:[d.width+2*settings.door.frame_post_width,height,d.thickness],rotationY:d.axis===0?0:Math.PI/2,collision:false,confidence:'low',evidence:opening.evidence,material:{color:'#ddd9d0',roughness:.7,metalness:0}};
    if(!home.meshInterior){report.omitted.push({kind:'door-frame',reason:'No mesh interior specification'});continue;}
    home.openings??=[];home.openings.push(opening);home.meshInterior.fixtures.push(frame);
    try{validateHome(home);report.openings.push({...d,id});}catch(e){home.openings.pop();home.meshInterior.fixtures.pop();report.omitted.push({kind:'door-frame',...d,reason:e.message});}
  }
  const attempt=(room,kind,anchors)=>{
    for(const a of anchors){
      const f={id:`auto-required-${home.furnishings.length}`,kind,room:room.id,x:a.x,z:a.z,rotation:a.rotation,source:'typical',evidence:{note:`공통 필수 설비 예시. 기존 벽 ${a.wall}에 배치; 실제 설비 위치는 미확인.`}};
      home.furnishings.push(f);
      try{validateHome(home);if(!preserve())throw Error('Existing walking route or spawn clearance lost');}
      catch{home.furnishings.pop();continue;}
      report.placements.push(f);return true;
    }
    return false;
  };
  for(const r of home.rooms.filter(r=>r.autoKind==='entry')){
    if(home.furnishings.some(f=>f.kind==='entry-door'&&f.room===r.id)){report.placements.push({room:r.id,kind:'entry-door',status:'existing-preserved'});continue;}
    const anchors=applianceAnchors(home,r,FURNISHING_CATALOG['entry-door'].size,{gap:settings.entry.wall_gap});
    const observed=anchors.filter(a=>{
      const w=home.walls.find(w=>w.id===a.wall),length=Math.hypot(w.to[0]-w.from[0],w.to[1]-w.from[1]);
      if(!settings.entry.allow_observed_gap_closure||!w.id.startsWith('opaque-auto-window-')||length<settings.entry.minimum_width||length>settings.entry.maximum_width)return false;
      const outside={x:a.x-Math.sin(a.rotation)*.6,z:a.z-Math.cos(a.rotation)*.6};
      return home.floor.footprint?!pointInFootprint(outside,home.floor.footprint):outside.x<home.floor.minX||outside.x>home.floor.maxX||outside.z<home.floor.minZ||outside.z>home.floor.maxZ;
    });
    report.entryDiagnostics??=[];report.entryDiagnostics.push({room:r.id,wallAnchors:anchors.length,observedExteriorGapAnchors:observed.length,
      reason:!anchors.length?'No solid wall anchor inside the inferred entry room':!observed.length?'No recorded exterior gap closure of the configured door width':'Observed exterior closure tested for collisions and routes'});
    if(!attempt(r,'entry-door',observed))report.omitted.push({room:r.id,kind:'entry-door',reason:'No confidently observed exterior entry gap with a fitting door preserving existing routes'});
  }
  if(!home.rooms.some(r=>r.autoKind==='entry'))report.entryDiagnostics=[{room:null,reason:'Original plan OCR did not recognize an entry room; exterior door cannot be assigned confidently'}];
  for(const r of home.rooms.filter(r=>r.autoKind==='bath')){
    if(settings.bath.joint_layout){
      const cardEntry=bathroomCard?.rows.find(x=>bathroomCardMatched(x)&&x.room===r.id);
      const result=arrangeCardBathroom(home,r,wallGaps(home,settings.door),settings.bath,preserve,cardEntry,!!bathroomCard?.fallbackToSizeRule);
      if(bathroomCard?.source==='vlm-card')result.kindRule=result.nameRuleHeld?'size-rule':cardEntry?.kindRule??'size-rule';
      report.bathrooms??=[];report.bathrooms.push(result);
      if(['placed','best-effort'].includes(result.status)){
        report.placements.push(...result.placements);
        if(result.status==='best-effort'){report.clearanceHolds??=[];report.clearanceHolds.push({room:r.id,button:r.name,reason:result.reason,front:result.after});}
      }
      else report.omitted.push({room:r.id,kind:'bathroom-layout',reason:result.reason});
      continue;
    }
    const preferred=bathPreference(r,settings.bath),kinds=preferred==='bathtub'&&settings.bath.allow_shower_fallback?['bathtub','shower']:[preferred];
    let placed=false;
    for(const kind of kinds){
      if(attempt(r,kind,bathAnchors(home,r,FURNISHING_CATALOG[kind].size,settings.bath,nav.grid_step))){placed=true;break;}
    }
    if(!placed)report.omitted.push({room:r.id,kind:preferred,reason:'No fitting wall anchor preserving existing furnishings, room spawns and walking routes'});
  }
  report.startView=applyAutomaticStart(home,startParameters);
  report.bathroomViews=applyBathroomViews(home,wallGaps(home,settings.door),settings.bath.view,preserve);
  validateHome(home);
  report.afterNavigation=radii.map(radius=>({radius,rooms:reachableRooms(home,radius,nav.grid_step)}));
  if(!before.every((b,i)=>(settings.bath.joint_layout&&b.radius>nav.actual_radius)||b.rooms.every(id=>report.afterNavigation[i].rooms.includes(id))))throw Error('Required fixtures lost a previously reachable room');
  const protectedFields=['floor','walls','scaleEstimation','alignment','videos','roomVideo','obstacles','exclusions'];
  report.parity=Object.fromEntries(protectedFields.map(k=>[k,JSON.stringify(home[k])===JSON.stringify(original[k])]));
  const isBath=f=>original.rooms.some(r=>r.id===f.room&&r.autoKind==='bath');
  report.parity.existingFurnishings=settings.bath.joint_layout?
    original.furnishings.filter(f=>!isBath(f)).every(f=>home.furnishings.some(g=>JSON.stringify(f)===JSON.stringify(g))):
    JSON.stringify(home.furnishings.slice(0,original.furnishings.length))===JSON.stringify(original.furnishings);
  const geometry=rooms=>rooms.map(({spawn,yaw,pitch,...r})=>r);
  const unaffected=rooms=>settings.bath.joint_layout?rooms.filter(r=>r.autoKind!=='bath'):rooms;
  report.parity.roomGeometry=JSON.stringify(geometry(unaffected(home.rooms)))===JSON.stringify(geometry(unaffected(original.rooms)));
  const spawnState=rooms=>rooms.filter(r=>r.autoKind!=='living'&&!(settings.bath.view?.enabled&&r.autoKind==='bath')).map(({id,spawn,yaw,pitch})=>({id,spawn,yaw,pitch}));
  report.parity.nonLivingSpawns=JSON.stringify(spawnState(home.rooms))===JSON.stringify(spawnState(original.rooms));
  if(!Object.values(report.parity).every(Boolean))throw Error('Required-fixtures scope parity failed');
  report.status='completed-needs-review';return report;
}

// A retry may change only the selected bathroom's fixtures, bounds and camera,
// plus the one backed strip. Compare the whole remaining home, including doors.
function outsideBathroomLayout(home,id,strip) {
  const sanitary=['bathtub','shower','shower-compact','toilet','basin'];
  return {...home, walls:home.walls.filter(w=>w.id!==strip),
    rooms:home.rooms.map(room=>{
      if(room.id!==id)return room;
      const {bounds,spawn,yaw,pitch,...identity}=room;
      return identity;
    }),
    furnishings:home.furnishings.filter(f=>f.room!==id||!sanitary.includes(f.kind))};
}

export function addRequiredFixtures(home,settings,startParameters,bathroomCard=null) {
  const rule=settings.bath.wall_ledge;
  const explicit=bathroomCard?.rows.filter(row=>bathroomCardMatched(row)&&row.kindRule!=='other-of-two');
  if(!rule||!explicit?.length)return placeRequiredFixtures(home,settings,startParameters,bathroomCard);
  const source=structuredClone(home),sourceCard=structuredClone(bathroomCard);
  let report=placeRequiredFixtures(home,settings,startParameters,bathroomCard);
  const removed=[];
  for(const entry of explicit) {
    const layout=report.bathrooms?.find(b=>b.room===entry.room);
    if(!layout?.nameRuleHeld && layout?.status!=='held-card-layout')continue;
    if(layout.nameRuleHeld?.searchLimitReached || layout.status==='held-card-layout' &&
       layout.navigationRejected>=settings.bath.maximum_navigation_attempts)continue;
    if(layout.placements?.some(f=>waterKind(f.kind)===entry.water_kind))continue;
    const room=home.rooms.find(r=>r.id===entry.room);
    const candidates=bathroomWallLedges(home,room,rule);
    for(const line of candidates) {
      const trial=structuredClone(source);
      const omit=new Set([...removed.map(r=>r.wall),line.wall]);
      trial.walls=trial.walls.filter(w=>!omit.has(w.id));
      let next;
      try {
        next=placeRequiredFixtures(trial,settings,startParameters,structuredClone(sourceCard));
      } catch(error) {
        if(error.message.startsWith('Invalid home data:')||error.message==='Required fixtures lost a previously reachable room')continue;
        throw error;
      }
      const placed=next.bathrooms.find(b=>b.room===room.id);
      if(placed.status!=='placed'||placed.nameRuleHeld||
         ![entry.water_kind,'toilet','basin'].every(kind=>placed.placements.some(f=>waterKind(f.kind)===kind)))continue;
      const actual=settings.navigation.actual_radius;
      const reachable=next.afterNavigation.find(n=>n.radius===actual).rooms;
      if(!reachable.includes(room.id)||!report.afterNavigation.find(n=>n.radius===actual).rooms.every(id=>reachable.includes(id)))continue;
      if(JSON.stringify(outsideBathroomLayout(home,room.id,line.wall))!==JSON.stringify(outsideBathroomLayout(trial,room.id,line.wall)))continue;
      Object.assign(home,trial);
      removed.push({...line,requestedWaterKind:entry.water_kind,
        reason:'No feasible requested layout with the strip. A complete layout fits on retry against its solid backing.'});
      report=next;
      break;
    }
  }
  if(removed.length) {
    // The underlying placement verified exact wall parity on each trial input.
    report.parity.walls=false;
    report.parity.wallsExceptRecoveredLedges=true;
    report.bathroomWallLedges=removed;
  }
  return report;
}
