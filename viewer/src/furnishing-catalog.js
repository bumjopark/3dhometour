// Original, unbranded parametric models. Dimensions in metres [width,height,depth].
// Dimensions and assumptions are documented in /licenses/furnishings.json.
export const FURNISHING_CATALOG = Object.freeze({
  'entry-door': {size:[.9,2.1,.08], label:'현관문'},
  'interior-door': {size:[.8,2,.06], label:'열린 방문'},
  'shoe-cabinet': {size:[.75,2.01,.35], label:'신발장'},
  'base-cabinet': {size:[.6,.85,.6], label:'주방 하부장'},
  'countertop': {size:[.6,.03,.62], elevation:.85, label:'상판'},
  'sink-unit': {size:[.8,.9,.62], label:'싱크대'},
  'cooktop-unit': {size:[.6,.88,.62], label:'조리대'},
  'upper-cabinet': {size:[.6,.7,.35], elevation:1.45, label:'상부장'},
  'fridge': {size:[.913,1.79,.735], label:'냉장고'},
  'washer': {size:[.6,.85,.615], label:'세탁기'},
  'dryer': {size:[.6,.85,.615], label:'건조기'},
  'toilet': {size:[.4,.75,.715], label:'변기'},
  'basin': {size:[.6,.85,.48], label:'세면대'},
  'bathtub': {size:[1.4,.55,.7], label:'욕조'},
  'shower': {size:[.9,2,.9], label:'샤워부스'},
  'shower-compact': {size:[.8,2,.8], label:'작은 샤워부스'},
  'wardrobe': {size:[1,2.01,.58], label:'붙박이장'},
  'wardrobe-narrow': {size:[.6,2.01,.58], label:'좁은 붙박이장'},
  'bed-queen': {size:[1.6,1,2.1], label:'퀸 침대'},
  'bed-single': {size:[1,1,2.1], label:'싱글 침대'},
  'sofa': {size:[2.28,.83,.95], label:'소파'},
  'tv-console': {size:[1.8,1.25,.4], label:'TV장'},
  'dining-four': {size:[1.18,.85,1.55], label:'4인 식탁'},
  'desk': {size:[1,.75,1.05], label:'책상'},
  'living-cabinet': {size:[1.2,.64,.4], label:'거실장'},
});

export function furnishingBounds(item) {
  const model=FURNISHING_CATALOG[item.kind];
  if(!model) throw new Error(`Unknown furnishing kind: ${item.kind}`);
  const [w,,d]=model.size, c=Math.abs(Math.cos(item.rotation)),s=Math.abs(Math.sin(item.rotation));
  const dx=(w*c+d*s)/2,dz=(w*s+d*c)/2;
  return [item.x-dx,item.z-dz,item.x+dx,item.z+dz];
}
export function rectanglesOverlap(a,b) {
  return Math.min(a[2],b[2])-Math.max(a[0],b[0])>1e-7 && Math.min(a[3],b[3])-Math.max(a[1],b[1])>1e-7;
}
export function furnishingObstacles(home) {
  return (home.furnishings || []).filter(f=>(FURNISHING_CATALOG[f.kind]?.elevation || 0)<1.3).map(f=>furnishingBounds(f));
}
