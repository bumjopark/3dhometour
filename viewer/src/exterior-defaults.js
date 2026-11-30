import defaults from '../../configs/visual/exterior-defaults.json' with {type:'json'};

export function automaticApartmentEnabled(home,variant,photoHome,policy=defaults){
  if(!home.automation)return false;
  if(variant==='auto')return policy.enabled!==false&&policy.automatic_illustration==='apartment-study';
  // The original comparison address remains reproducible.
  return variant==='apartment-study'&&!photoHome?.automaticPhotoApproved;
}
export function windowPlaneEnabled(home,variant,photoHome,windowId,policy=defaults){
  if(!home.automation||!photoHome?.automaticPhotoApproved)return false;
  return variant==='window-plane-study'||variant==='auto'&&policy.enabled!==false&&(policy.window_plane_homes[home.id]??[]).includes(windowId);
}
