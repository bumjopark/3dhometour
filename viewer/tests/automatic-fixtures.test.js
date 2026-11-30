import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {wallGaps,doorCandidates,bathPreference,reachableRooms} from '../src/automatic-fixtures.js';
const rules=JSON.parse(readFileSync(new URL('../../configs/automation/required-fixtures.json',import.meta.url)));
const wall=(id,a,b)=>({id,from:a,to:b,thickness:.16,height:2.4});
function sample(width=.9){return {floor:{minX:0,minZ:0,maxX:7,maxZ:6},start:{x:2,z:2},rooms:[{id:'bed',autoKind:'bedroom',bounds:[0,0,3,6],spawn:[2,2]},{id:'living',autoKind:'living',bounds:[3,0,7,6],spawn:[5,3]}],walls:[wall('a',[3,0],[3,2]),wall('b',[3,2+width],[3,6])],furnishings:[],openings:[],obstacles:[],exclusions:[]};}
test('narrow real wall gap joins a closed room and open neighbor without moving walls',()=>{
  const home=sample(),before=JSON.stringify(home.walls),gaps=doorCandidates(home,rules.door);
  assert.equal(gaps.accepted.length,1);assert.deepEqual(gaps.accepted[0].connects,['bed','living']);
  assert.equal(JSON.stringify(home.walls),before);assert.deepEqual(reachableRooms(home,.22),['bed','living']);
});
test('wide open living-kitchen passage receives no frame',()=>{
  assert.equal(wallGaps(sample(2.4),rules.door).length,0);
  const home=sample();home.rooms[0].autoKind='kitchen';assert.equal(doorCandidates(home,rules.door).accepted.length,0);
});
test('partition end facing a perpendicular jamb is a real opening',()=>{
  const home=sample();home.walls=[wall('short',[3,0],[3,2]),wall('jamb',[3,2.9],[6,2.9])];
  const gaps=wallGaps(home,rules.door);assert.equal(gaps.length,1);assert.equal(gaps[0].jamb,'perpendicular-wall');
});
test('overlapping segment or obstruction does not create an invented opening',()=>{
  const home=sample();home.walls.push(wall('cover',[3,1],[3,4]));assert.equal(wallGaps(home,rules.door).length,0);
  const blocked=sample();blocked.walls.push(wall('block',[2.8,2.45],[3.2,2.45]));assert.equal(doorCandidates(blocked,rules.door).accepted.length,0);
});
test('bath size selects a typical tub only when both dimensions fit the calibrated rule',()=>{
  assert.equal(bathPreference({bounds:[0,0,1.6,2.5]},rules.bath),'bathtub');
  assert.equal(bathPreference({bounds:[0,0,2.5,1.6]},rules.bath),'bathtub');
  assert.equal(bathPreference({bounds:[0,0,1.3,2.5]},rules.bath),'shower');
  assert.equal(bathPreference({bounds:[0,0,1.6,2.1]},rules.bath),'shower');
});
