import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { validateHome } from '../src/validate-home.js';
import { roomVideoSegments, roomVideoUrl, videoTime, videoUnitRelation } from '../src/room-video.js';
import { viewerFov, horizontalFov } from '../src/viewer-projection.js';

const sample = () => {
  const home = JSON.parse(readFileSync(new URL('../public/homes/demo.json', import.meta.url)));
  home.videos = [{id:'source',youtubeId:'ISewZ5b_69E',title:'기존 영상',sameUnit:true},{id:'other',youtubeId:'CN65QHSaWDE',title:'추가 영상',sameUnit:'unknown'}];
  home.roomVideo = [{room:home.rooms[0].id,video:'source',startSeconds:0,endSeconds:15},{room:home.rooms[0].id,video:'other',startSeconds:40,endSeconds:65}];
  return home;
};
test('unit labels separate reviewed mirror evidence from unknown automatic input', () => {
  assert.equal(videoUnitRelation({youtubeId:'0tx5gg9Vjco',sameUnit:false}).relation,'mirrored');
  assert.equal(videoUnitRelation({youtubeId:'0tx5gg9Vjco',sameUnit:'unknown',unitRelation:'unknown'}).relation,'unknown');
  assert.equal(videoUnitRelation({youtubeId:'abcdefghijk',sameUnit:'unknown'}).relation,'unknown');
});
test('multi-video references validate without changing the home; missing rooms have no segments', () => {
  const home = sample(), copy = structuredClone(home);
  assert.equal(validateHome(home), home); assert.deepEqual(home, copy);
  assert.equal(roomVideoSegments(home, home.rooms[0].id).length, 2);
  assert.deepEqual(roomVideoSegments(home, 'missing'), []);
  home.videos[0].sameUnit = false; validateHome(home);
});
test('reject invalid video IDs, references, times, duplicate IDs and missing relation confidence', () => {
  for (const change of [h=>h.videos[0].youtubeId='https://evil.test', h=>h.videos[0].youtubeId='abcdefghijk\n', h=>h.videos[0].sameUnit=1, h=>delete h.videos[0].sameUnit, h=>h.videos[0].title='<iframe>', h=>h.videos.push(h.videos[0]), h=>h.roomVideo[0].room='missing', h=>h.roomVideo[0].video='missing', h=>h.roomVideo[0].startSeconds=-1, h=>h.roomVideo[0].startSeconds=1.2, h=>h.roomVideo[0].endSeconds=0, h=>h.roomVideo[0].endSeconds=Infinity, h=>h.roomVideo.push(h.roomVideo[0]), h=>delete h.videos, h=>delete h.roomVideo]) {
    const home=sample();change(home);assert.throws(()=>validateHome(home),/Invalid home data/);
  }
});
test('embed uses privacy domain, exact absolute start/end, and a matching fallback link', () => {
  const home=sample(), segment=roomVideoSegments(home,home.rooms[0].id)[1], url=new URL(roomVideoUrl(segment));
  assert.equal(url.origin,'https://www.youtube-nocookie.com');assert.equal(url.pathname,'/embed/CN65QHSaWDE');
  assert.equal(url.searchParams.get('start'),'40');assert.equal(url.searchParams.get('end'),'65');
  assert.equal(new URL(roomVideoUrl(segment,false)).searchParams.get('t'),'40s');assert.equal(videoTime(125),'2:05');
});
test('lens preserves nominal 65 degrees, caps wide horizontal angle at 90 and keeps a 50 degree vertical floor', () => {
  for(const aspect of [.4,1,1.5,1.8,2.1]) {
    const vertical=viewerFov(aspect);assert.ok(vertical<=65);assert.ok(horizontalFov(vertical,aspect)<=90.000001);
    if(aspect<=1.5)assert.equal(vertical,65);
  }
  for(const aspect of [2.4,2.8,4])assert.equal(viewerFov(aspect),50);
  assert.equal(viewerFov(1,42),42);assert.equal(viewerFov(4,42),42);assert.throws(()=>viewerFov(0));
});
