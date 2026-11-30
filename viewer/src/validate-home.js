import { canOccupy, pointInFootprint } from './navigation.js';
import { photoCoverageAt } from './photo-coverage.js';
import { validateMeshInterior } from './mesh-interior-spec.js';
import { validateRoomVideos } from './room-video.js';
import { validateFurnishings } from './validate-furnishings.js';

const EPSILON = 1e-8;
const CAMERA_RADIUS = 0.22;
const ANGLE_LIMIT = Math.PI * 200;

function fail(path, message) {
  throw new Error(`Invalid home data: ${path} ${message}`);
}

function record(value, path) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) fail(path, 'must be an object.');
}

function number(value, path, min, max) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max) {
    fail(path, `must be a finite number between ${min} and ${max}.`);
  }
}

function text(value, path, max = 2000, allowEmpty = false) {
  if (typeof value !== 'string' || value.length > max || (!allowEmpty && !value.trim())) {
    fail(path, `must be ${allowEmpty ? '' : 'nonempty '}text of at most ${max} characters.`);
  }
  if (/[<>\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(value)) {
    fail(path, 'must contain plain display text, without HTML or control characters.');
  }
}

function id(value, path, seen) {
  if (typeof value !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/u.test(value)) {
    fail(path, 'must be a 1–64 character identifier using letters, digits, underscores or hyphens.');
  }
  if (seen?.has(value)) fail(path, `duplicates id "${value}".`);
  seen?.add(value);
}

function list(value, path, minimum, maximum) {
  if (!Array.isArray(value) || value.length < minimum || value.length > maximum) {
    fail(path, `must contain between ${minimum} and ${maximum} entries.`);
  }
}

function vector(value, path, length, min, max) {
  list(value, path, length, length);
  value.forEach((entry, index) => number(entry, `${path}[${index}]`, min, max));
}

function withinFloor(x, z, floor, path) {
  if (x < floor.minX - EPSILON || x > floor.maxX + EPSILON
    || z < floor.minZ - EPSILON || z > floor.maxZ + EPSILON) {
    fail(path, 'must be within the floor bounds.');
  }
}

function bounds(value, path, floor) {
  vector(value, path, 4, -1000, 1000);
  if (value[2] - value[0] < 0.01 || value[3] - value[1] < 0.01) {
    fail(path, 'must use [minX, minZ, maxX, maxZ] with positive dimensions of at least 0.01 metres.');
  }
  withinFloor(value[0], value[1], floor, path);
  withinFloor(value[2], value[3], floor, path);
  if (floor.footprint) {
    const xs = [value[0], value[2], ...floor.footprint.map(p => p[0]).filter(x => x > value[0] && x < value[2])].sort((a, b) => a - b);
    const zs = [value[1], value[3], ...floor.footprint.map(p => p[1]).filter(z => z > value[1] && z < value[3])].sort((a, b) => a - b);
    for (let i = 1; i < xs.length; i++) for (let j = 1; j < zs.length; j++) {
      if (!pointInFootprint({ x: (xs[i - 1] + xs[i]) / 2, z: (zs[j - 1] + zs[j]) / 2 }, floor.footprint)) {
        fail(path, 'must lie completely inside the floor footprint.');
      }
    }
  }
}

function validateFootprint(floor) {
  if (floor.footprint === undefined) return;
  const points = floor.footprint;
  list(points, 'floor.footprint', 4, 128);
  points.forEach((p, i) => { vector(p, `floor.footprint[${i}]`, 2, -1000, 1000); withinFloor(...p, floor, 'floor.footprint'); });
  const edges = points.map((p, i) => [p, points[(i + 1) % points.length]]);
  edges.forEach(([a, b], i) => {
    const dx = Math.abs(a[0] - b[0]), dz = Math.abs(a[1] - b[1]);
    if (!((dx <= EPSILON && dz >= 0.01) || (dz <= EPSILON && dx >= 0.01))) fail('floor.footprint', 'requires nonzero orthogonal edges.');
    const c = points[(i + 2) % points.length];
    if ((dx <= EPSILON && Math.abs(c[0] - b[0]) <= EPSILON)
      || (dz <= EPSILON && Math.abs(c[1] - b[1]) <= EPSILON)) fail('floor.footprint', 'must turn at every vertex; remove collinear or retraced edges.');
  });
  for (let i = 0; i < edges.length; i++) for (let j = i + 1; j < edges.length; j++) {
    if (j === i + 1 || (i === 0 && j === edges.length - 1)) continue;
    const [a, b] = edges[i], [c, d] = edges[j];
    if (Math.max(Math.min(a[0], b[0]), Math.min(c[0], d[0])) <= Math.min(Math.max(a[0], b[0]), Math.max(c[0], d[0])) + EPSILON
      && Math.max(Math.min(a[1], b[1]), Math.min(c[1], d[1])) <= Math.min(Math.max(a[1], b[1]), Math.max(c[1], d[1])) + EPSILON) {
      fail('floor.footprint', 'must be a simple polygon without crossing or touching nonadjacent edges.');
    }
  }
  const xs = points.map(p => p[0]), zs = points.map(p => p[1]);
  if ([Math.min(...xs) - floor.minX, Math.max(...xs) - floor.maxX,
    Math.min(...zs) - floor.minZ, Math.max(...zs) - floor.maxZ].some(v => Math.abs(v) > EPSILON)) {
    fail('floor.footprint', 'bounding box must match floor min/max bounds.');
  }
}

function validateCeilingFootprint(floor) {
  if (floor.ceilingFootprint === undefined) return;
  const points = floor.ceilingFootprint;
  list(points, 'floor.ceilingFootprint', 4, 128);
  points.forEach((p, i) => vector(p, `floor.ceilingFootprint[${i}]`, 2, -1000, 1000));
  const xs = points.map(p => p[0]), zs = points.map(p => p[1]);
  validateFootprint({footprint: points, minX: Math.min(...xs), maxX: Math.max(...xs),
    minZ: Math.min(...zs), maxZ: Math.max(...zs)});
  points.forEach(p => withinFloor(...p, floor, 'floor.ceilingFootprint'));
  // Checking vertices alone misses a polygon bridging a courtyard or a notch.
  const floorPoints = floor.footprint ?? [[floor.minX,floor.minZ],[floor.maxX,floor.minZ],
    [floor.maxX,floor.maxZ],[floor.minX,floor.maxZ]];
  const cutsX = [...new Set([...xs, ...floorPoints.map(p => p[0])])].sort((a,b) => a-b);
  const cutsZ = [...new Set([...zs, ...floorPoints.map(p => p[1])])].sort((a,b) => a-b);
  for (let i=1; i<cutsX.length; i++) for (let j=1; j<cutsZ.length; j++) {
    const p = {x:(cutsX[i-1]+cutsX[i])/2, z:(cutsZ[j-1]+cutsZ[j])/2};
    if (pointInFootprint(p, points) && !pointInFootprint(p, floorPoints)) {
      fail('floor.ceilingFootprint', 'must remain inside the modeled floor.');
    }
  }
}

function assetUrl(value, path) {
  text(value, path, 2048);
  // Assets are fetched locally. Reject encoding so browser URL decoding cannot turn
  // an apparently local path into traversal, a backslash or a protocol-relative URL.
  if (value !== value.trim() || /[\\%?#\s]/u.test(value)
    || value.startsWith('//') || /^[A-Za-z][A-Za-z0-9+.-]*:/u.test(value)
    || value.includes(':') || value.includes('//')) {
    fail(path, 'must be a same-origin asset path without a protocol, encoding, query or fragment.');
  }
  if (value.split('/').some((segment) => segment === '..')) fail(path, 'must not contain a parent-directory (..) segment.');
  if (!value.split('/').some((segment) => segment && segment !== '.')) fail(path, 'must name an asset file.');
}

/**
 * Validate schema version 1 before rendering or fetching any home asset.
 * Values are never coerced, filled in, or mutated. Coordinates use metres and
 * camera/asset rotation angles use radians. Only axis-aligned floorplan walls
 * are currently supported, including when a verified splat supplies appearance.
 */
export function validateHome(home) {
  record(home, 'home');
  if (home.schemaVersion !== 1) fail('schemaVersion', 'must be 1.');
  if (!['synthetic', 'floorplan'].includes(home.kind)) fail('kind', 'must be synthetic or floorplan.');
  if (home.units !== 'meters') fail('units', 'must be meters.');
  id(home.id, 'id');
  text(home.title, 'title', 160);
  text(home.description, 'description', 4000);
  record(home.floor, 'floor');
  for (const key of ['minX', 'maxX', 'minZ', 'maxZ']) number(home.floor[key], `floor.${key}`, -1000, 1000);
  number(home.floor.y, 'floor.y', -100, 100);
  number(home.floor.maxX - home.floor.minX, 'floor width', 1, 200);
  number(home.floor.maxZ - home.floor.minZ, 'floor depth', 1, 200);
  validateFootprint(home.floor);
  validateCeilingFootprint(home.floor);
  number(home.eyeHeight, 'eyeHeight', 0.8, 2.5);
  record(home.start, 'start');
  number(home.start.x, 'start.x', -1000, 1000);
  number(home.start.z, 'start.z', -1000, 1000);
  number(home.start.yaw, 'start.yaw', -ANGLE_LIMIT, ANGLE_LIMIT);
  if (home.start.pitch !== undefined) number(home.start.pitch, 'start.pitch', -1.35, 1.35);
  withinFloor(home.start.x, home.start.z, home.floor, 'start');

  const seenIds = new Set();
  list(home.rooms, 'rooms', 1, 200);
  home.rooms.forEach((room, index) => {
    const path = `rooms[${index}]`;
    record(room, path);
    id(room.id, `${path}.id`, seenIds);
    text(room.name, `${path}.name`, 160);
    bounds(room.bounds, `${path}.bounds`, home.floor);
    vector(room.spawn, `${path}.spawn`, 2, -1000, 1000);
    if (room.yaw !== undefined) number(room.yaw, `${path}.yaw`, -ANGLE_LIMIT, ANGLE_LIMIT);
    if (room.pitch !== undefined) number(room.pitch, `${path}.pitch`, -1.35, 1.35);
    const [x, z] = room.spawn;
    if (x < room.bounds[0] || x > room.bounds[2] || z < room.bounds[1] || z > room.bounds[3]) {
      fail(`${path}.spawn`, 'must be inside its room bounds.');
    }
    if (typeof room.color !== 'string' || !/^#[0-9a-fA-F]{6}$/u.test(room.color)) {
      fail(`${path}.color`, 'must be a six-digit hexadecimal color such as #e9dfcc.');
    }
    text(room.evidence, `${path}.evidence`, 1000);
  });

  list(home.walls, 'walls', 1, 2000);
  home.walls.forEach((wall, index) => {
    const path = `walls[${index}]`;
    record(wall, path);
    id(wall.id, `${path}.id`, seenIds);
    vector(wall.from, `${path}.from`, 2, -1000, 1000);
    vector(wall.to, `${path}.to`, 2, -1000, 1000);
    withinFloor(...wall.from, home.floor, `${path}.from`);
    withinFloor(...wall.to, home.floor, `${path}.to`);
    const dx = Math.abs(wall.to[0] - wall.from[0]);
    const dz = Math.abs(wall.to[1] - wall.from[1]);
    if (!((dx <= EPSILON && dz >= 0.01) || (dz <= EPSILON && dx >= 0.01))) {
      fail(path, 'must be a nonzero axis-aligned wall of at least 0.01 metres.');
    }
    number(wall.thickness, `${path}.thickness`, 0.01, 1);
    number(wall.height, `${path}.height`, 0.2, 10);
    if (home.floor.footprint) {
      const samples = [wall.from, wall.to];
      for (const p of home.floor.footprint) {
        const coordinate = dx > EPSILON ? p[0] : p[1];
        const start = dx > EPSILON ? wall.from[0] : wall.from[1], end = dx > EPSILON ? wall.to[0] : wall.to[1];
        if (coordinate > Math.min(start, end) && coordinate < Math.max(start, end)) samples.push(dx > EPSILON ? [coordinate, wall.from[1]] : [wall.from[0], coordinate]);
      }
      samples.sort((a, b) => dx > EPSILON ? a[0] - b[0] : a[1] - b[1]);
      const mids = samples.slice(1).map((p, i) => [(p[0] + samples[i][0]) / 2, (p[1] + samples[i][1]) / 2]);
      if ([...samples, ...mids].some(([x, z]) => !pointInFootprint({ x, z }, home.floor.footprint))) fail(path, 'must stay inside the floor footprint.');
    }
  });

  if (home.exclusions !== undefined) {
    list(home.exclusions, 'exclusions', 0, 1000);
    home.exclusions.forEach((exclusion, index) => {
      const path = `exclusions[${index}]`;
      record(exclusion, path);
      if (exclusion.id !== undefined) id(exclusion.id, `${path}.id`, seenIds);
      bounds(exclusion.bounds, `${path}.bounds`, home.floor);
      text(exclusion.reason, `${path}.reason`, 2000);
      if (exclusion.label !== undefined) text(exclusion.label, `${path}.label`, 160);
    });
  }

  if (home.obstacles !== undefined) {
    list(home.obstacles, 'obstacles', 0, 200);
    home.obstacles.forEach((obstacle, index) => {
      const path = `obstacles[${index}]`;
      record(obstacle, path);
      id(obstacle.id, `${path}.id`, seenIds);
      id(obstacle.fixtureId, `${path}.fixtureId`);
      bounds(obstacle.bounds, `${path}.bounds`, home.floor);
      text(obstacle.reason, `${path}.reason`, 2000);
    });
  }
  validateMeshInterior(home, { fail, record, number, text, list, id, vector, bounds, assetUrl, seenIds });
  validateFurnishings(home, { fail, record, number, text, list, id, vector, bounds, seenIds });
  if(home.bakedMesh!==undefined) {
    record(home.bakedMesh,'bakedMesh');
    if(home.bakedMesh.sourceHomeId!==undefined && (!home.automation || !/^[a-z0-9][a-z0-9-]*$/.test(home.bakedMesh.sourceHomeId) || home.bakedMesh.sourceHomeId===home.id))fail('bakedMesh.sourceHomeId','requires a distinct automatic source home ID.');
    if(!home.meshInterior || home.splat)fail('bakedMesh','requires a manual mesh without a splat.');
    assetUrl(home.bakedMesh.url,'bakedMesh.url');
    if(home.bakedMesh.encoding!==undefined) {
      if(home.bakedMesh.encoding!=='gzip' || !/^[a-f0-9]{64}$/.test(home.bakedMesh.encodedSha256))fail('bakedMesh.encoding','requires gzip and its encoded SHA256.');
      for(const key of ['encodedBytes','decodedBytes']) {
        number(home.bakedMesh[key],'bakedMesh.'+key,1,500000000);
        if(!Number.isInteger(home.bakedMesh[key]))fail('bakedMesh.'+key,'must be an integer.');
      }
    }
    for(const key of ['sha256','sourceMeshSha256'])if(!/^[a-f0-9]{64}$/.test(home.bakedMesh[key]))fail('bakedMesh.'+key,'requires a SHA256.');
    number(home.bakedMesh.triangles,'bakedMesh.triangles',1,1000000);
    number(home.bakedMesh.warningNodes,'bakedMesh.warningNodes',0,10000);
    list(home.bakedMesh.exclusionIds,'bakedMesh.exclusionIds',0,100);
    if(JSON.stringify([...home.bakedMesh.exclusionIds].sort())!==JSON.stringify((home.exclusions || []).map(e=>e.id).sort()))fail('bakedMesh.exclusionIds','must preserve all excluded regions.');
    if(!Number.isInteger(home.bakedMesh.triangles))fail('bakedMesh.triangles','must be an integer.');
    if(home.bakedMesh.metricVerified!==false || home.bakedMesh.lightingRecoveredFromVideo!==false)fail('bakedMesh','must explicitly label manual geometry and simulated lighting.');
  }

  if (!canOccupy(home.start, home, CAMERA_RADIUS)) fail('start', 'collides with a wall, furniture, exclusion, or floor edge (camera radius 0.22 m).');
  home.rooms.forEach((room, index) => {
    if (!canOccupy({ x: room.spawn[0], z: room.spawn[1] }, home, CAMERA_RADIUS)) {
      fail(`rooms[${index}].spawn`, 'collides with a wall, exclusion, or floor edge (camera radius 0.22 m).');
    }
  });

  if (home.openings !== undefined) {
    list(home.openings, 'openings', 0, 200);
    const rooms = new Set(home.rooms.map(room => room.id));
    home.openings.forEach((opening, index) => {
      const path = `openings[${index}]`; record(opening, path); id(opening.id, `${path}.id`, seenIds);
      if (!['doorway', 'open-passage'].includes(opening.kind)) fail(path, 'must be doorway or open-passage.');
      vector(opening.from, `${path}.from`, 2, -1000, 1000); vector(opening.to, `${path}.to`, 2, -1000, 1000);
      const dx = Math.abs(opening.to[0] - opening.from[0]), dz = Math.abs(opening.to[1] - opening.from[1]);
      if (!((dx <= EPSILON && dz >= 0.45) || (dz <= EPSILON && dx >= 0.45)) || Math.max(dx, dz) > 10) fail(path, 'must be an axis-aligned opening from 0.45 to 10 metres wide.');
      withinFloor(...opening.from, home.floor, path); withinFloor(...opening.to, home.floor, path);
      list(opening.connects, `${path}.connects`, 2, 2);
      if (opening.connects[0] === opening.connects[1] || opening.connects.some(room => !rooms.has(room))) fail(path, 'must connect two distinct existing rooms.');
      text(opening.evidence, `${path}.evidence`, 2000);
      if (!canOccupy({ x: (opening.from[0] + opening.to[0]) / 2, z: (opening.from[1] + opening.to[1]) / 2 }, home)) fail(path, 'midpoint must be passable.');
    });
  }

  if (home.scaleEstimation !== undefined) {
    const scale = home.scaleEstimation; record(scale, 'scaleEstimation');
    if (scale.status !== 'estimated' || !['low', 'medium'].includes(scale.confidence)) fail('scaleEstimation', 'must explicitly state estimated status and low or medium confidence.');
    number(scale.metersPerPixel, 'scaleEstimation.metersPerPixel', 0.00001, 1);
    if(scale.method==='exclusive-area'){
      number(scale.exclusiveAreaM2,'scaleEstimation.exclusiveAreaM2',80,89.9999);
      if(scale.referenceLengthMeters!==null||scale.referencePixels!==null)fail('scaleEstimation','area estimates cannot claim a measured length reference.');
      if(scale.confidence!=='low')fail('scaleEstimation','area estimates must remain low confidence.');
    }else{
      number(scale.referenceLengthMeters, 'scaleEstimation.referenceLengthMeters', 0.1, 100);
      number(scale.referencePixels, 'scaleEstimation.referencePixels', 1, 100000);
      if (Math.abs(scale.metersPerPixel * scale.referencePixels - scale.referenceLengthMeters) > 0.0001) fail('scaleEstimation', 'pixel and length references must agree.');
    }
    text(scale.evidence, 'scaleEstimation.evidence', 4000);
    list(scale.assumptions, 'scaleEstimation.assumptions', 1, 100);
    scale.assumptions.forEach((entry, i) => text(entry, `scaleEstimation.assumptions[${i}]`, 2000));
  }

  validateRoomVideos(home);
  record(home.sources, 'sources');
  for (const key of ['video', 'floorplan']) {
    if (home.sources[key] !== null) text(home.sources[key], `sources.${key}`, 2048);
  }
  record(home.alignment, 'alignment');
  if (!['not_applicable', 'unverified', 'verified', 'estimated'].includes(home.alignment.status)) {
    fail('alignment.status', 'must be not_applicable, unverified, verified or explicitly estimated.');
  }
  text(home.alignment.notes, 'alignment.notes', 4000);
  if (home.alignment.status === 'estimated') {
    if (home.kind !== 'floorplan') fail('alignment.status', 'estimated alignment requires a floorplan.');
    if (home.alignment.metricVerified !== false) fail('alignment.metricVerified', 'must explicitly be false for estimated alignment.');
    if (home.alignment.confidence !== 'low') fail('alignment.confidence', 'must be low for this experimental estimate.');
    assetUrl(home.alignment.evidenceUrl, 'alignment.evidenceUrl');
    if (home.scaleEstimation?.status !== 'estimated' || home.scaleEstimation.confidence !== 'low') fail('scaleEstimation', 'estimated alignment requires explicit low-confidence estimated scale.');
  }
  list(home.uncertainties, 'uncertainties', 0, 100);
  home.uncertainties.forEach((entry, index) => text(entry, `uncertainties[${index}]`, 2000));

  if (home.splat !== undefined && home.splat !== null) {
    record(home.splat, 'splat');
    if (home.splat.hybrid !== undefined) {
      const h=home.splat.hybrid;
      if (!home.meshInterior || h?.minTrainingViews !== 2 || h?.alphaMin !== .5 || h?.alphaFull !== .8)
        fail('splat.hybrid', 'requires a fixed mesh, at least two training views, and alpha thresholds 0.5 / 0.8.');
    }
    if (home.splat.collisionSource !== undefined
        && (home.splat.collisionSource !== 'meshInterior' || !home.meshInterior)) {
      fail('splat.collisionSource', 'requires matching meshInterior.');
    }
    if (home.kind !== 'floorplan') fail('splat', 'requires kind floorplan; synthetic houses cannot claim reconstructed appearance.');
    if (!['verified', 'estimated'].includes(home.alignment.status)) fail('alignment.status', 'must be verified or explicitly estimated with evidence before loading a splat; unverified is not allowed.');
    assetUrl(home.splat.url, 'splat.url');
    text(home.splat.provenance, 'splat.provenance', 4000);
    record(home.splat.alignment, 'splat.alignment');
    number(home.splat.alignment.scale, 'splat.alignment.scale', 0.000001, 1000);
    vector(home.splat.alignment.position, 'splat.alignment.position', 3, -10000, 10000);
    vector(home.splat.alignment.rotation, 'splat.alignment.rotation', 3, -ANGLE_LIMIT, ANGLE_LIMIT);
    if (home.alignment.status === 'estimated' || home.splat.coverage !== undefined) {
      const coverage = home.splat.coverage;
      record(coverage, 'splat.coverage');
      list(coverage.roomIds, 'splat.coverage.roomIds', 1, home.rooms.length);
      const seenRooms = new Set();
      coverage.roomIds.forEach((roomId, i) => {
        id(roomId, `splat.coverage.roomIds[${i}]`, seenRooms);
        if (!home.rooms.some(room => room.id === roomId)) fail('splat.coverage.roomIds', 'must refer to existing rooms.');
      });
      const hull = coverage.cameraHullXZ;
      list(hull, 'splat.coverage.cameraHullXZ', 3, 200);
      hull.forEach((point, i) => {
        vector(point, `splat.coverage.cameraHullXZ[${i}]`, 2, -1000, 1000);
        withinFloor(...point, home.floor, 'splat.coverage.cameraHullXZ');
      });
      let orientation = 0;
      // Every remaining vertex must be strictly on the same side of each edge.
      // This also rejects self-intersecting stars, repeated points and zero area.
      hull.forEach((a, i) => {
        const b = hull[(i + 1) % hull.length];
        hull.forEach((p, j) => {
          if (j === i || j === (i + 1) % hull.length) return;
          const cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
          if (Math.abs(cross) <= EPSILON || (orientation && Math.sign(cross) !== orientation)) fail('splat.coverage.cameraHullXZ', 'must be a simple strictly convex polygon with nonzero area.');
          orientation = Math.sign(cross);
        });
      });
      text(coverage.notes, 'splat.coverage.notes', 2000);
    }
  }

  if (home.initialMode !== undefined) {
    if (!['overview', 'photo', 'walk'].includes(home.initialMode)) fail('initialMode', 'must be overview, photo or walk.');
    if (home.initialMode === 'photo' && (!home.splat || !photoCoverageAt(home.start, home).covered)) fail('initialMode', 'photo requires an allowed splat and a covered starting position.');
  }

  if (home.metrics !== undefined) {
    record(home.metrics, 'metrics');
    for (const key of ['gpuSeconds', 'manualMinutes', 'costAmount']) {
      if (home.metrics[key] !== undefined && home.metrics[key] !== null) number(home.metrics[key], `metrics.${key}`, 0, 1e9);
    }
    if (home.metrics.currency !== undefined && home.metrics.currency !== null
      && !/^[A-Z]{3}$/u.test(home.metrics.currency)) fail('metrics.currency', 'must be null or a three-letter currency code.');
  }
  return home;
}
