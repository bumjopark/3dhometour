import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {replaySchedule, realElapsed, stageAt, formatClock, formatDuration, speedLabel, validateReplayLog, describeStage, REPLAY_TARGET_SECONDS, REPLAY_MAX_SECONDS} from '../src/build-replay.js';

const log = JSON.parse(readFileSync(new URL('../public/replay/onebailey84a-full-auto-v2.json', import.meta.url), 'utf8'));

const baseStages = log.stages.filter(s => s.id !== 'card' && !s.id.startsWith('ext-'));

test('the published replay log is valid, whitelisted and matches its home', () => {
  validateReplayLog(log);
  assert.equal(log.home, 'onebailey84a-full-auto-v2');
  assert.deepEqual(baseStages.map(s => s.id), ['read', 'outline', 'rooms', 'openings', 'furniture', 'fixtures', 'video', 'walk', 'check']);
  const text = JSON.stringify(log);
  for (const word of ['/home', '/mnt', '.env', 'private', 'ssh', 'review.json', 'model']) assert.ok(!text.includes(word), word);
  const home = JSON.parse(readFileSync(new URL('../public/homes/onebailey84a-full-auto-v2.json', import.meta.url), 'utf8'));
  assert.equal(log.floor.maxX.toFixed(2), home.floor.maxX.toFixed(2));
  assert.ok(log.stages.every(s => describeStage(s).length > 10));
});

test('the schedule fills about one minute and keeps the real seconds in order', () => {
  const s = replaySchedule(baseStages);
  assert.ok(Math.abs(s.total - REPLAY_TARGET_SECONDS) < 1, 'nine stages still take about one minute');
  assert.ok(Math.abs(s.stages.at(-1).end - (s.total - s.outro)) < 1e-9);
  for (let i = 1; i < s.stages.length; i++) assert.ok(Math.abs(s.stages[i].start - s.stages[i - 1].end) < 1e-9);
  const video = s.stages.find(x => x.id === 'video'), read = s.stages.find(x => x.id === 'read');
  assert.ok(video.end - video.start > read.end - read.start, 'the long stage still runs longest');
  assert.ok(video.end - video.start < 20, 'but not in proportion');
  assert.equal(realElapsed(s, 0), 0);
  assert.ok(Math.abs(realElapsed(s, s.total) - baseStages.reduce((a, x) => a + x.seconds, 0)) < 1e-6);
  let previous = -1;
  for (let t = 0; t <= s.total; t += .25) { const r = realElapsed(s, t); assert.ok(r >= previous); previous = r; }
  assert.equal(stageAt(s, 0), null);
  assert.equal(stageAt(s, video.start + .01).id, 'video');
});

test('labels and validation', () => {
  assert.equal(describeStage({id:'card',count:12}),'도면에서 방 이름 12개와 욕실 종류를 읽음');
  assert.equal(formatClock(2054.1), '34:14');
  assert.equal(formatDuration(2054.1), '34분 14초');
  assert.equal(formatDuration(8), '8초');
  assert.equal(formatDuration(60), '1분');
  assert.equal(formatDuration(90), '1분 30초');
  assert.equal(speedLabel(127), '×127 빠르게');
  assert.equal(speedLabel(.1), '천천히 보기');
  assert.equal(speedLabel(1), '실제 속도');
  assert.throws(() => validateReplayLog({schema: 2, stages: []}));
  assert.throws(() => validateReplayLog({schema: 1, floor: {maxX: 1}, stages: [{id: 'read', title: 'x', seconds: -1}]}));
});

test('more stages lengthen the replay at the same pace, up to the cap', () => {
  const base = replaySchedule(baseStages);
  const extra = [...baseStages, {id: 'ext-search', title: 'a', seconds: 60, queries: 3, results: 24, chosen: 2, downloaded: 2},
    {id: 'ext-scan', title: 'b', seconds: 600, frames: 2000, passing: 9, picked: 9, decodeDefects: 1},
    {id: 'ext-room', title: 'c', seconds: 120, qwen: 40, living: 1},
    {id: 'ext-photo', title: 'd', seconds: 3, passed: true, coverage: {start: .5, near: .27}}];
  const longer = replaySchedule(extra);
  assert.ok(longer.total > base.total && longer.total <= REPLAY_MAX_SECONDS);
  const span = (sch, id) => { const r = sch.stages.find(x => x.id === id); return r.end - r.start; };
  assert.ok(Math.abs(span(longer, 'read') / span(base, 'read') - 1) < .05, 'existing stages keep about their pace (cap may trim a little)');
  assert.match(describeStage(extra.at(-1)), /창 앞 1m 27%/);
  assert.match(describeStage(extra.at(-3)), /읽지 못한 영상 1개/);
});

test('the full automatic log ends on its own home and states the window-view outcome', async () => {
  const auto = JSON.parse(readFileSync(new URL('../public/replay/foreon84a-full-auto-v1.json', import.meta.url), 'utf8'));
  validateReplayLog(auto);
  assert.equal(auto.final, 'automatic');
  assert.ok(['photo', 'fallback'].includes(auto.exterior.outcome));
  const ext = auto.stages.filter(s => s.id.startsWith('ext-'));
  assert.ok(ext.length >= 1 && ext.every(s => describeStage(s).length > 10));
  if (auto.exterior.outcome === 'fallback') assert.match(describeStage(ext.at(-1)), /예시 풍경/);
  const home = JSON.parse(readFileSync(new URL('../public/homes/foreon84a-full-auto-v1.json', import.meta.url), 'utf8'));
  assert.equal(home.id, auto.home);
  const index = JSON.parse(readFileSync(new URL('../public/homes/index.json', import.meta.url), 'utf8'));
  assert.ok(!(index.homes ?? index).some(h => h.id === auto.home), 'kept out of the catalogue');
  const text = JSON.stringify(auto);
  for (const word of ['/home', '/mnt', '.env', 'private', 'ssh', 'review.json']) assert.ok(!text.includes(word), word);
});

test('the fixtures stage says when bathtub or shower came from the printed names', () => {
  const stage = {id: 'fixtures', title: '욕실 설비와 현관문', seconds: 3, items: [{}, {}], removed: []};
  assert.doesNotMatch(describeStage(stage), /욕실 이름/);
  assert.match(describeStage({...stage, bathKinds: 'printed-names'}), /욕조·샤워는 도면의 욕실 이름으로/);
});

test('window-view stages say when the search was reused and what the inside check found', () => {
  const search = {id: 'ext-search', title: '같은 단지 영상 찾기', seconds: 0.1, queries: 0, results: 0, chosen: 3, downloaded: 3};
  assert.match(describeStage(search), /검색 0번/);
  assert.match(describeStage({...search, reused: true}), /지난 실행에서 고른 같은 단지 영상 3개/);
  const room = {id: 'ext-room', title: '앞뒤 장면으로 방 읽기', seconds: 300, qwen: 23, living: 6};
  assert.doesNotMatch(describeStage(room), /집 안 창/);
  assert.match(describeStage({...room, viewQwen: 6, inside: false}), /모두 드론·바깥 장면/);
  assert.match(describeStage({...room, viewQwen: 1, inside: true}), /집 안 창 장면을 골랐어요/);
});
