import settings from '../../configs/visual/photo-mask-study.json' with {type:'json'};
export function selectedPhotoRepair(home,window,source,query=null,config=settings){
  const approved=!!home.automation&&(config.approved_windows?.[home.id]||[]).some(r=>r.window===window&&r.source===source);
  return query==='observed'||(query===null&&approved)?config.repairs[source]||null:null;
}
