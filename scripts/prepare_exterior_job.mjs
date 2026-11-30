import {readFileSync,writeFileSync,mkdirSync,existsSync,linkSync,copyFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,basename} from 'node:path';
import {exteriorWindows} from '../viewer/src/exterior-photos.js';
import {roomAt} from '../viewer/src/navigation.js';

const [configPath,name,output,jobId,gpuText,overridesPath]=process.argv.slice(2);
if(!/^[a-z0-9_-]{1,64}$/.test(jobId)||!['0','1'].includes(gpuText))throw Error('Invalid job metadata');
if(existsSync(output))throw Error('Preserve prior job directory');
const read=p=>JSON.parse(readFileSync(p)),sha=p=>createHash('sha256').update(readFileSync(p)).digest('hex');
const cfg=read(configPath),spec=cfg.homes[name];if(!spec)throw Error('Unknown home');
const singlePhoto=cfg.processing_mode==='single-photo';
if(singlePhoto && (cfg.input_only!==true||cfg.comparison_only!==true||cfg.promotion_enabled!==false||overridesPath))throw Error('Single photos require comparison-only mode and unchanged masks');
if(overridesPath){const overrides=read(overridesPath);if(Object.keys(overrides).some(k=>!(k in cfg.processing)))throw Error('Only known processing settings may be overridden');cfg.processing={...cfg.processing,...overrides};}
const home=read(spec.home_path);
// The automatic pipeline must never open agent-labelled windows or clips.
let prior={};
if(cfg.input_only===true){
 if(home.automation?.manualCoordinatePairs!==0||home.automation?.method!=='image-cv-ocr-rules'||spec.prior_manual_dependencies.length)throw Error('Input-only generated home required');
 if(singlePhoto){if(spec.videos.some(v=>v.sameUnit===false))throw Error('Confirmed different units cannot supply automatic comparison photos');}
 else if(spec.videos.some(v=>v.sameUnit!==true||v.unitContinuousVerified!==true))throw Error('Automatic exterior requires independently verified same-unit continuity');
}else{
 const candidate=read('configs/visual/exterior-photos.json'),published=read('configs/visual/exterior-published.json');
 prior=candidate.homes[home.id]??published.homes[home.id]??{};
}
const windows=exteriorWindows(home,prior).map(w=>{
  const angle=w.rotationY||0,n=[Math.sin(angle),Math.cos(angle)];
  const explicit=prior.windowRooms?.[w.id]??w.id.replace(/-plan-window$|-window$/,'');
  let room=home.rooms.find(r=>r.id===explicit);
  if(!room)for(const distance of [.35,.65,1]){room=roomAt({x:w.position[0]+n[0]*distance,z:w.position[2]+n[1]*distance},home);if(room)break;}
  return {...w,room:room?.id??null,facade:'face-'+((Math.round(angle/(Math.PI/2))%4+4)%4),roomAssignment:home.rooms.some(r=>r.id===explicit)?'existing-window-name-or-mapping':'inward-point-room-intersection'};
});
const job={id:jobId,kind:'exterior',created_at:new Date().toISOString(),home_id:home.id,home_name:name,gpu:Number(gpuText),
  settings:cfg.processing,policy:read(cfg.policy),policy_sha256:sha(cfg.policy),freeze_commit:cfg.freeze_commit,
  input_only:cfg.input_only===true,excluded_video_sources:spec.excluded_video_sources??[],prior_manual_dependencies:spec.prior_manual_dependencies,windows,segments:read(spec.room_video_config).segments,videos:[],
  home_sha256:sha(spec.home_path),input_config_sha256:sha(configPath),room_video_config_sha256:sha(spec.room_video_config),
  settings_override:overridesPath?{path:overridesPath,sha256:sha(overridesPath)}:null,
  prior_window_configuration:{additionalWindows:prior.additionalWindows??[],interiorWindowIds:prior.interiorWindowIds??[],masks:prior.masks??[],windowRooms:prior.windowRooms??{}},
  floor:home.floor,eyeHeight:home.eyeHeight,groundBelowFloor:prior.groundBelowFloor??18};
if(singlePhoto){
 const policy=read(cfg.single_photo_policy);
 if(sha(cfg.single_photo_policy)!==cfg.single_photo_policy_sha256||policy.exterior_rules_sha256!==cfg.settings_sha256||policy.promotion.automatic!==false)throw Error('Frozen single photo policy changed');
 Object.assign(job,{processing_mode:'single-photo',comparison_only:true,single_photo_policy:policy,single_photo_policy_sha256:cfg.single_photo_policy_sha256});
}
mkdirSync(output,{recursive:true});mkdirSync(output+'/videos');mkdirSync(output+'/tools');
copyFileSync(configPath,output+'/base-config.json');if(overridesPath)copyFileSync(overridesPath,output+'/settings-override.json');
if(singlePhoto)copyFileSync(cfg.single_photo_policy,output+'/single-photo-policy.json');
for(const v of spec.videos){const dst=output+'/videos/'+v.id+'.mp4';try{linkSync(resolve(v.path),dst);}catch{copyFileSync(v.path,dst);}job.videos.push({...v,input:'videos/'+v.id+'.mp4',sha256:sha(v.path)});}
for(const p of ['scripts/exterior_panorama.py','scripts/exterior_context_fit.py','deploy/gpu/run-exterior-job.py'])copyFileSync(p,output+'/tools/'+basename(p));
if(singlePhoto)copyFileSync('scripts/single_photo.py',output+'/tools/single_photo.py');
writeFileSync(output+'/job.json',JSON.stringify(job,null,2)+'\n');
console.log(JSON.stringify({home:home.id,windows:windows.length,facades:[...new Set(windows.map(w=>w.facade))],videos:job.videos.length}));
