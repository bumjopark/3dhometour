import {test} from 'node:test';
import assert from 'node:assert/strict';
import {apartmentLayout} from '../src/apartment-context.js';
import {selectExteriorVariant,parseExteriorVariant} from '../src/exterior-variant.js';

test('illustrative neighborhood is stable, house-specific and has 20–30 floors with generous block gaps',()=>{
  const a=apartmentLayout('automatic-a');assert.deepEqual(a,apartmentLayout('automatic-a'));assert.notDeepEqual(a,apartmentLayout('automatic-b'));
  assert.ok(a.buildings.length>=16);
  for(const b of a.buildings){assert.ok(b.storeys>=20&&b.storeys<=30);assert.ok(Math.hypot(b.x,b.z)>70);
    const radius=Math.hypot(b.width,b.depth)/2;
    const nearest=Math.min(...a.buildings.filter(c=>c!==b).map(c=>Math.hypot(b.x-c.x,b.z-c.z)-radius-Math.hypot(c.width,c.depth)/2));
    assert.ok(nearest>=40&&nearest<=120,String(nearest));
  }
});
test('apartment comparison retains approved photos and default facade selection',()=>{
  const published={homes:{sample:{automaticPhotoApproved:true,photos:{window:{url:'approved.jpg'}}}}};
  assert.equal(parseExteriorVariant('apartment-study'),'apartment-study');
  assert.deepEqual(selectExteriorVariant('apartment-study',published,{},null,null,'sample'),selectExteriorVariant('auto',published,{},null,null,'sample'));
});
