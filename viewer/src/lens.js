// General Panini (d=.5/1) and cylindrical projections. Coordinates are camera
// rays, not pixels. An inscribed crop avoids invented/clamped corner pixels.
export const LENSES = ['default','wide70','wide70cap110','panini50','panini100','cyl'];
export const parseLens = value => LENSES.includes(value) ? value : 'default';
export const curvedLens = lens => ['panini50','panini100','cyl'].includes(lens);
export function selectLens(explicit, aspect, threshold=2.1) {
  return explicit !== null ? parseLens(explicit) : aspect > threshold ? 'panini50' : 'wide70cap110';
}
export function lensSourceSize(lens,aspect,fov,width,height,{maxPixels=6000000,maxDimension=8192,maxScale=2}={}) {
  const magnification=Math.tan(fov*Math.PI/360)/lensCrop(lens,aspect,fov);
  const scale=Math.min(magnification,maxScale,Math.sqrt(maxPixels/(width*height)),maxDimension/width,maxDimension/height);
  return {width:Math.max(1,Math.floor(width*scale)),height:Math.max(1,Math.floor(height*scale)),magnification,scale,capped:scale+1e-6<magnification};
}
export function lensFov(lens, aspect, fallback) {
  if(lens==='default')return fallback;
  if(lens==='wide70cap110')return Math.min(70,2*Math.atan(Math.tan(55*Math.PI/180)/aspect)*180/Math.PI);
  return 70;
}
export function projectRay(x,y,lens) {
  const theta=Math.atan(x),c=Math.cos(theta);
  if(lens==='cyl')return [theta,y*c];
  if(!curvedLens(lens))return [x,y];
  const d=lens==='panini50'?.5:1,k=(d+1)/(d+c);
  return [k*Math.sin(theta),k*y*c];
}
export function unprojectRay(u,v,lens) {
  if(!curvedLens(lens))return [u,v];
  const d=lens==='panini50'?.5:1;
  const theta=lens==='cyl'?u:Math.atan(u/(d+1))+Math.asin(u*d/Math.hypot(d+1,u));
  const c=Math.cos(theta);
  return [Math.tan(theta),lens==='cyl'?v/c:v*(d+c)/((d+1)*c)];
}
export function lensCrop(lens,aspect,vertical=70) {
  const tanV=Math.tan(vertical*Math.PI/360),tanH=tanV*aspect;
  if(!curvedLens(lens))return tanV;
  let low=0,high=tanV;
  for(let i=0;i<50;i++) {
    const s=(low+high)/2,[x,y]=unprojectRay(s*aspect,s,lens);
    if(x<=tanH && y<=tanV && x>=0 && y>=0)low=s;else high=s;
  }
  return low;
}
