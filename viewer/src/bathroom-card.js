/** Read operator-supplied fixture kinds; correspondence comes only from source OCR. */
const normalize=name=>name.replace(/\s+/gu,'').trim();
const inside=(b,p)=>b[0]-1e-9<=p[0]&&p[0]<=b[2]+1e-9&&b[1]-1e-9<=p[1]&&p[1]<=b[3]+1e-9;
export const waterKind=kind=>kind==='shower-compact'?'shower':kind;
export const bathroomCardMatched=row=>['matched','matched-by-elimination'].includes(row.status);
/** WO-171: model kinds, one-of-two complement, printed names, then ordinary size placement. */
export function resolveVlmBathroomCard(home,card,audit){
 const raw=card.bathrooms??[],names=raw.map(e=>normalize(e.name));
 const duplicate=new Set(names).size!==names.length;
 let model=duplicate?[]:raw.filter(e=>['bathtub','shower'].includes(e.water_kind)).map(e=>({...e,rule:'vlm-card'}));
 if(!duplicate&&raw.length===2&&model.length===1){
  const other=raw.find(e=>normalize(e.name)!==normalize(model[0].name));
  model.push({name:other.name,water_kind:model[0].water_kind==='bathtub'?'shower':'bathtub',rule:'other-of-two'});
 }
 const resolve=entries=>{
  const c=resolveBathroomCard(home,{bathrooms:entries.map(({name,water_kind})=>({name,water_kind}))},audit);
  if(c)for(const row of c.rows)row.kindRule=entries.find(e=>e.name===row.name).rule;
  return c;
 };
 const primary=resolve(model),fallback=resolve((card.printed_name_bathrooms??[]).map(e=>({...e,rule:'printed-name-rule'})));
 const rows=(primary?.rows??[]).filter(bathroomCardMatched);
 // Some responses omit the unknown entry. Only two observed bathroom labels plus
 // a unique located answer may supply the missing name; never list order.
 const observed=audit.labels.filter(l=>l.kind==='bath');
 if(!duplicate&&raw.length===1&&model.length===1&&rows.length===1&&observed.length===2&&new Set(observed.map(l=>normalize(l.name))).size===2){
  const other=observed.find(l=>l.id!==rows[0].label.id);
  const complement=resolve([{name:other.name,water_kind:model[0].water_kind==='bathtub'?'shower':'bathtub',rule:'other-of-two'}]);
  for(const r of (complement?.rows??[]).filter(bathroomCardMatched))if(!rows.some(x=>x.room===r.room))rows.push(r);
 }
 for(const r of (fallback?.rows??[]).filter(bathroomCardMatched))if(!rows.some(x=>x.room===r.room))rows.push(r);
 return {source:'vlm-card',fallbackToSizeRule:true,rows,gate_passed:true,duplicate_names_ignored:duplicate,
  model_rows:primary?.rows??[],printed_name_rows:fallback?.rows??[],
  unmatched_model_baths:home.rooms.filter(r=>r.autoKind==='bath'&&!rows.some(x=>x.room===r.id)).map(r=>({room:r.id,button:r.name,kindRule:'size-rule'}))};
}
export function resolveBathroomCard(home,card,audit){
 const entries=card?.bathrooms??[];
 if(!Array.isArray(entries))throw Error('bathrooms must be an array');
 const seen=new Set();
 for(const e of entries){
  if(!e||Object.keys(e).some(k=>!['name','water_kind'].includes(k))||typeof e.name!=='string'||!normalize(e.name)||!['bathtub','shower'].includes(e.water_kind))throw Error('Bathroom card accepts printed name and bathtub/shower only');
  if(seen.has(normalize(e.name)))throw Error('Duplicate bathroom card name');seen.add(normalize(e.name));
 }
 if(!entries.length)return null;
 if(!audit?.labels||!audit.originPixel||!audit.scale?.meters_per_pixel_axes)throw Error('Bathroom card requires the source plan audit');
 if(home.automation?.sourcePlanSha256&&home.automation.sourcePlanSha256!==audit.source_plan_sha256)throw Error('Card OCR source plan differs from the home');
 const scales=home.scaleEstimation?.metersPerPixelAxes??audit.scale.meters_per_pixel_axes,origin=audit.originPixel;
 if([...scales,...origin].some(x=>!Number.isFinite(x))||scales.some(x=>x<=0))throw Error('Invalid OCR coordinate frame');
 // Explicit semantic synonym authorized by WO-131; exact source text wins.
 const aliases={'가족욕실':'공용욕실'};
 const all=audit.labels.filter(l=>l.kind==='bath'),usedLabels=new Set();
 const locate=label=>{
  const point=label.position.map((v,i)=>(v-origin[i])*scales[i]);
  if(point.length!==2||point.some(v=>!Number.isFinite(v)))throw Error('Invalid source OCR point');
  return {id:label.id,name:label.name,pixel:label.position,world:point};
 };
 const rows=entries.map(e=>{
  const name=normalize(e.name);let labels=all.filter(l=>normalize(l.name)===name),alias=false;
  if(!labels.length&&aliases[name]){labels=all.filter(l=>normalize(l.name)===aliases[name]);alias=true;}
  const row={name:e.name,water_kind:e.water_kind,ocr_alias:alias,status:'unmatched',room:null,button:null};
  if(labels.length!==1)return {...row,reason:labels.length?'Multiple OCR labels':'No OCR label'};
  const source=labels[0];usedLabels.add(source);const label=locate(source);
  const rooms=home.rooms.filter(r=>r.autoKind==='bath'&&inside(r.bounds,label.world));
  return {...row,label,match_method:alias?'alias':'exact',candidates:rooms.map(r=>({room:r.id,button:r.name})),...(rooms.length===1?{status:'matched',room:rooms[0].id,button:rooms[0].name}:{reason:rooms.length?'Multiple containing bathrooms':'No containing bathroom'})};
 });
 for(const row of rows.filter(r=>r.status==='matched'))if(rows.filter(r=>r.room===row.room).length>1){row.status='unmatched';row.reason='Multiple card entries target one bathroom';}
 const missing=rows.filter(r=>r.status==='unmatched'&&r.reason==='No OCR label'),unused=all.filter(l=>!usedLabels.has(l));
 if(missing.length===1&&unused.length===1){
  const label=locate(unused[0]),rooms=home.rooms.filter(r=>r.autoKind==='bath'&&!rows.some(x=>bathroomCardMatched(x)&&x.room===r.id)&&inside(r.bounds,label.world));
  if(rooms.length===1){Object.assign(missing[0],{status:'matched-by-elimination',match_method:'elimination',label,room:rooms[0].id,button:rooms[0].name,candidates:[{room:rooms[0].id,button:rooms[0].name}]});delete missing[0].reason;}
 }
 const unmatched=rows.filter(r=>!bathroomCardMatched(r)).length;
 return {rows,unmatched,gate_passed:unmatched<4,coordinate_frame:{originPixel:origin,meters_per_pixel_axes:scales,scale_source:home.scaleEstimation?.metersPerPixelAxes?'retained home':'source plan audit'},unmatched_model_baths:home.rooms.filter(r=>r.autoKind==='bath'&&!rows.some(x=>bathroomCardMatched(x)&&x.room===r.id)).map(r=>({room:r.id,button:r.name}))};
}

/** Validate all final names before changing any room, so swaps are atomic. */
export function applyBathroomCardNames(home,card){
 if(!card)return [];
 const matched=card.rows.filter(bathroomCardMatched),names=new Map();
 for(const entry of matched){
  if(!home.rooms.some(r=>r.id===entry.room&&r.autoKind==='bath'))throw Error('Matched card bathroom missing');
  if(names.has(entry.room))throw Error('Multiple card names target one bathroom');
  names.set(entry.room,entry.name);
 }
 const seen=new Set();
 for(const room of home.rooms){const name=normalize(names.get(room.id)??room.name);if(seen.has(name))throw Error('Duplicate final room button name: '+name);seen.add(name);}
 const changes=[];
 for(const entry of matched){const room=home.rooms.find(r=>r.id===entry.room),before=room.name;if(before!==entry.name)changes.push({room:room.id,before_button:before,button:entry.name});room.name=entry.name;entry.previous_button=before;entry.button=room.name;}
 return changes;
}
