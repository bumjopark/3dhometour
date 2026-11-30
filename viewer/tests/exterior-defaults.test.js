import {test} from 'node:test';
import assert from 'node:assert/strict';
import {automaticApartmentEnabled,windowPlaneEnabled} from '../src/exterior-defaults.js';
const policy={enabled:true,automatic_illustration:'apartment-study',window_plane_homes:{'ujeonghanyang84-auto-v1':['auto-window-36-5','auto-window-40-5']}};
test('approved automatic context covers mixed photo homes and future automatic homes, not manual homes',()=>{
  const photo={automaticPhotoApproved:true};
  assert.equal(automaticApartmentEnabled({automation:{}},'auto',photo,policy),true);
  assert.equal(automaticApartmentEnabled({automation:{}},'auto',null,policy),true);
  assert.equal(automaticApartmentEnabled({},'auto',photo),false);
  assert.equal(automaticApartmentEnabled({automation:{}},'published',photo),false);
});
test('only decoded bedroom windows receive default projection correction',()=>{
  const home={id:'ujeonghanyang84-auto-v1',automation:{}},photo={automaticPhotoApproved:true};
  for(const id of ['auto-window-36-5','auto-window-40-5'])assert.equal(windowPlaneEnabled(home,'auto',photo,id,policy),true);
  for(const id of ['auto-window-44-5','balcony-window'])assert.equal(windowPlaneEnabled(home,'auto',photo,id),false);
  assert.equal(windowPlaneEnabled(home,'published',photo,'auto-window-36-5'),false);
  assert.equal(windowPlaneEnabled({id:home.id},'auto',photo,'auto-window-36-5'),false);
  assert.equal(windowPlaneEnabled(home,'auto',null,'auto-window-36-5'),false);
});
test('a held publication cannot activate in a later unrelated build',()=>{
  const home={id:'ujeonghanyang84-auto-v1',automation:{}},photo={automaticPhotoApproved:true},held={...policy,enabled:false};
  assert.equal(automaticApartmentEnabled(home,'auto',photo,held),false);
  assert.equal(windowPlaneEnabled(home,'auto',photo,'auto-window-36-5',held),false);
  assert.equal(windowPlaneEnabled(home,'window-plane-study',photo,'auto-window-36-5',held),true);
});
