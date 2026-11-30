// Preserve the nominal vertical lens; narrow it only when a wider viewport
// would exceed the horizontal limit. One perspective camera cannot fix both
// angles independently without stretching the image or adding black bars.
// On very wide viewports the vertical angle keeps a floor instead, so the room
// does not turn into a zoomed-in strip; the horizontal angle then exceeds the limit.
export function viewerFov(aspect, vertical = 65, horizontalLimit = 90, verticalFloor = 50) {
  if (!Number.isFinite(aspect) || aspect <= 0) throw new Error('Invalid viewport aspect');
  const capped = 2 * Math.atan(Math.tan(horizontalLimit * Math.PI / 360) / aspect) * 180 / Math.PI;
  return Math.max(Math.min(vertical, verticalFloor), Math.min(vertical, capped));
}

export function horizontalFov(vertical, aspect) {
  return 2 * Math.atan(Math.tan(vertical * Math.PI / 360) * aspect) * 180 / Math.PI;
}
