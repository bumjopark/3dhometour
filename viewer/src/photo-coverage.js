import { roomAt } from './navigation.js';

const EPSILON = 1e-8;

/** A validated, strictly convex X/Z polygon. Its boundary counts as covered. */
export function pointInConvexHull(position, hull) {
  if (!Number.isFinite(position?.x) || !Number.isFinite(position?.z) || !Array.isArray(hull) || hull.length < 3) return false;
  let sign = 0;
  for (let i = 0; i < hull.length; i++) {
    const a = hull[i], b = hull[(i + 1) % hull.length];
    const cross = (b[0] - a[0]) * (position.z - a[1]) - (b[1] - a[1]) * (position.x - a[0]);
    if (!Number.isFinite(cross)) return false;
    if (Math.abs(cross) <= EPSILON) continue;
    if (sign && Math.sign(cross) !== sign) return false;
    sign = Math.sign(cross);
  }
  return sign !== 0;
}

/** Location permission only: a camera hull does not guarantee observed surfaces or directions. */
export function photoCoverageAt(position, home) {
  const roomId = home ? roomAt(position, home)?.id ?? null : null;
  if (!home?.splat) return { covered: false, roomId, reason: 'no-asset' };
  const coverage = home.splat.coverage;
  if (!coverage) return { covered: home.alignment.status === 'verified', roomId, reason: home.alignment.status === 'verified' ? 'verified-full' : 'missing-coverage' };
  if (!coverage.roomIds.includes(roomId)) return { covered: false, roomId, reason: 'outside-room' };
  if (!pointInConvexHull(position, coverage.cameraHullXZ)) return { covered: false, roomId, reason: 'outside-camera-hull' };
  return { covered: true, roomId, reason: 'inside-room-and-camera-hull' };
}
