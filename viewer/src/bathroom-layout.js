/** Joint bathroom examples from real wall anchors; no house-specific geometry. */
import {furnishingBounds, rectanglesOverlap, FURNISHING_CATALOG} from './furnishing-catalog.js';
import {applianceAnchors} from './wall-appliances.js';
import {canOccupy} from './navigation.js';
import {validateHome} from './validate-home.js';
import {noteRejection} from './rejections.js';
import {fixtureInsideRoomFloor} from './room-footprint.js';
import {nudgeBathroom,toiletFrontSpace} from './bathroom-recovery.js';

const BATH_KINDS=new Set(['toilet','basin','bathtub','shower','shower-compact']);
const point=f=>[f.x,f.z];
// A wall-aligned bound can differ by 5e-17 after subtracting a half-width.
// Absorb arithmetic roundoff only; retain physical clearance thresholds.
const contains=(b,p)=>p[0]>=b[0]-1e-9&&p[0]<=b[2]+1e-9&&p[1]>=b[1]-1e-9&&p[1]<=b[3]+1e-9;
const padded=(b,d)=>[b[0]-d,b[1]-d,b[2]+d,b[3]+d];

export function doorClearance(gap,depth) {
  const a=gap.axis,n=1-a,b=[0,0,0,0];
  b[a]=Math.min(gap.from[a],gap.to[a]);b[a+2]=Math.max(gap.from[a],gap.to[a]);
  b[n]=gap.from[n]-depth;b[n+2]=gap.from[n]+depth;
  return b;
}

// Perpendicular jamb pairs can overlap another complete wall segment.
// Such a candidate is a solid wall, so it has no door-opening floor reserve.
export function unblockedDoorGaps(home,gaps) {
 return gaps.filter(g=>!home.walls.some(w=>{
  const [x,z]=w.from,[xx,zz]=w.to,t=w.thickness/2,p=g.position;
  const b=Math.abs(x-xx)<1e-8?[x-t,Math.min(z,zz),x+t,Math.max(z,zz)]:[Math.min(x,xx),z-t,Math.max(x,xx),z+t];
  return p.x>b[0]+1e-7&&p.x<b[2]-1e-7&&p.z>b[1]+1e-7&&p.z<b[3]-1e-7;
 }));
}

export function fitBathroomWallBounds(home,settings) {
  const changes=[];
  if(!settings.wall_boundary_snap)return changes;
  for(const room of home.rooms.filter(r=>r.autoKind==='bath')) {
    const before=[...room.bounds];
    for(const axis of [0,1])for(const end of [0,2]) {
      const other=1-axis,edge=room.bounds[axis+end],sign=end===0?1:-1,options=[];
      for(const wall of home.walls) {
        if(Math.abs(wall.from[axis]-wall.to[axis])>1e-8)continue;
        const face=wall.from[axis]+sign*wall.thickness/2,expansion=(edge-face)*sign;
        if(expansion<0||expansion>settings.wall_boundary_snap)continue;
        const lo=Math.max(room.bounds[other],Math.min(wall.from[other],wall.to[other])),hi=Math.min(room.bounds[other+2],Math.max(wall.from[other],wall.to[other]));
        if((hi-lo)/(room.bounds[other+2]-room.bounds[other])<.7)continue;
        options.push({face,expansion,wall:wall.id});
      }
      options.sort((a,b)=>a.expansion-b.expansion);
      if(options.length)room.bounds[axis+end]=options[0].face;
    }
    if(JSON.stringify(before)!==JSON.stringify(room.bounds))changes.push({room:room.id,before,after:[...room.bounds],basis:'Extend only an inset semantic edge to the nearby inner face of a wall covering at least70% of that edge'});
  }
  return changes;
}

function relocateBathSpawn(home,room,settings) {
  if(contains(room.bounds,room.spawn)&&canOccupy({x:room.spawn[0],z:room.spawn[1]},home,settings.spawn_radius))return true;
  if(!settings.allow_view_relocation)return false;
  const b=room.bounds,options=[];
  for(let x=b[0]+settings.spawn_radius;x<b[2]-settings.spawn_radius;x+=settings.sample_step)
    for(let z=b[1]+settings.spawn_radius;z<b[3]-settings.spawn_radius;z+=settings.sample_step)
      options.push({x,z,d:Math.hypot(x-room.spawn[0],z-room.spawn[1])});
  options.sort((a,b)=>a.d-b.d);
  const p=options.find(p=>canOccupy(p,home,settings.spawn_radius));
  if(!p)return false;
  room.spawn=[p.x,p.z];return true;
}

function bathroomPartitions(home,room,gaps,settings) {
  const out=[],b=room.bounds;
  for(const gap of gaps) {
    const a=gap.axis,n=1-a,cut=gap.from[n];
    if(cut<=b[n]+settings.minimum_trim||cut>=b[n+2]-settings.minimum_trim)continue;
    if(Math.max(gap.from[a],b[a])>=Math.min(gap.to[a],b[a+2]))continue;
    const spans=[gap,...home.walls.filter(w=>Math.abs(w.from[n]-cut)<settings.plane_tolerance&&Math.abs(w.to[n]-cut)<settings.plane_tolerance)]
      .map(w=>[Math.max(b[a],Math.min(w.from[a],w.to[a])),Math.min(b[a+2],Math.max(w.from[a],w.to[a]))]).filter(s=>s[1]>s[0]).sort((x,y)=>x[0]-y[0]);
    let covered=0,end=-Infinity;for(const [lo,hi] of spans){covered+=Math.max(0,hi-Math.max(lo,end));end=Math.max(end,hi);}
    const coverage=covered/(b[a+2]-b[a]);
    if(coverage>=settings.minimum_cross_section_coverage&&!out.some(p=>p.axis===n&&Math.abs(p.cut-cut)<.01))out.push({axis:n,cut,coverage,gap});
  }
  return out;
}

export function fixtureCompartment(bounds,items,partitions,minimumSide) {
  const next=[...bounds],changes=[];
  for(const p of partitions) {
    const sides=items.map(f=>{const b=furnishingBounds(f);return b[p.axis+2]<=p.cut+1e-7?-1:b[p.axis]>=p.cut-1e-7?1:0;});
    if(!sides[0]||sides.some(side=>side!==sides[0]))return null;
    next[p.axis+(sides[0]<0?2:0)]=p.cut;
    if(next[p.axis+2]-next[p.axis]<minimumSide)return null;
    changes.push({...p,side:sides[0]});
  }
  return {bounds:next,changes};
}

export function trimBathroomCorridors(home,gaps,settings) {
  const changes=[],rejected=[];
  for(const room of home.rooms.filter(r=>r.autoKind==='bath')) {
    for(const gap of gaps) {
      const a=gap.axis,n=1-a,cut=gap.from[n],b=room.bounds;
      if(cut<=b[n]+settings.minimum_trim||cut>=b[n+2]-settings.minimum_trim)continue;
      if(Math.max(gap.from[a],b[a])>=Math.min(gap.to[a],b[a+2]))continue;
      const spans=[gap,...home.walls.filter(w=>Math.abs(w.from[n]-cut)<settings.plane_tolerance&&Math.abs(w.to[n]-cut)<settings.plane_tolerance)]
        .map(w=>[Math.max(b[a],Math.min(w.from[a],w.to[a])),Math.min(b[a+2],Math.max(w.from[a],w.to[a]))]).filter(s=>s[1]>s[0]).sort((x,y)=>x[0]-y[0]);
      let covered=0,end=-Infinity;for(const [lo,hi] of spans){covered+=Math.max(0,hi-Math.max(lo,end));end=Math.max(end,hi);}
      const coverage=covered/(b[a+2]-b[a]);if(coverage<settings.minimum_cross_section_coverage)continue;
      const side=Math.sign(room.spawn[n]-cut),items=home.furnishings.filter(f=>f.room===room.id&&BATH_KINDS.has(f.kind));
      if(!items.length||!items.every(f=>(point(f)[n]-cut)*side>0)) {
        rejected.push({room:room.id,plane:cut,axis:n,coverage,reason:'Spawn and existing bathroom fixtures disagree about the enclosed side'});continue;
      }
      const next=[...b];next[n+(side<0?2:0)]=cut;
      if(next[n+2]-next[n]<settings.minimum_remaining_side||!contains(next,room.spawn))continue;
      if(!items.every(f=>{const fb=furnishingBounds(f);return contains(next,fb.slice(0,2))&&contains(next,fb.slice(2));}))continue;
      changes.push({room:room.id,before:[...b],after:next,gap,coverage,basis:'Observed gap plus solid wall cover the room cross-section; spawn and all current fixtures remain on the same side'});
      room.bounds=next;
    }
  }
  return {changes,rejected};
}

function anchors(home,room,kind,settings,clearances,protectedSpawns) {
  const size=FURNISHING_CATALOG[kind].size,base=applianceAnchors(home,room,size,{gap:settings.wall_gap,endMargin:settings.wall_end_margin}),raw=[];
  const polygon=room.polygon??room.footprint;
  const placementBounds=polygon?[Math.max(room.bounds[0],Math.min(...polygon.map(p=>p[0]))),Math.max(room.bounds[1],Math.min(...polygon.map(p=>p[1]))),Math.min(room.bounds[2],Math.max(...polygon.map(p=>p[0]))),Math.min(room.bounds[3],Math.max(...polygon.map(p=>p[1])))]:room.bounds;
  for(const anchor of base) {
    const wall=home.walls.find(w=>w.id===anchor.wall),length=Math.hypot(wall.to[0]-wall.from[0],wall.to[1]-wall.from[1]);
    const tx=(wall.to[0]-wall.from[0])/length,tz=(wall.to[1]-wall.from[1])/length;
    raw.push(anchor);
    // Also test the tangential slots occupied by existing sanitary fixtures.
    // Different fixture depths still use their own physical-wall back offset.
    for(const hint of settings.anchor_hints??[]){
      const along=(hint.x-anchor.x)*tx+(hint.z-anchor.z)*tz;
      raw.push({...anchor,x:anchor.x+along*tx,z:anchor.z+along*tz});
    }
    for(let d=settings.sample_step;d<length;d+=settings.sample_step)for(const sign of [-1,1]) {
      const x=anchor.x+tx*d*sign,z=anchor.z+tz*d*sign,along=(x-wall.from[0])*tx+(z-wall.from[1])*tz;
      if(along<size[0]/2+settings.wall_end_margin||along>length-size[0]/2-settings.wall_end_margin)continue;
      raw.push({...anchor,x,z});
    }
  }
  const seen=new Set(),valid=[];
  for(const source of raw) {
    const a={...source},nx=Math.sin(a.rotation),nz=Math.cos(a.rotation);
    // The inferred room rectangle can be slightly inset from a real wall.
    // Keep the same wall and quarter-turn; move only along its inward normal.
    const provisional=furnishingBounds({kind,x:a.x,z:a.z,rotation:a.rotation});
    const shift=Math.max(0,nx>.5?placementBounds[0]-provisional[0]:nx<-.5?provisional[2]-placementBounds[2]:
      nz>.5?placementBounds[1]-provisional[1]:provisional[3]-placementBounds[3]);
    if(shift+settings.wall_gap>settings.maximum_back_gap)continue;
    a.x+=nx*shift;a.z+=nz*shift;a.backGap=settings.wall_gap+shift;
    // Project a nearly fitting sample onto the room's feasible wall interval.
    // Rejecting a sample 0.7mm outside while accepting it after a scale change
    // makes an otherwise identical wall suddenly acquire a better candidate.
    const tangent=Math.abs(nx)>.5?1:0,keyAxis=tangent?'z':'x';
    const afterNormal=furnishingBounds({kind,x:a.x,z:a.z,rotation:a.rotation});
    const edgeShift=Math.max(0,placementBounds[tangent]-afterNormal[tangent])-Math.max(0,afterNormal[tangent+2]-placementBounds[tangent+2]);
    if(Math.abs(edgeShift)>(settings.anchor_edge_snap??0)+1e-9)continue;
    a[keyAxis]+=edgeShift;
    const wall=home.walls.find(w=>w.id===a.wall),length=Math.hypot(wall.to[0]-wall.from[0],wall.to[1]-wall.from[1]);
    const along=((a.x-wall.from[0])*(wall.to[0]-wall.from[0])+(a.z-wall.from[1])*(wall.to[1]-wall.from[1]))/length;
    if(along<size[0]/2+settings.wall_end_margin-1e-9||along>length-size[0]/2-settings.wall_end_margin+1e-9)continue;
    const key=[a.x.toFixed(4),a.z.toFixed(4),a.rotation.toFixed(4)].join(':');if(seen.has(key))continue;seen.add(key);
    const f={id:`auto-bath-${room.id}-${kind}`,kind,room:room.id,x:a.x,z:a.z,rotation:a.rotation,source:'typical',evidence:{note:'욕실 크기와 문 앞 여유를 고려해 함께 배치한 예시입니다. 실제 설비 위치는 확인하지 않았습니다.'}};
    const bounds=furnishingBounds(f);
    if(!fixtureInsideRoomFloor(home,room,f)||clearances.some(b=>rectanglesOverlap(bounds,b)))continue;
    home.furnishings.push(f);const previousSpawn=room.spawn;
    try {if(!relocateBathSpawn(home,room,settings))continue;validateHome(home);if(protectedSpawns.some(p=>!canOccupy(p,home,p.radius)))continue;}
    catch {continue;}
    finally {home.furnishings.pop();room.spawn=previousSpawn;}
    const doorDistance=clearances.length?Math.min(...clearances.map(b=>Math.hypot(a.x-(b[0]+b[2])/2,a.z-(b[1]+b[3])/2))):Math.hypot(a.x-room.spawn[0],a.z-room.spawn[1]);
    const edgeDistance=Math.min(bounds[0]-room.bounds[0],bounds[1]-room.bounds[1],room.bounds[2]-bounds[2],room.bounds[3]-bounds[3]);
    valid.push({f,bounds,wall:a.wall,backGap:a.backGap,score:doorDistance-edgeDistance*.3});
  }
  // Near-equal distances are not evidence for swapping sides of the bathroom.
  // Group relative to the best score, then use stable wall/orientation order.
  const best=Math.max(...valid.map(a=>a.score)),band=settings.score_tie_band??0;
  return valid.sort((a,b)=>{
    const score=band?Math.floor((best-a.score)/band+1e-7)-Math.floor((best-b.score)/band+1e-7):b.score-a.score;
    return score||a.wall.localeCompare(b.wall,undefined,{numeric:true})||a.f.rotation-b.f.rotation||a.f.x-b.f.x||a.f.z-b.f.z;
  }).slice(0,(room.polygon??room.footprint)||settings.exhaustive_anchors?Infinity:settings.maximum_anchors_per_kind);
}

// A shower enclosure is floor mounted. On an explicit polygon, exhaust the
// remaining floor positions after wall-backed layouts fail; toilet/basin keep
// their existing physical-wall anchors and back-gap limits.
function floorWaterAnchors(home,room,kind,settings,clearances){
 const out=[],seen=new Set(),poly=room.polygon??room.footprint;
 if(!poly||!['shower','shower-compact'].includes(kind))return out;
 for(const rotation of [0,Math.PI/2,Math.PI,3*Math.PI/2]){
  const b=furnishingBounds({kind,x:0,z:0,rotation}),axes=[];
  for(let axis=0;axis<2;axis++){
   const half=b[axis+2],low=Math.max(room.bounds[axis],Math.min(...poly.map(p=>p[axis])))+half,high=Math.min(room.bounds[axis+2],Math.max(...poly.map(p=>p[axis])))-half;
   const values=new Set([low,high]);for(let v=low;v<=high;v+=settings.sample_step)values.add(v);
   for(const vertex of poly)for(const sign of [-1,1]){const v=vertex[axis]+sign*half;if(v>=low&&v<=high)values.add(v);}
   axes.push([...values]);
  }
  for(const x of axes[0])for(const z of axes[1]){
   const key=[x,z,rotation].map(v=>v.toFixed(7)).join(':');if(seen.has(key))continue;seen.add(key);
   const f={id:`auto-bath-${room.id}-${kind}`,kind,room:room.id,x,z,rotation,source:'typical',evidence:{note:'입력된 욕실 다각형 안의 바닥 설치 샤워 예시. 변기·세면대는 기존 실제 벽 지지 규칙 유지.'}},bounds=furnishingBounds(f);
   if(!fixtureInsideRoomFloor(home,room,f)||clearances.some(b=>rectanglesOverlap(bounds,b)))continue;
   home.furnishings.push(f);try{validateHome(home);out.push({f,bounds,wall:null,backGap:null,basis:'floor-mounted shower inside explicit polygon'});}catch(e){noteRejection('bathroom-layout:shower-candidate',e)}finally{home.furnishings.pop();}
  }
 }
 return out;
}

function arrangeBathroomBase(home,room,gaps,settings,preserve) {
  const original=home.furnishings,originalSpawn=room.spawn,originalBounds=room.bounds,removed=original.filter(f=>f.room===room.id&&BATH_KINDS.has(f.kind));
  let localRepair=null;
  if((room.polygon??room.footprint)&&(!settings.requested_water_kind||removed.some(f=>f.kind===settings.requested_water_kind||(settings.requested_water_kind==='shower'&&f.kind==='shower-compact')))){
    localRepair=nudgeBathroom(home,room,removed,settings,preserve);
    if(localRepair.status==='placed')return {...localRepair,template:'local-translations',removed};
  }
  home.furnishings=original.filter(f=>!removed.includes(f));
  const near=gaps.filter(g=>contains(padded(room.bounds,settings.door_edge_tolerance),[g.position.x,g.position.z]));
  const openings=unblockedDoorGaps(home,near),clearances=openings.map(g=>doorClearance(g,settings.door_clearance));
  const protectedSpawns=home.rooms.filter(r=>r.id!==room.id||!settings.allow_view_relocation).map(r=>({x:r.spawn[0],z:r.spawn[1],radius:settings.spawn_radius})).filter(p=>canOccupy(p,home,p.radius));
  const sides=[room.bounds[2]-room.bounds[0],room.bounds[3]-room.bounds[1]].sort((a,b)=>a-b);
  // Choose the example type at centimetre resolution; feasibility still uses
  // exact wall geometry and the original collision / clearance checks below.
  const step=settings.type_decision_step??0;
  const nominal=step?sides.map(v=>Math.round(v/step)*step):sides;
  const kinds=settings.requested_water_kind?[settings.requested_water_kind]:nominal[0]>=settings.bathtub_minimum_short_side&&nominal[1]>=settings.bathtub_minimum_long_side?['bathtub','shower']:
    settings.allow_compact_tub_fallback?['shower','bathtub']:['shower'];
  if(settings.allow_compact_shower&&(!settings.requested_water_kind||settings.requested_water_kind==='shower'))kinds.push('shower-compact');
  const candidates={};for(const kind of [...kinds,'toilet','basin'])candidates[kind]=anchors(home,room,kind,settings,clearances,protectedSpawns);
  const partitions=settings.same_compartment?bathroomPartitions(home,room,gaps,settings.boundary):[];
  const report={room:room.id,size:sides,removed,doorClearance:clearances,anchorCounts:Object.fromEntries(Object.entries(candidates).map(([k,v])=>[k,v.length])),testedLayouts:0,navigationRejected:0,partitions,compartmentRejected:0,localRepair,enumeratedCombinations:0,overlapRejected:0,layoutTrials:[]};
  report.solidWallGapCandidatesExcluded=near.filter(g=>!openings.includes(g));
  if(settings.candidate_diagnostics)report.candidateScores=candidates;
  search:for(const kind of kinds)for(const water of candidates[kind])for(const toilet of candidates.toilet) {
    if(rectanglesOverlap(padded(water.bounds,settings.fixture_gap),toilet.bounds)){report.enumeratedCombinations+=candidates.basin.length;report.overlapRejected+=candidates.basin.length;continue;}
    for(const basin of candidates.basin) {
      report.enumeratedCombinations++;
      if(rectanglesOverlap(padded(water.bounds,settings.fixture_gap),basin.bounds)||rectanglesOverlap(padded(toilet.bounds,settings.fixture_gap),basin.bounds)){report.overlapRejected++;continue;}
      const items=[water.f,toilet.f,basin.f],compartment=fixtureCompartment(originalBounds,items,partitions,settings.boundary.minimum_remaining_side);
      if(!compartment){report.compartmentRejected++;continue;}
      if(settings.requested_water_kind&&settings.front_clearance?.enabled&&!toiletFrontSpace({...home,furnishings:[...home.furnishings,...items]},toilet.f,settings.front_clearance).passed){report.frontRejected=(report.frontRejected??0)+1;continue;}
      room.bounds=compartment.bounds;home.furnishings.push(...items);report.testedLayouts++;
      let ok=false;try {if(relocateBathSpawn(home,room,settings)){validateHome(home);ok=preserve();}} catch(e){noteRejection('bathroom-layout:spawn-relocation',e)}
      report.layoutTrials.push({items:items.map(f=>({id:f.id,kind:f.kind,x:f.x,z:f.z,rotation:f.rotation})),passed:ok});
      if(ok){report.status='placed';report.compartment=compartment;report.template=kind==='bathtub'?'tub-with-side-sanitary':sides[1]/sides[0]>=1.6?'linear-shower':'corner-shower';report.placements=items;report.anchors=[water,toilet,basin].map(({f,wall,backGap})=>({id:f.id,wall,backGap}));return report;}
      home.furnishings.splice(-items.length);room.spawn=originalSpawn;room.bounds=originalBounds;report.navigationRejected++;
      if(!(room.polygon??room.footprint)&&report.navigationRejected>=settings.maximum_navigation_attempts)break search;
    }
  }
  if(room.polygon??room.footprint){
    report.floorWaterCounts={};
    for(const kind of kinds.filter(k=>['shower','shower-compact'].includes(k))){
      const extra=floorWaterAnchors(home,room,kind,settings,clearances);report.floorWaterCounts[kind]=extra.length;
      for(const water of extra)for(const toilet of candidates.toilet)for(const basin of candidates.basin){
        report.enumeratedCombinations++;
        if(rectanglesOverlap(padded(water.bounds,settings.fixture_gap),toilet.bounds)||rectanglesOverlap(padded(water.bounds,settings.fixture_gap),basin.bounds)||rectanglesOverlap(padded(toilet.bounds,settings.fixture_gap),basin.bounds)){report.overlapRejected++;continue;}
        const items=[water.f,toilet.f,basin.f],compartment=fixtureCompartment(originalBounds,items,partitions,settings.boundary.minimum_remaining_side);
        if(!compartment){report.compartmentRejected++;continue;}
        if(settings.requested_water_kind&&settings.front_clearance?.enabled&&!toiletFrontSpace({...home,furnishings:[...home.furnishings,...items]},toilet.f,settings.front_clearance).passed){report.frontRejected=(report.frontRejected??0)+1;continue;}
        room.bounds=compartment.bounds;home.furnishings.push(...items);report.testedLayouts++;let ok=false;
        try{if(relocateBathSpawn(home,room,settings)){validateHome(home);ok=preserve();}}catch(e){noteRejection('bathroom-layout:spawn-relocation-retry',e)}
        report.layoutTrials.push({items:items.map(f=>({id:f.id,kind:f.kind,x:f.x,z:f.z,rotation:f.rotation})),passed:ok,basis:'floor-mounted shower; physical-wall sanitary anchors'});
        if(ok){report.status='placed';report.compartment=compartment;report.template='polygon-floor-shower';report.placements=items;report.anchors=[water,toilet,basin].map(({f,wall,backGap})=>({id:f.id,wall,backGap}));return report;}
        home.furnishings.splice(-items.length);room.spawn=originalSpawn;room.bounds=originalBounds;report.navigationRejected++;
      }
      candidates[kind].push(...extra);
    }
  }
  // An explicit polygon must retain a water fixture; two-fixture fallback is not success.
  if(room.polygon??room.footprint)report.allCandidates=candidates;
  room.spawn=originalSpawn;room.bounds=originalBounds;
  const invalid=removed.filter(f=>!fixtureInsideRoomFloor(home,room,f));
  home.furnishings=original.filter(f=>!invalid.includes(f));
  report.invalidOriginalsOmitted=invalid;
  report.status='omitted';report.reason='No joint three-fixture layout in one physical compartment with clear door frontage, supported wall backs and complete routes';return report;
}

/** Keep good layouts exact; recover bad ones in the documented order. */
export function improveToiletClearance(home,room,gaps,settings,preserve){
 const original=home.furnishings,oldRoom=structuredClone(room),items=original.filter(f=>f.room===room.id&&BATH_KINDS.has(f.kind));
 const toilet=items.find(f=>f.kind==='toilet'),basin=items.find(f=>f.kind==='basin'),water=items.find(f=>['bathtub','shower','shower-compact'].includes(f.kind));
 if(!toilet||!basin||!water)return {room:room.id,button:room.name,status:'incomplete',reason:'All three fixture types are required before clearance recovery'};
 const before=toiletFrontSpace(home,toilet,settings.front_clearance),report={room:room.id,button:room.name,status:'running',before,stages:[],testedLayouts:0,navigationRejected:0,placements:[],candidateCounts:{},maximumGeometricDepth:null};
 if(before.passed){return {...report,status:'placed',stage:0,template:'existing-clearance-preserved',after:before,placements:items,unchanged:true};}
 const remaining=original.filter(f=>!items.includes(f));home.furnishings=remaining;
 const reset=()=>{home.furnishings=[...remaining];for(const k of Object.keys(room))delete room[k];Object.assign(room,structuredClone(oldRoom));};
 const near=unblockedDoorGaps(home,gaps.filter(g=>contains(padded(room.bounds,settings.door_edge_tolerance),[g.position.x,g.position.z]))),clearances=near.map(g=>doorClearance(g,settings.door_clearance));
 const protectedSpawns=home.rooms.filter(r=>r.id!==room.id).map(r=>({x:r.spawn[0],z:r.spawn[1],radius:settings.spawn_radius})).filter(p=>canOccupy(p,home,p.radius));
 const cfg={...settings,exhaustive_anchors:true,anchor_hints:items};
 const candidates={};
 for(const kind of [...new Set([water.kind,'toilet','basin',...(water.kind==='shower'?['shower-compact']:[])])]){
  const source=kind==='toilet'?toilet:kind==='basin'?basin:water;
  const raw=anchors(home,room,kind,cfg,clearances,protectedSpawns);
  if(room.polygon??room.footprint)raw.push(...floorWaterAnchors(home,room,kind,cfg,clearances));
  // Preserve an already feasible source pose, including its exact numeric spelling.
  if(kind===source.kind)raw.unshift({f:source,bounds:furnishingBounds(source),basis:'existing pose'});
  const seen=new Set();candidates[kind]=raw.filter(a=>{const key=[a.f.x,a.f.z,a.f.rotation].map(v=>v.toFixed(7)).join(':');if(seen.has(key))return false;seen.add(key);return true;}).map(a=>({f:{...source,kind,x:a.f.x,z:a.f.z,rotation:a.f.rotation},bounds:a.bounds}));
  candidates[kind].sort((a,b)=>Math.hypot(a.f.x-source.x,a.f.z-source.z)-Math.hypot(b.f.x-source.x,b.f.z-source.z));report.candidateCounts[kind]=candidates[kind].length;
 }
 const validFixed=f=>fixtureInsideRoomFloor(home,room,f)&&!clearances.some(b=>rectanglesOverlap(furnishingBounds(f),b));
 const partitions=settings.same_compartment?bathroomPartitions(home,room,near,settings.boundary):[];
 const feasible=group=>(!partitions.length||fixtureCompartment(room.bounds,group,partitions,settings.boundary.minimum_remaining_side))&&group.every(validFixed)&&group.every((f,i)=>group.slice(i+1).every(g=>!rectanglesOverlap(padded(furnishingBounds(f),settings.fixture_gap),furnishingBounds(g))));
 const baselineDepth=before.availableDepth??Infinity,fallback=[];
 const attempt=(group,stage,clearance)=>{
  reset();home.furnishings.push(...group);report.testedLayouts++;stage.navigationTests++;
  let ok=false;try{if(relocateBathSpawn(home,room,settings)){validateHome(home);ok=preserve();}}catch(e){noteRejection('bathroom-layout:spawn-relocation-final',e)}
  if(!ok){report.navigationRejected++;reset();return false;}
  report.status=clearance.passed?'placed':'best-effort';report.stage=stage.stage;report.after=clearance;report.placements=group;report.template='toilet-front-clearance';report.unchanged=JSON.stringify(group)===JSON.stringify(items);return true;
 };
 const evaluate=(group,stage)=>{
  stage.enumerated++;if(!feasible(group)){stage.geometryRejected++;return false;}
  const temporary={...home,furnishings:[...remaining,...group]},clearance=toiletFrontSpace(temporary,group.find(f=>f.kind==='toilet'),settings.front_clearance);
  report.maximumGeometricDepth=Math.max(report.maximumGeometricDepth??0,clearance.availableDepth??Infinity);
  if(!clearance.passed){stage.clearanceRejected++;if((clearance.availableDepth??Infinity)>baselineDepth+1e-7)fallback.push({group,stage,clearance});return false;}
  return attempt(group,stage,clearance);
 };
 const makeStage=n=>{const s={stage:n,enumerated:0,geometryRejected:0,clearanceRejected:0,navigationTests:0,complete:false};report.stages.push(s);return s;};
 const first=makeStage(1);
 for(const source of [toilet,basin,water])for(const a of candidates[source.kind]){
  if(evaluate(items.map(f=>f===source?a.f:f),first))return report;
 }first.complete=true;
 for(const stageNumber of [2,3]){
  if(stageNumber===3&&water.kind!=='shower'){report.stage3Skipped='Only shower is replaced with shower-compact; retained water kind is '+water.kind;continue;}
  const stage=makeStage(stageNumber),kind=stageNumber===2?water.kind:'shower-compact';
  for(const t of candidates.toilet)for(const b of candidates.basin){
   if(rectanglesOverlap(padded(t.bounds,settings.fixture_gap),b.bounds)){stage.enumerated+=candidates[kind].length;stage.geometryRejected+=candidates[kind].length;continue;}
   for(const w of candidates[kind])if(evaluate([w.f,t.f,b.f],stage))return report;
  }stage.complete=true;
 }
 fallback.sort((a,b)=>(b.clearance.availableDepth??Infinity)-(a.clearance.availableDepth??Infinity));
 report.exhaustedCandidates=Object.fromEntries(Object.entries(candidates).map(([kind,values])=>[kind,values.map(a=>a.f)]));
 for(const candidate of fallback)if(attempt(candidate.group,candidate.stage,candidate.clearance)){report.reason='All sampled full-depth layouts failed; maximum safe strip depth among valid candidates selected without lowering the 0.45m criterion';return report;}
 reset();home.furnishings=original;
 return {...report,status:'best-effort',stage:null,unchanged:true,after:before,placements:items,reason:'Exhaustive sampled layouts offered no safe front-strip improvement; original fixtures retained'};
}

export function arrangeBathroom(home,room,gaps,settings,preserve){
 if(settings.requested_water_kind&&!['bathtub','shower'].includes(settings.requested_water_kind))throw Error('Invalid requested water fixture kind');
 const items=home.furnishings.filter(f=>f.room===room.id&&BATH_KINDS.has(f.kind));
 const matches=items.some(f=>f.kind===settings.requested_water_kind||(settings.requested_water_kind==='shower'&&f.kind==='shower-compact'));
 if(settings.requested_water_kind&&!matches){
  const previous=home.furnishings,oldRoom=structuredClone(room);
  const result=arrangeBathroomBase(home,room,gaps,settings,preserve);
  if(result.status==='placed')return {...result,requestedWaterKind:settings.requested_water_kind};
  home.furnishings=previous;for(const k of Object.keys(room))delete room[k];Object.assign(room,oldRoom);
  return {...result,status:'held-card-layout',requestedWaterKind:settings.requested_water_kind,unchanged:true,reason:'Requested kind has no feasible three-fixture layout under the unchanged clearance and route rules; original retained'};
 }
 const complete=items.some(f=>f.kind==='toilet')&&items.some(f=>f.kind==='basin')&&items.some(f=>['bathtub','shower','shower-compact'].includes(f.kind));
 if(settings.front_clearance?.enabled&&complete&&items.every(f=>fixtureInsideRoomFloor(home,room,f)))return improveToiletClearance(home,room,gaps,settings,preserve);
 const result=arrangeBathroomBase(home,room,gaps,settings,preserve);
 if(settings.front_clearance?.enabled&&result.status==='placed'){
  const improved=improveToiletClearance(home,room,gaps,settings,preserve);return {...improved,initialLayout:result};
 }
 return result;
}
