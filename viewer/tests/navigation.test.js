import test from 'node:test';
import assert from 'node:assert/strict';
import { canOccupy, moveWithCollisions, roomAt } from '../src/navigation.js';

const wall = (from, to, thickness = 0.16) => ({ id: 'wall', from, to, thickness, height: 2.7 });
const house = (walls = [], extra = {}) => ({
  floor: { minX: 0, maxX: 10, minZ: 0, maxZ: 8, y: 0 },
  walls,
  rooms: [],
  ...extra,
});
const near = (actual, expected, tolerance = 1e-5) => {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} should be near ${expected}`);
};

test('stops at a wall with the camera radius and wall thickness included', () => {
  const home = house([wall([5, 0], [5, 8])]);
  const result = moveWithCollisions({ x: 2, z: 4 }, { x: 5, z: 0 }, home);
  near(result.x, 4.7);
  near(result.z, 4);
  assert.equal(canOccupy(result, home), true);
  assert.equal(canOccupy({ x: 4.8, z: 4 }, home), false);
});

test('passes through a real doorway gap, while rejecting a gap narrower than the camera', () => {
  const doorway = house([wall([5, 0], [5, 3.4]), wall([5, 4.6], [5, 8])]);
  const result = moveWithCollisions({ x: 2, z: 4 }, { x: 6, z: 0 }, doorway);
  near(result.x, 8);
  near(result.z, 4);
  const narrowGap = house([wall([5, 0], [5, 3.9]), wall([5, 4.1], [5, 8])]);
  const stopped = moveWithCollisions({ x: 2, z: 4 }, { x: 6, z: 0 }, narrowGap);
  assert.ok(stopped.x < 5);
  assert.equal(canOccupy(stopped, narrowGap), true);
});

test('diagonal movement slides along a wall and can move away afterward', () => {
  const home = house([wall([5, 0], [5, 8])]);
  const result = moveWithCollisions({ x: 4, z: 2 }, { x: 3, z: 3 }, home);
  near(result.x, 4.7);
  near(result.z, 5);
  const away = moveWithCollisions(result, { x: -1, z: 0 }, home);
  near(away.x, 3.7);
});

test('large deltas cannot tunnel across a thin wall', () => {
  const home = house([wall([5, 0], [5, 8], 0.001)]);
  const result = moveWithCollisions({ x: 1, z: 4 }, { x: 10000, z: 0 }, home);
  assert.ok(result.x <= 5 - 0.0005 - 0.22 + 1e-7);
  assert.ok(result.x > 4.77);
  assert.equal(canOccupy(result, home), true);
});

test('floor edges contain the full camera footprint on every side', () => {
  const home = house();
  const corner = moveWithCollisions({ x: 5, z: 4 }, { x: -20, z: 20 }, home);
  near(corner.x, 0.22);
  near(corner.z, 7.78);
  const opposite = moveWithCollisions(corner, { x: 20, z: -20 }, home);
  near(opposite.x, 9.78);
  near(opposite.z, 0.22);
  assert.equal(canOccupy({ x: 0.219, z: 4 }, home), false);
  assert.equal(canOccupy({ x: 0.22, z: 4 }, home), true);
});

test('uncertain excluded areas are impassable and support sliding', () => {
  const home = house([], { exclusions: [{ bounds: [4, 2, 7, 6] }] });
  assert.equal(canOccupy({ x: 5, z: 4 }, home), false);
  const result = moveWithCollisions({ x: 2, z: 3 }, { x: 5, z: 2 }, home);
  near(result.x, 3.78);
  near(result.z, 5);
  assert.equal(canOccupy(result, home), true);
});

test('finite wall ends allow walking around them with circular clearance', () => {
  const home = house([wall([5, 2], [5, 6])]);
  const result = moveWithCollisions({ x: 3, z: 1 }, { x: 4, z: 0 }, home);
  near(result.x, 7);
  assert.equal(canOccupy({ x: 4.75, z: 1.85 }, home), true);
  assert.equal(canOccupy({ x: 4.9, z: 1.85 }, home), false);
});

test('horizontal walls and reversed endpoints have the same collision behavior', () => {
  const home = house([wall([10, 4], [0, 4])]);
  const result = moveWithCollisions({ x: 2, z: 2 }, { x: 3, z: 4 }, home);
  near(result.x, 5);
  near(result.z, 3.7);
});

test('room lookup returns source room objects and null outside known rooms', () => {
  const bedroom = { id: 'bedroom', bounds: [0, 0, 4, 4] };
  const living = { id: 'living', bounds: [4, 0, 10, 8] };
  const home = house([], { rooms: [bedroom, living] });
  assert.equal(roomAt({ x: 2, z: 2 }, home), bedroom);
  assert.equal(roomAt({ x: 8, z: 6 }, home), living);
  assert.equal(roomAt({ x: 2, z: 6 }, home), null);
  assert.equal(roomAt({ x: NaN, z: 2 }, home), null);
});

test('invalid deltas and starting positions do not introduce movement or mutate inputs', () => {
  const home = house();
  const start = Object.freeze({ x: 1, z: 1 });
  assert.deepEqual(moveWithCollisions(start, { x: NaN, z: 0 }, home), start);
  const outside = { x: -1, z: 1 };
  assert.deepEqual(moveWithCollisions(outside, { x: 1, z: 0 }, home), outside);
  assert.equal(canOccupy(start, home, -1), false);
  assert.equal(canOccupy(start, {}), false);
  const moved = moveWithCollisions(start, { x: 1, z: 1 }, home);
  near(moved.x, 2);
  near(moved.z, 2);
});

const concave = () => house([], { floor: { minX: 0, maxX: 10, minZ: 0, maxZ: 8, y: 0,
  footprint: [[0, 0], [3, 0], [3, 5], [7, 5], [7, 0], [10, 0], [10, 8], [0, 8]] } });

test('concave footprint rejects missing exterior and includes circular clearance at notches', () => {
  const home = concave();
  assert.equal(canOccupy({ x: 5, z: 2 }, home), false);
  assert.equal(canOccupy({ x: 2.9, z: 5.1 }, home), false);
  assert.equal(canOccupy({ x: 2.8, z: 5.2 }, home), true);
  assert.equal(canOccupy({ x: 5, z: 5.22 }, home), true);
  assert.equal(canOccupy({ x: 5, z: 5.219 }, home), false);
  home.floor.footprint.reverse();
  assert.equal(canOccupy({ x: 2.8, z: 5.2 }, home), true);
  assert.equal(canOccupy({ x: 5, z: 2 }, home), false);
});

test('footprint sweep stops crossing an exterior notch even with valid endpoints or huge deltas', () => {
  for (const delta of [8, 100000]) {
    const home = concave();
    const result = moveWithCollisions({ x: 1, z: 2 }, { x: delta, z: 0 }, home);
    near(result.x, 2.78, 0.0001);
    assert.equal(canOccupy(result, home), true);
  }
  const zeroRadius = moveWithCollisions({ x: 1, z: 2 }, { x: 100000, z: 0 }, concave(), 0);
  near(zeroRadius.x, 3, 0.0001);
});

test('walking can follow the concave floor around the notch without an artificial wall', () => {
  const home = concave();
  let position = { x: 1.5, z: 2 };
  for (const delta of [{ x: 0, z: 4 }, { x: 7, z: 0 }, { x: 0, z: -4 }]) {
    position = moveWithCollisions(position, delta, home);
    assert.equal(canOccupy(position, home), true);
  }
  near(position.x, 8.5); near(position.z, 2);
});
