// Promotion is facade-local: an unobserved facade cannot veto another facade.
export const parseExteriorVariant=value=>['window-context','facade-panorama','depth-layers','approved-facades','auto-photo','apartment-study','window-plane-study'].includes(value)?value:'published';
export function selectExteriorVariant(value,published,candidate,contexts,panoramas=null,homeId=null,layers=null,autoPhotos=null) {
  if(value==='apartment-study'||value==='window-plane-study')return selectExteriorVariant('auto',published,candidate,contexts,panoramas,homeId,layers,autoPhotos);
  if(value==='auto-photo'){
    const photo=autoPhotos?.homes?.[homeId];
    if(!photo || !Object.keys(photo.photos??{}).length)
      return selectExteriorVariant('auto',published,candidate,contexts,panoramas,homeId,layers);
    return {variant:'auto-photo',promoted:false,contexts:null,photos:{...published,homes:{...published.homes,[homeId]:photo}}};
  }
  if(value==='auto'||value==='depth-layers'){
    // Keep the previous approved panorama address independent of new depth approvals.
    const baseline=selectExteriorVariant('approved-facades',published,candidate,contexts,panoramas,homeId);
    const base=baseline.photos.homes[homeId]??{photos:{}};
    const replacements=Object.fromEntries(Object.entries(layers?.homes?.[homeId]?.facades??{}).filter(([,f])=>
      f.status==='candidate' && f.url && (value==='depth-layers'||f.promotion?.passed===true)));
    if(!Object.keys(replacements).length)return baseline;
    const windows=new Set(Object.values(replacements).flatMap(f=>f.windows));
    return {variant:'depth-layers',promoted:value==='auto',contexts:null,photos:{...baseline.photos,homes:{...baseline.photos.homes,[homeId]:{
      ...base,photos:Object.fromEntries(Object.entries(base.photos??{}).filter(([id])=>!windows.has(id))),facades:{...base.facades,...replacements}}}}};
  }
  const source=panoramas?.homes?.[homeId];
  // A new comparison candidate must not overwrite an already approved view.
  const approved=Object.entries(source?.approvedFacades??source?.facades??{}).filter(([,f])=>f.status==='candidate'&&f.url&&f.promotion?.passed===true);
  if(value==='approved-facades'&&approved.length){
    const base=published.homes[homeId]??{photos:{}};
    const windows=new Set(approved.flatMap(([,f])=>f.windows));
    const extra=new Map((base.additionalWindows??[]).map(w=>[w.id,w]));
    for(const w of source.additionalWindows??[])if(windows.has(w.id))extra.set(w.id,w);
    // Keep the existing global sky, ground, city and all unapproved photos.
    const merged={...base,photos:Object.fromEntries(Object.entries(base.photos??{}).filter(([id])=>!windows.has(id))),
      facades:Object.fromEntries(approved),additionalWindows:[...extra.values()],
      windowRooms:{...base.windowRooms,...Object.fromEntries(Object.entries(source.windowRooms??{}).filter(([id])=>windows.has(id)))}};
    return {variant:'promoted-facades',photos:{...published,homes:{...published.homes,[homeId]:merged}},contexts:null};
  }
  const variant=value==='approved-facades'?'published':parseExteriorVariant(value);
  return {variant,photos:variant==='facade-panorama'?(panoramas??published):variant==='window-context'?candidate:published,contexts:variant==='window-context'?contexts:null};
}
