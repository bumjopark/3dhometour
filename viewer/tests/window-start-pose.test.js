import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {applyWindowStarts} from '../src/window-start.js';
import {windowStartPose} from '../../scripts/window_start_pose.mjs';

const read=p=>JSON.parse(readFileSync(new URL(p,import.meta.url)));
const rules=read('../../configs/automation/default-rules.json');

// WO-166: the window-view adoption check measures the photo from the pose the viewer
// will use once the photo is adopted, so the two must agree.
test('the adoption start equals the viewer start for an adopted automatic photo', () => {
  const home=read('../public/homes/cheongjugreenity84a-full-auto-v4.json');
  const pose=windowStartPose(structuredClone(home),'living1','auto-window-24-188',rules);
  assert.equal(pose.status,'window-facing');
  const viewer=structuredClone(home),window='auto-window-24-188';
  const photos={homes:{[home.id]:{automaticPhotoApproved:true,windowRooms:{[window]:'living1'},photos:{[window]:{url:'/example.webp'}}}}};
  assert.equal(applyWindowStarts(viewer,{photos})[0].status,'applied');
  const living=viewer.rooms.find(r=>r.id==='living1');
  assert.deepEqual([living.spawn[0],living.spawn[1],living.yaw],[pose.x,pose.z,pose.yaw]);
  assert.deepEqual([viewer.start.x,viewer.start.z],[pose.x,pose.z]);
});

test('a room without a window-facing start keeps its stored start', () => {
  const home=read('../public/homes/cheongjugreenity84a-full-auto-v4.json');
  // No view can reach 20 m, so no window-facing start exists.
  const strict={...rules,furniture:{...rules.furniture,start_view:{...rules.furniture.start_view,minimum_distance:20,maximum:20}}};
  const pose=windowStartPose(structuredClone(home),'living1','auto-window-24-188',strict);
  const room=home.rooms.find(r=>r.id==='living1');
  assert.equal(pose.status,'held');assert.deepEqual([pose.x,pose.z,pose.yaw],[room.spawn[0],room.spawn[1],room.yaw]);
});
