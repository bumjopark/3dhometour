/** Ground-plane navigation, in metres. No renderer or browser APIs are required. */
import { furnishingObstacles } from './furnishing-catalog.js';
const EPSILON = 1e-8;

const finite = (value) => Number.isFinite(value);
const validPosition = (position) => position && finite(position.x) && finite(position.z);
const validRadius = (radius) => finite(radius) && radius >= 0;

function floorBounds(home) {
  const floor = home?.floor;
  if (!floor || ![floor.minX, floor.maxX, floor.minZ, floor.maxZ].every(finite)) return null;
  if (floor.minX >= floor.maxX || floor.minZ >= floor.maxZ) return null;
  return [floor.minX, floor.minZ, floor.maxX, floor.maxZ];
}

function solidBounds(home) {
  const bounds = [];
  for (const wall of home.walls ?? []) {
    const [x1, z1] = wall.from;
    const [x2, z2] = wall.to;
    const half = wall.thickness / 2;
    // Walls describe centre lines; their rectangular ends stop at the given endpoints.
    bounds.push(Math.abs(x1 - x2) < EPSILON
      ? [x1 - half, Math.min(z1, z2), x1 + half, Math.max(z1, z2)]
      : [Math.min(x1, x2), z1 - half, Math.max(x1, x2), z1 + half]);
  }
  for (const exclusion of home.exclusions ?? []) bounds.push(exclusion.bounds);
  // Explicit furniture footprints are rendered from the matching mesh fixture.
  // They share the same swept-circle collision path as walls and restricted areas.
  for (const obstacle of home.obstacles ?? []) bounds.push(obstacle.bounds);
  bounds.push(...furnishingObstacles(home));
  return bounds;
}

function pointRectangleDistanceSquared(point, bounds) {
  const dx = Math.max(bounds[0] - point.x, 0, point.x - bounds[2]);
  const dz = Math.max(bounds[1] - point.z, 0, point.z - bounds[3]);
  return dx * dx + dz * dz;
}

function insideRectangle(point, bounds) {
  return point.x > bounds[0] + EPSILON && point.x < bounds[2] - EPSILON
    && point.z > bounds[1] + EPSILON && point.z < bounds[3] - EPSILON;
}

function containedByFloor(point, floor, radius) {
  return point.x >= floor[0] + radius - EPSILON
    && point.z >= floor[1] + radius - EPSILON
    && point.x <= floor[2] - radius + EPSILON
    && point.z <= floor[3] - radius + EPSILON;
}

/** Includes the boundary; footprint polygons must be simple, as checked by the loader. */
export function pointInFootprint(point, footprint) {
  if (!footprint) return true;
  let inside = false;
  for (let i = 0, j = footprint.length - 1; i < footprint.length; j = i++) {
    const a = { x: footprint[j][0], z: footprint[j][1] };
    const b = { x: footprint[i][0], z: footprint[i][1] };
    if (pointSegmentDistanceSquared(point.x, point.z, a, b) <= EPSILON ** 2) return true;
    if ((a.z > point.z) !== (b.z > point.z)
      && point.x < (b.x - a.x) * (point.z - a.z) / (b.z - a.z) + a.x) inside = !inside;
  }
  return inside;
}

function footprintEdges(footprint) {
  return (footprint ?? []).map((a, i) => {
    const b = footprint[(i + 1) % footprint.length];
    return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
  });
}

function insideFootprint(point, footprint, edges, radius) {
  return pointInFootprint(point, footprint)
    && edges.every((edge) => pointRectangleDistanceSquared(point, edge) >= Math.max(0, radius - EPSILON) ** 2);
}

function overlaps(point, bounds, radius) {
  return insideRectangle(point, bounds)
    || pointRectangleDistanceSquared(point, bounds) < Math.max(0, radius - EPSILON) ** 2;
}

/** True if the circular camera footprint fits within the floor and outside all solids. */
export function canOccupy(position, home, radius = 0.22) {
  const floor = floorBounds(home);
  if (!validPosition(position) || !validRadius(radius) || !floor) return false;
  return containedByFloor(position, floor, radius)
    && insideFootprint(position, home.floor.footprint, footprintEdges(home.floor.footprint), radius)
    && solidBounds(home).every((bounds) => !overlaps(position, bounds, radius));
}

function segmentIntersectsRectangle(start, end, bounds) {
  let enter = 0;
  let leave = 1;
  for (const [origin, delta, low, high] of [
    [start.x, end.x - start.x, bounds[0], bounds[2]],
    [start.z, end.z - start.z, bounds[1], bounds[3]],
  ]) {
    if (Math.abs(delta) < Number.EPSILON) {
      if (origin < low || origin > high) return false;
      continue;
    }
    const a = (low - origin) / delta;
    const b = (high - origin) / delta;
    enter = Math.max(enter, Math.min(a, b));
    leave = Math.min(leave, Math.max(a, b));
    if (enter > leave) return false;
  }
  return true;
}

function pointSegmentDistanceSquared(x, z, start, end) {
  const dx = end.x - start.x;
  const dz = end.z - start.z;
  const lengthSquared = dx * dx + dz * dz;
  const fraction = lengthSquared === 0 ? 0
    : Math.max(0, Math.min(1, ((x - start.x) * dx + (z - start.z) * dz) / lengthSquared));
  return (x - start.x - fraction * dx) ** 2 + (z - start.z - fraction * dz) ** 2;
}

function segmentRectangleDistanceSquared(start, end, bounds) {
  if (segmentIntersectsRectangle(start, end, bounds)) return 0;
  return Math.min(
    pointRectangleDistanceSquared(start, bounds),
    pointRectangleDistanceSquared(end, bounds),
    pointSegmentDistanceSquared(bounds[0], bounds[1], start, end),
    pointSegmentDistanceSquared(bounds[0], bounds[3], start, end),
    pointSegmentDistanceSquared(bounds[2], bounds[1], start, end),
    pointSegmentDistanceSquared(bounds[2], bounds[3], start, end),
  );
}

function clearPath(start, end, floor, solids, radius, footprint, edges) {
  if (!containedByFloor(end, floor, radius)) return false;
  if (!insideFootprint(end, footprint, edges, radius)) return false;
  // A concave floor can have valid endpoints with an outside gap between them.
  // Test the entire swept circle against every footprint edge, including at the substep cap.
  if (radius > 0 && edges.some((edge) => segmentRectangleDistanceSquared(start, end, edge)
    < Math.max(0, radius - EPSILON) ** 2)) return false;
  if (radius === 0 && footprint) {
    const fractions = [0, 1];
    for (const edge of edges) {
      const vertical = edge[0] === edge[2];
      const delta = vertical ? end.x - start.x : end.z - start.z;
      if (Math.abs(delta) < EPSILON) continue;
      const t = ((vertical ? edge[0] : edge[1]) - (vertical ? start.x : start.z)) / delta;
      if (t > 0 && t < 1) fractions.push(t);
    }
    fractions.sort((a, b) => a - b);
    for (let i = 1; i < fractions.length; i++) {
      const t = (fractions[i - 1] + fractions[i]) / 2;
      if (!pointInFootprint({ x: start.x + (end.x - start.x) * t, z: start.z + (end.z - start.z) * t }, footprint)) return false;
    }
  }
  return solids.every((bounds) => {
    if (radius === 0) {
      // Shrinking by the tolerance permits sliding exactly along a solid boundary.
      const interior = [bounds[0] + EPSILON, bounds[1] + EPSILON,
        bounds[2] - EPSILON, bounds[3] - EPSILON];
      return !segmentIntersectsRectangle(start, end, interior);
    }
    return segmentRectangleDistanceSquared(start, end, bounds)
      >= Math.max(0, radius - EPSILON) ** 2;
  });
}

function moveAxis(start, amount, axis, floor, solids, radius, footprint, edges) {
  if (amount === 0) return start;
  const end = { ...start, [axis]: start[axis] + amount };
  if (clearPath(start, end, floor, solids, radius, footprint, edges)) return end;
  let low = 0;
  let high = 1;
  // Keep the last proven-clear point, approaching the surface without penetrating it.
  for (let i = 0; i < 20; i += 1) {
    const middle = (low + high) / 2;
    const candidate = { ...start, [axis]: start[axis] + amount * middle };
    if (clearPath(start, candidate, floor, solids, radius, footprint, edges)) low = middle;
    else high = middle;
  }
  return { ...start, [axis]: start[axis] + amount * low };
}

/**
 * Apply a ground-plane delta and slide along solid surfaces. Substeps keep sliding
 * stable; swept-circle checks also prevent tunnelling between the sampled points.
 * An invalid starting position or delta produces no movement.
 */
export function moveWithCollisions(position, delta, home, radius = 0.22) {
  let current = { x: position?.x, z: position?.z };
  if (!validPosition(delta) || !canOccupy(current, home, radius)) return current;
  const distance = Math.hypot(delta.x, delta.z);
  if (distance === 0) return current;
  const floor = floorBounds(home);
  const solids = solidBounds(home);
  const footprint = home.floor.footprint, edges = footprintEdges(footprint);
  const stepLength = Math.max(0.01, Math.min(0.08, radius / 2 || 0.04));
  // Swept tests preserve collision safety even when a pathological delta hits the cap.
  const steps = Math.min(4096, Math.ceil(distance / stepLength));
  const stepX = delta.x / steps;
  const stepZ = delta.z / steps;
  for (let i = 0; i < steps; i += 1) {
    const next = { x: current.x + stepX, z: current.z + stepZ };
    if (clearPath(current, next, floor, solids, radius, footprint, edges)) current = next;
    else {
      current = moveAxis(current, stepX, 'x', floor, solids, radius, footprint, edges);
      current = moveAxis(current, stepZ, 'z', floor, solids, radius, footprint, edges);
    }
  }
  return current;
}

/** Returns the first room whose inclusive bounds contain the point, or null. */
export function roomAt(position, home) {
  if (!validPosition(position)) return null;
  return (home?.rooms ?? []).find((room) => {
    const [minX, minZ, maxX, maxZ] = room.bounds;
    return position.x >= minX - EPSILON && position.x <= maxX + EPSILON
      && position.z >= minZ - EPSILON && position.z <= maxZ + EPSILON;
  }) ?? null;
}
