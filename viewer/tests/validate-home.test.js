import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { validateHome } from '../src/validate-home.js';

const demo = JSON.parse(readFileSync(new URL('../public/homes/demo.json', import.meta.url), 'utf8'));
const sample = () => structuredClone(demo);
const realSample = () => ({
  ...sample(),
  id: 'sample-real',
  kind: 'floorplan',
  sources: { video: 'private-recording.mp4', floorplan: 'owner-supplied-plan.pdf' },
  alignment: { status: 'verified', notes: 'Manually checked scale and three room correspondences.' },
  splat: {
    url: '/homes/sample-real/scene.ply',
    provenance: 'Training export from supplied video, with missing rooms documented.',
    alignment: { scale: 1.4, position: [0, 0, 0], rotation: [-Math.PI / 2, 0, 0] },
  },
});
const rejects = (mutate, expected) => {
  const home = sample();
  mutate(home);
  assert.throws(() => validateHome(home), expected);
};

test('area scale is explicit and cannot pretend to have a measured length',()=>{
  const h=sample();h.scaleEstimation={status:'estimated',confidence:'low',method:'exclusive-area',exclusiveAreaM2:84.9,metersPerPixel:.02,referenceLengthMeters:null,referencePixels:null,evidence:'Area-based estimate, not measured dimensions.',assumptions:['Estimated from exclusive area.']};
  assert.equal(validateHome(h),h);
  h.scaleEstimation.referenceLengthMeters=2;h.scaleEstimation.referencePixels=100;
  assert.throws(()=>validateHome(h),/cannot claim a measured length/);
});

test('current demo validates without changing data or object identity', () => {
  const home = sample();
  const before = structuredClone(home);
  assert.equal(validateHome(home), home);
  assert.deepEqual(home, before);
});

test('a partial ceiling leaves the floor and navigation geometry unchanged', () => {
  const home = sample(), before = structuredClone(home);
  const {minX:x0,maxX:x1,minZ:z0,maxZ:z1} = home.floor;
  home.floor.ceilingFootprint = [[x0,z0],[x1,z0],[x1,(z0+z1)/2],[x0,(z0+z1)/2]];
  assert.equal(validateHome(home), home);
  assert.deepEqual(home.walls, before.walls);
  assert.deepEqual(home.rooms, before.rooms);
  home.floor.ceilingFootprint[0][0] = home.floor.ceilingFootprint[3][0] = x0-1;
  assert.throws(() => validateHome(home), /ceilingFootprint/);
});

test('a ceiling cannot bridge a concave missing floor area', () => {
  const home = sample(), {minX:x0,maxX:x1,minZ:z0,maxZ:z1} = home.floor;
  const xm=(x0+x1)/2, zm=(z0+z1)/2;
  home.floor.footprint = [[x0,z0],[x1,z0],[x1,zm],[xm,zm],[xm,z1],[x0,z1]];
  home.floor.ceilingFootprint = [[x0,z0],[x1,z0],[x1,z1],[x0,z1]];
  assert.throws(() => validateHome(home), /ceilingFootprint/);
});

test('a floorplan with verified video appearance and an explicit transform validates', () => {
  const home = realSample();
  home.rooms.forEach((room) => { room.evidence = 'floorplan'; });
  assert.equal(validateHome(home), home);
  delete home.splat;
  home.alignment.status = 'unverified';
  assert.equal(validateHome(home), home);
});

test('malformed data, missing fields, invalid schema and unsupported units fail descriptively', () => {
  for (const value of [null, [], false, 'house']) assert.throws(() => validateHome(value), /home must be an object/u);
  rejects((home) => { home.schemaVersion = 2; }, /schemaVersion/u);
  rejects((home) => { home.units = 'feet'; }, /units/u);
  rejects((home) => { home.kind = 'splat'; }, /kind/u);
  rejects((home) => { delete home.start.yaw; }, /start.yaw/u);
  rejects((home) => { delete home.sources; }, /sources/u);
  rejects((home) => { home.rooms = []; }, /rooms/u);
  rejects((home) => { home.walls = []; }, /walls/u);
});

test('non-finite numbers and unsafe dimensions are rejected', () => {
  rejects((home) => { home.floor.maxX = Infinity; }, /floor.maxX/u);
  rejects((home) => { home.floor.maxX = 900; }, /floor width/u);
  rejects((home) => { home.floor.maxZ = home.floor.minZ; }, /floor depth/u);
  rejects((home) => { home.eyeHeight = 0.4; }, /eyeHeight/u);
  rejects((home) => { home.start.yaw = NaN; }, /start.yaw/u);
  rejects((home) => { home.walls[0].height = 99; }, /height/u);
  rejects((home) => { home.walls[0].thickness = 0; }, /thickness/u);
});

test('wall geometry must be axis-aligned, nonzero and inside the floor', () => {
  rejects((home) => { home.walls[0].to = [7, 2]; }, /axis-aligned/u);
  rejects((home) => { home.walls[0].to = [0, 0]; }, /axis-aligned/u);
  rejects((home) => { home.walls[0].from = [-1, 0]; }, /floor bounds/u);
  rejects((home) => { home.walls[0].from = [0]; }, /walls\[0\].from/u);
});

test('room bounds, excluded regions and identifier uniqueness are enforced', () => {
  rejects((home) => { home.rooms[0].bounds = [0, 0, 11, 8]; }, /floor bounds/u);
  rejects((home) => { home.exclusions[0].bounds = [2, 2, 1, 1]; }, /positive dimensions/u);
  rejects((home) => { home.rooms[1].id = home.rooms[0].id; }, /duplicates id/u);
  rejects((home) => { home.walls[0].id = home.rooms[0].id; }, /duplicates id/u);
  rejects((home) => { home.id = '../outside'; }, /identifier/u);
});

test('camera start and every room teleport must be clear of geometry', () => {
  rejects((home) => { home.start.x = 6; home.start.z = 4; }, /start collides/u);
  rejects((home) => { home.start.x = 0.1; }, /start collides/u);
  rejects((home) => { home.start = { x: 1, z: 1, yaw: 0 }; }, /start collides/u);
  rejects((home) => { home.rooms[0].spawn = [6, 4]; }, /rooms\[0\].spawn collides/u);
  rejects((home) => { home.rooms[0].spawn = [8, 6]; }, /inside its room/u);
  rejects((home) => { home.rooms[1].spawn = [1, 1]; }, /rooms\[1\].spawn collides/u);
});

test('display metadata cannot contain HTML, control characters or unbounded text', () => {
  rejects((home) => { home.title = '<img src=x onerror=alert(1)>'; }, /plain display text/u);
  rejects((home) => { home.sources.video = '<script>bad()</script>'; }, /sources.video/u);
  rejects((home) => { home.uncertainties = ['bad\u0000text']; }, /control characters/u);
  rejects((home) => { home.description = 'x'.repeat(4001); }, /4000 characters/u);
  rejects((home) => { home.rooms[0].color = 'red; background: url(x)'; }, /hexadecimal/u);
});

test('splat loading requires a real floorplan and verified alignment', () => {
  const synthetic = sample();
  synthetic.splat = realSample().splat;
  assert.throws(() => validateHome(synthetic), /requires kind floorplan/u);
  const unverified = realSample();
  unverified.alignment.status = 'unverified';
  assert.throws(() => validateHome(unverified), /must be verified/u);
  const noTransform = realSample();
  delete noTransform.splat.alignment;
  assert.throws(() => validateHome(noTransform), /splat.alignment/u);
});

test('splat URLs reject external origins, traversal and ambiguous encodings', () => {
  for (const url of [
    'https://example.com/scene.ply', '//example.com/scene.ply', 'data:application/octet-stream,x',
    'javascript:alert(1)', '../secret.ply', '/homes/../../secret.ply', '/homes/%2e%2e/secret.ply',
    '/%2f%2fevil.com/scene.ply', '\\example.com\\scene.ply', '/homes/scene.ply?url=https://evil.com',
    ' /homes/scene.ply', '/homes//scene.ply', '/',
  ]) {
    const home = realSample();
    home.splat.url = url;
    assert.throws(() => validateHome(home), /splat.url/u, `Must reject ${url}`);
  }
  for (const url of ['/homes/a/scene.ply', 'homes/a/scene.splat', './homes/a/scene.spz']) {
    const home = realSample();
    home.splat.url = url;
    assert.equal(validateHome(home), home);
  }
});

test('splat transforms and provenance are explicit and finite', () => {
  for (const mutate of [
    (home) => { home.splat.alignment.scale = 0; },
    (home) => { home.splat.alignment.position = [0, 0, Infinity]; },
    (home) => { home.splat.alignment.rotation = [0, NaN, 0]; },
    (home) => { home.splat.provenance = ''; },
  ]) {
    const home = realSample();
    mutate(home);
    assert.throws(() => validateHome(home), /splat\./u);
  }
});

test('measured costs accept null values and reject negative or nonnumeric amounts', () => {
  rejects((home) => { home.metrics.gpuSeconds = -1; }, /metrics.gpuSeconds/u);
  rejects((home) => { home.metrics.costAmount = '10'; }, /metrics.costAmount/u);
  rejects((home) => { home.metrics.currency = 'dollars'; }, /metrics.currency/u);
  const home = sample();
  home.metrics = { gpuSeconds: 3600, manualMinutes: 24, costAmount: 12, currency: 'USD' };
  assert.equal(validateHome(home), home);
});
