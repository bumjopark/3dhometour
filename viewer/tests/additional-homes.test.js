import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { validateHome } from '../src/validate-home.js';
import { canOccupy, moveWithCollisions, roomAt } from '../src/navigation.js';

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const close = (a, b) => Math.hypot(a.x - b.x, a.z - b.z) <= 1e-6;
const rootFile = (path) => new URL(`../../${path}`, import.meta.url);

for (const id of ['pyeongchon84b', 'suwon84a']) {
  const load = () => JSON.parse(readFileSync(new URL(`../public/homes/${id}-traced-v1.json`, import.meta.url), 'utf8'));

  test(`${id}: real-source structure keeps uncertainty and original trace hashes`, () => {
    const home = load(), before = structuredClone(home);
    assert.equal(validateHome(home), home);
    assert.deepEqual(home, before, 'validation must not mutate the artifact');
    assert.equal(home.kind, 'floorplan');
    assert.equal(home.splat, null);
    assert.equal(home.alignment.status, 'unverified');
    assert.equal(home.scaleEstimation.status, 'estimated');
    assert.equal(home.scaleEstimation.confidence, 'low');
    assert.match(home.traceProvenance.path, /^data\/research\/[a-z0-9-]+\.json$/u);
    const traceBytes = readFileSync(rootFile(home.traceProvenance.path));
    const trace = JSON.parse(traceBytes);
    assert.equal(home.traceProvenance.sha256, sha256(traceBytes));
    assert.equal(home.traceProvenance.sourcePlanSha256, sha256(readFileSync(rootFile(trace.sourcePlan))));
    assert.ok(home.uncertainties.length > 0);
    assert.match(home.description, /실사 복원 완성본이 아닙니다/u);
  });

  test(`${id}: every documented opening joins its rooms in both walking directions`, () => {
    const home = load();
    assert.ok(home.openings.length > 0);
    for (const opening of home.openings) {
      const center = { x: (opening.from[0] + opening.to[0]) / 2, z: (opening.from[1] + opening.to[1]) / 2 };
      const vertical = opening.from[0] === opening.to[0];
      const offset = vertical ? { x: 0.43, z: 0 } : { x: 0, z: 0.43 };
      const start = { x: center.x - offset.x, z: center.z - offset.z };
      const end = { x: center.x + offset.x, z: center.z + offset.z };
      assert.ok(canOccupy(start, home), `${opening.id}: start side blocked`);
      assert.ok(canOccupy(end, home), `${opening.id}: end side blocked`);
      assert.deepEqual([roomAt(start, home)?.id, roomAt(end, home)?.id].sort(), [...opening.connects].sort(), `${opening.id}: room adjacency`);
      assert.ok(close(moveWithCollisions(start, { x: end.x - start.x, z: end.z - start.z }, home), end), `${opening.id}: forward`);
      assert.ok(close(moveWithCollisions(end, { x: start.x - end.x, z: start.z - end.z }, home), start), `${opening.id}: reverse`);
    }
  });

  test(`${id}: all room spawns are reachable by physical movement from the starting point`, () => {
    const home = load(), step = 0.1;
    const width = Math.floor((home.floor.maxX - home.floor.minX) / step) + 1;
    const height = Math.floor((home.floor.maxZ - home.floor.minZ) / step) + 1;
    const valid = new Uint8Array(width * height), visited = new Uint8Array(width * height);
    const point = (index) => ({ x: home.floor.minX + (index % width) * step, z: home.floor.minZ + Math.floor(index / width) * step });
    const indexAt = ({ x, z }) => Math.round((z - home.floor.minZ) / step) * width + Math.round((x - home.floor.minX) / step);
    for (let i = 0; i < valid.length; i++) valid[i] = Number(canOccupy(point(i), home));
    const seed = indexAt(home.start);
    assert.ok(valid[seed], 'start grid point must be navigable');
    assert.ok(close(moveWithCollisions(home.start, { x: point(seed).x - home.start.x, z: point(seed).z - home.start.z }, home), point(seed)));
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
      const target = { x: room.spawn[0], z: room.spawn[1] }, index = indexAt(target), a = point(index);
      assert.ok(visited[index], `${room.id}: spawn is disconnected from the starting room`);
      assert.ok(close(moveWithCollisions(a, { x: target.x - a.x, z: target.z - a.z }, home), target), `${room.id}: final movement to spawn`);
    }
    for (const exclusion of home.exclusions) {
      assert.equal(canOccupy({ x: (exclusion.bounds[0] + exclusion.bounds[2]) / 2, z: (exclusion.bounds[1] + exclusion.bounds[3]) / 2 }, home), false, exclusion.id);
    }
  });
}
