import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { validateHome } from '../src/validate-home.js';
import { canOccupy, moveWithCollisions, roomAt } from '../src/navigation.js';

const load = (relative) => JSON.parse(readFileSync(new URL(relative, import.meta.url), 'utf8'));
const home = load('../public/homes/suwon84aot-traced-v1.json');
const traceBytes = readFileSync(new URL('../../data/research/suwon84aot-manual-trace-v1.json', import.meta.url));
const trace = JSON.parse(traceBytes);
const pixel = ([x, z]) => ({ x: (x - 48) * home.scaleEstimation.metersPerPixel, z: (z - 102) * home.scaleEstimation.metersPerPixel });
const close = (a, b, tolerance = 1e-6) => Math.hypot(a.x - b.x, a.z - b.z) <= tolerance;

test('actual-source model preserves provenance and explicitly unverified scale and appearance', () => {
  assert.equal(validateHome(home), home);
  assert.equal(home.kind, 'floorplan'); assert.equal(home.alignment.status, 'unverified'); assert.equal(home.splat, null);
  assert.equal(home.scaleEstimation.status, 'estimated'); assert.equal(home.scaleEstimation.confidence, 'low');
  assert.equal(home.traceProvenance.sha256, createHash('sha256').update(traceBytes).digest('hex'));
  assert.equal(home.floor.footprint.length, 8);
  assert.match(home.description, /실사 복원 완성본이 아닙니다/u);
  assert.equal(trace.scaleReference.approximateMeters, 5.2);
});

test('each documented doorway or open passage can be crossed with a circular camera', () => {
  for (const opening of home.openings) {
    const center = { x: (opening.from[0] + opening.to[0]) / 2, z: (opening.from[1] + opening.to[1]) / 2 };
    const vertical = opening.from[0] === opening.to[0];
    const direction = vertical ? { x: 0.43, z: 0 } : { x: 0, z: 0.43 };
    const start = { x: center.x - direction.x, z: center.z - direction.z };
    const end = { x: center.x + direction.x, z: center.z + direction.z };
    assert.ok(canOccupy(start, home), `${opening.id} starting side`);
    assert.ok(canOccupy(end, home), `${opening.id} ending side`);
    assert.deepEqual([roomAt(start, home)?.id, roomAt(end, home)?.id].sort(), [...opening.connects].sort(), `${opening.id} joins the documented spaces`);
    assert.ok(close(moveWithCollisions(start, { x: direction.x * 2, z: direction.z * 2 }, home), end), opening.id);
    assert.ok(close(moveWithCollisions(end, { x: -direction.x * 2, z: -direction.z * 2 }, home), start), `${opening.id} reverse`);
  }
});

test('option removes the shared bedroom partition but preserves the living-room divider', () => {
  const start = pixel([75, 315]), end = pixel([185, 315]);
  assert.ok(close(moveWithCollisions(start, { x: end.x - start.x, z: 0 }, home), end));
  const blocked = moveWithCollisions(end, { x: 4, z: 0 }, home);
  assert.ok(blocked.x < pixel([205, 315]).x);
  assert.ok(canOccupy(blocked, home));
});

test('all six room spawns are physically connected by BFS over the navigable 10cm grid', () => {
  const step = 0.1, width = Math.floor(home.floor.maxX / step) + 1, height = Math.floor(home.floor.maxZ / step) + 1;
  const valid = new Uint8Array(width * height), visited = new Uint8Array(width * height);
  const point = (index) => ({ x: (index % width) * step, z: Math.floor(index / width) * step });
  for (let i = 0; i < valid.length; i++) valid[i] = Number(canOccupy(point(i), home));
  const seed = Math.round(home.start.z / step) * width + Math.round(home.start.x / step);
  assert.ok(valid[seed]);
  const queue = [seed]; visited[seed] = 1;
  for (let head = 0; head < queue.length; head++) {
    const current = queue[head], a = point(current);
    for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const x = current % width + dx, z = Math.floor(current / width) + dz;
      if (x < 0 || x >= width || z < 0 || z >= height) continue;
      const next = z * width + x;
      if (!valid[next] || visited[next]) continue;
      const b = point(next);
      if (!close(moveWithCollisions(a, { x: b.x - a.x, z: b.z - a.z }, home), b)) continue;
      visited[next] = 1; queue.push(next);
    }
  }
  for (const room of home.rooms) {
    const index = Math.round(room.spawn[1] / step) * width + Math.round(room.spawn[0] / step);
    assert.ok(visited[index], `unreachable: ${room.id}`);
    assert.ok(close(moveWithCollisions(point(index), { x: room.spawn[0] - point(index).x, z: room.spawn[1] - point(index).z }, home), { x: room.spawn[0], z: room.spawn[1] }));
  }
  for (const exclusion of home.exclusions) {
    assert.equal(canOccupy({ x: (exclusion.bounds[0] + exclusion.bounds[2]) / 2, z: (exclusion.bounds[1] + exclusion.bounds[3]) / 2 }, home), false);
  }
  assert.ok(queue.length > 3000, 'substantial floor area connected, not only matching teleport points');
});

test('stepped exterior remains empty and blocks movement even without exterior wall meshes', () => {
  const polygonOnly = { ...home, walls: [], exclusions: [] };
  const outside = pixel([150, 140]), inside = pixel([248, 140]);
  assert.equal(canOccupy(outside, polygonOnly), false);
  const result = moveWithCollisions(inside, { x: outside.x - inside.x, z: 0 }, polygonOnly);
  assert.ok(result.x >= pixel([201, 140]).x + 0.22 - 1e-6);
  assert.ok(canOccupy(result, polygonOnly));
});

test('loader rejects self-intersecting polygons, outside regions, false scale references and blocked openings', () => {
  let invalid = structuredClone(home);
  invalid.floor.footprint = [[0,0],[13.325,0],[13.325,9.56944444],[2,9.56944444],[2,2],[10,2],[10,8],[0,8]];
  assert.throws(() => validateHome(invalid), /simple polygon/u);
  invalid = structuredClone(home); invalid.rooms[0].bounds = [1, 1, 3, 3];
  assert.throws(() => validateHome(invalid), /footprint/u);
  invalid = structuredClone(home); invalid.scaleEstimation.referencePixels = 100;
  assert.throws(() => validateHome(invalid), /references must agree/u);
  invalid = structuredClone(home); invalid.openings[0].from = [0, 0]; invalid.openings[0].to = [1, 0];
  assert.throws(() => validateHome(invalid), /midpoint must be passable/u);
  invalid = structuredClone(home); invalid.exclusions[0].label = '<script>';
  assert.throws(() => validateHome(invalid), /plain display text/u);
});
