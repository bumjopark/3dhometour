/** Data-only helpers for manually modeled furniture; no renderer dependency. */
export function fixtureGroundBounds(fixture) {
  const [x, , z] = fixture.position;
  const [width, , depth] = fixture.size;
  const quarterTurn = Math.round(fixture.rotationY / (Math.PI / 2));
  const [w, d] = Math.abs(quarterTurn % 2) === 1 ? [depth, width] : [width, depth];
  return [x - w / 2, z - d / 2, x + w / 2, z + d / 2];
}

export function validateMeshInterior(home, helpers) {
  const { fail, record, number, text, list, id, vector, bounds, assetUrl, seenIds } = helpers;
  const mesh = home.meshInterior;
  if (mesh === undefined) {
    if (home.obstacles !== undefined) fail('obstacles', 'requires matching meshInterior fixtures.');
    return;
  }
  const path = 'meshInterior';
  record(mesh, path);
  if (home.kind !== 'floorplan') fail(path, 'requires a floorplan.');
  // A learned appearance may reuse the exact fixture collision map. Requiring
  // home-coordinate splats prevents accidentally reapplying the SfM transform.
  if (home.splat != null) {
    const s = home.splat;
    if (s.collisionSource !== 'meshInterior' || s.alignment?.scale !== 1
        || !Array.isArray(s.alignment?.position) || !Array.isArray(s.alignment?.rotation)
        || s.alignment.position.length !== 3 || s.alignment.rotation.length !== 3
        || [...s.alignment.position, ...s.alignment.rotation].some(v => v !== 0)) {
      fail(path, 'splat requires explicit meshInterior collision source and identity home-coordinate alignment.');
    }
  }
  if (mesh.schemaVersion !== 1 || !['manual-approximation','automatic-draft'].includes(mesh.status) || mesh.metricVerified !== false) {
    fail(path, 'requires schemaVersion1, an approximate/draft status and metricVerified:false.');
  }
  text(mesh.description, `${path}.description`, 4000);
  if (mesh.contactOcclusion !== undefined && typeof mesh.contactOcclusion !== 'boolean') fail(`${path}.contactOcclusion`, 'must explicitly be boolean.');
  if (home.sourceVideo !== undefined) {
    record(home.sourceVideo, 'sourceVideo');
    number(home.sourceVideo.initialTimeSeconds, 'sourceVideo.initialTimeSeconds', 0, 86400);
    if (home.sourceVideo.notes !== undefined) text(home.sourceVideo.notes, 'sourceVideo.notes', 2000);
  }
  assetUrl(mesh.evidenceUrl, `${path}.evidenceUrl`);
  list(mesh.roomIds, `${path}.roomIds`, 1, home.rooms.length);
  const roomIds = new Set();
  mesh.roomIds.forEach((roomId, i) => {
    id(roomId, `${path}.roomIds[${i}]`, roomIds);
    if (!home.rooms.some(room => room.id === roomId)) fail(`${path}.roomIds`, 'must name an existing room.');
  });
  const material = (value, field) => {
    record(value, field);
    if (typeof value.color !== 'string' || !/^#[0-9a-fA-F]{6}$/u.test(value.color)) fail(`${field}.color`, 'requires six-digit hexadecimal color.');
    number(value.roughness, `${field}.roughness`, 0, 1);
    number(value.metalness, `${field}.metalness`, 0, 1);
    if (value.textureUrl !== undefined) assetUrl(value.textureUrl, `${field}.textureUrl`);
    if (value.textureRepeat !== undefined) vector(value.textureRepeat, `${field}.textureRepeat`, 2, 0.01, 100);
    if (value.textureMeters !== undefined) number(value.textureMeters, `${field}.textureMeters`, 0.01, 20);
  };
  record(mesh.surfaces, `${path}.surfaces`);
  material(mesh.surfaces.floor, `${path}.surfaces.floor`);
  material(mesh.surfaces.wall, `${path}.surfaces.wall`);
  if (mesh.surfaces.roomFloors !== undefined) {
    list(mesh.surfaces.roomFloors, `${path}.surfaces.roomFloors`, 0, home.rooms.length);
    const floors = new Set();
    mesh.surfaces.roomFloors.forEach((finish, i) => {
      const field = `${path}.surfaces.roomFloors[${i}]`;
      record(finish, field); id(finish.roomId, `${field}.roomId`, floors);
      if (!roomIds.has(finish.roomId)) fail(field, 'must belong to a modeled room.');
      material(finish, field);
      if (finish.pattern !== 'tile') fail(field, 'only explicit tile pattern is supported.');
      number(finish.tileSize, `${field}.tileSize`, 0.05, 5);
    });
  }
  list(mesh.fixtures, `${path}.fixtures`, 1, 200);
  const types = ['base-cabinet', 'wall-cabinet', 'countertop', 'sink', 'cooktop', 'hood', 'window',
    'backsplash', 'island', 'tall-cabinet', 'tall-niche', 'wall-panel', 'door-frame', 'ceiling-light',
    'living-window', 'living-ceiling-panel', 'living-intercom', 'living-tray-ceiling', 'appliance', 'photo-panel'];
  const colliding = new Map();
  mesh.fixtures.forEach((fixture, i) => {
    const field = `${path}.fixtures[${i}]`;
    record(fixture, field);
    id(fixture.id, `${field}.id`, seenIds);
    if (!types.includes(fixture.type)) fail(`${field}.type`, 'unsupported modeled fixture type.');
    vector(fixture.position, `${field}.position`, 3, -1000, 1000);
    vector(fixture.size, `${field}.size`, 3, 0.005, 20);
    number(fixture.rotationY, `${field}.rotationY`, -Math.PI * 200, Math.PI * 200);
    const turns = fixture.rotationY / (Math.PI / 2);
    if (Math.abs(turns - Math.round(turns)) > 1e-8) fail(`${field}.rotationY`, 'requires quarter turns so collider and rendered footprint agree.');
    bounds(fixtureGroundBounds(fixture), `${field}.footprint`, home.floor);
    if (fixture.position[1] - fixture.size[1] / 2 < home.floor.y - 1e-8) fail(`${field}.position`, 'extends below the modeled floor.');
    if (fixture.position[1] + fixture.size[1] / 2 > home.floor.y + 10) fail(`${field}.position`, 'extends above modeled height bounds.');
    if (typeof fixture.collision !== 'boolean') fail(`${field}.collision`, 'must explicitly be a boolean.');
    if (!['low', 'medium'].includes(fixture.confidence)) fail(`${field}.confidence`, 'must be low or medium for approximate modeling.');
    text(fixture.evidence, `${field}.evidence`, 2000);
    material(fixture.material, `${field}.material`);
    if (fixture.label !== undefined) text(fixture.label, `${field}.label`, 160);
    if (fixture.type === 'photo-panel' && (fixture.material.textureUrl === undefined || fixture.size[2] > 0.02 || fixture.collision)) {
      fail(field, 'photo-panel requires a projected textureUrl, at most 2 cm thickness and no collision.');
    }
    if (fixture.panels !== undefined && (!Number.isInteger(fixture.panels) || fixture.panels < 1 || fixture.panels > 40)) fail(`${field}.panels`, 'must be an integer from 1 to 40.');
    if (fixture.type === 'tall-niche') {
      if (fixture.panels !== 2) fail(`${field}.panels`, 'this explicit niche variant requires two estimated bays.');
      number(fixture.panelThickness, `${field}.panelThickness`, 0.01, Math.min(0.2, fixture.size[0] / 6, fixture.size[2] / 3));
      number(fixture.headerHeight, `${field}.headerHeight`, 0.05, Math.min(1, fixture.size[1] / 2));
    }
    if (fixture.collision) colliding.set(fixture.id, fixtureGroundBounds(fixture));
  });
  list(home.obstacles, 'obstacles', colliding.size, colliding.size);
  const used = new Set();
  for (const obstacle of home.obstacles) {
    const expected = colliding.get(obstacle.fixtureId);
    if (!expected || used.has(obstacle.fixtureId)) fail('obstacles', 'must map one-to-one to every collision-enabled fixture.');
    if (obstacle.bounds.some((value, i) => Math.abs(value - expected[i]) > 1e-7)) fail('obstacles', 'bounds differ from the matching rendered fixture.');
    used.add(obstacle.fixtureId);
  }
}
