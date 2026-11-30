import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {validateHome} from '../src/validate-home.js';
import {canOccupy,moveWithCollisions} from '../src/navigation.js';

const source=JSON.parse(fs.readFileSync(new URL('../public/homes/pyeongchon84b-mesh-v18.json',import.meta.url)));
function candidate(){
  const h=structuredClone(source);
  h.alignment={...h.alignment,status:'estimated',confidence:'low',evidenceUrl:'./test.json'};
  h.splat={url:'./test.ply',provenance:'Test only',collisionSource:'meshInterior',
    alignment:{scale:1,position:[0,0,0],rotation:[0,0,0]},
    coverage:{roomIds:['kitchen'],cameraHullXZ:[[5,2],[7,2],[7,4.5],[5,4.5]],notes:'Test camera extent only'}};
  return h;
}
test('home-coordinate learned appearance preserves fixture collision exactly',()=>{
  const h=candidate();validateHome(h);
  for(let x=4.5;x<7.5;x+=.2)for(let z=.5;z<4.7;z+=.2){
    const p={x,z};assert.equal(canOccupy(p,h),canOccupy(p,source));
    if(canOccupy(p,h))assert.deepEqual(moveWithCollisions(p,{x:.1,z:-.1},h),moveWithCollisions(p,{x:.1,z:-.1},source));
  }
});
test('mixed coordinate systems and missing collision declaration remain invalid',()=>{
  for(const change of [h=>delete h.splat.collisionSource,h=>h.splat.alignment.scale=.46,
    h=>h.splat.alignment.position[0]=1,h=>h.splat.alignment.rotation[1]=.1,
    h=>h.obstacles.pop(),h=>h.alignment.status='unverified']){
    const h=candidate();change(h);assert.throws(()=>validateHome(h),/Invalid home data/);
  }
});
