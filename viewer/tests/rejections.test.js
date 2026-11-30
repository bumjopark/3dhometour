import test from 'node:test';import assert from 'node:assert/strict';
import {noteRejection,rejectionSummary,resetRejections} from '../src/rejections.js';
test('rejections are counted by stage and kind without changing control flow',()=>{
  resetRejections();
  noteRejection('s',new Error('Invalid home data: furnishings[3] overlaps a wall at 1.25'));
  noteRejection('s',new Error('Invalid home data: furnishings[4] overlaps a wall at 2.5'));
  noteRejection('s',new TypeError('Cannot read properties of undefined'));
  const rows=rejectionSummary();
  assert.deepEqual(rows.map(r=>[r.kind,r.count]),[['validation',2],['unexpected',1]]);
  resetRejections();assert.deepEqual(rejectionSummary(),[]);
});
