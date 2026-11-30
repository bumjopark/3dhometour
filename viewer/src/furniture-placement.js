/** The generator's existing wall/corner candidates, shared by scoped repairs. */
import {FURNISHING_CATALOG} from './furnishing-catalog.js';
import {applianceAnchors} from './wall-appliances.js';
import {STORAGE_KINDS,storageAnchors} from './wall-storage.js';

export function furniturePlacementPoses(home,room,kind,parameters){
  if(STORAGE_KINDS.has(kind))return storageAnchors(home,room,kind,parameters.storage);
  if(parameters.wall_anchored_kinds?.includes(kind))return applianceAnchors(home,room,FURNISHING_CATALOG[kind].size);
  const [x0,z0,x1,z1]=room.bounds,poses=[];
  for(const rotation of [0,Math.PI/2,Math.PI,-Math.PI/2]){
    const [mw,,md]=FURNISHING_CATALOG[kind].size,turn=Math.abs(Math.round(rotation/(Math.PI/2)))%2,dx=(turn?md:mw)/2,dz=(turn?mw:md)/2;
    for(const fx of [0,.5,1])for(const fz of [0,.5,1]){
      if(fx===.5&&fz===.5)continue;
      const margin=parameters.wall_margin,x=x0+dx+margin+(x1-x0-2*dx-2*margin)*fx,z=z0+dz+margin+(z1-z0-2*dz-2*margin)*fz;
      if(x1-x0<2*dx+2*margin||z1-z0<2*dz+2*margin)continue;
      poses.push({x,z,rotation});
    }
  }
  return poses;
}
