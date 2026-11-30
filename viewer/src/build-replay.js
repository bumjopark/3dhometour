import {roomName, hasRoomName} from './room-names.js';
import {formatDuration,speedLabel,describeStage,stageTitle as stageTitleFor,replayText,recordText} from './replay-text.js';
export {formatDuration,speedLabel,describeStage} from './replay-text.js';
// WO-157: replay how the generator built a home, from that run's own outputs.
// Loaded only on the comparison URL (?replay=1). Nothing here is a new model: every
// box, line and label is a value from the build log (scripts/build_replay_log.py).
import * as THREE from 'three';
import {FURNISHING_CATALOG} from './furnishing-catalog.js';

export const REPLAY_TARGET_SECONDS = 60, REPLAY_MAX_SECONDS = 90, INTRO_SECONDS = 3.5, OUTRO_SECONDS = 6;

export function validateReplayLog(log) {
  if (!log || log.schema !== 1 || !Array.isArray(log.stages) || !log.stages.length) throw new Error('Invalid replay log');
  for (const stage of log.stages) {
    if (typeof stage.id !== 'string' || typeof stage.title !== 'string') throw new Error('Replay stage needs an id and a title');
    if (!Number.isFinite(stage.seconds) || stage.seconds < 0) throw new Error(`Replay stage ${stage.id} needs real seconds`);
  }
  if (!log.floor || !Number.isFinite(log.floor.maxX)) throw new Error('Replay log needs the floor bounds');
  return log;
}

// Long stages still run longer on screen, but not in proportion: the video stage took
// 27 minutes and gets about 13 seconds. The real clock keeps the true seconds.
// The pace the user liked (WO-157, nine stages in one minute) is kept: one second per weight unit.
// More stages make the replay longer instead of faster, up to REPLAY_MAX_SECONDS.
export function replaySchedule(stages, {target, intro = INTRO_SECONDS, outro = OUTRO_SECONDS} = {}) {
  const weights = stages.map(s => 2 + Math.log2(1 + Math.max(0, s.seconds)));
  const sum = weights.reduce((a, b) => a + b, 0);
  target ??= Math.min(REPLAY_MAX_SECONDS, intro + outro + sum);
  const body = target - intro - outro;
  let t = intro, real = 0;
  const rows = stages.map((s, i) => {
    const duration = body * weights[i] / sum;
    const row = {id: s.id, title: s.title, index: i, start: t, end: t + duration, realStart: real, realEnd: real + s.seconds, speed: s.seconds / duration};
    t += duration; real += s.seconds;
    return row;
  });
  return {intro, outro, total: target, realTotal: real, stages: rows};
}

export function stageAt(schedule, t) {
  return schedule.stages.find(s => t >= s.start && t < s.end) ?? null;
}

export function realElapsed(schedule, t) {
  if (t <= schedule.intro) return 0;
  for (const s of schedule.stages) if (t < s.end) return s.realStart + (t - s.start) / (s.end - s.start) * (s.realEnd - s.realStart);
  return schedule.realTotal;
}

export function formatClock(seconds) {
  const whole = Math.max(0, Math.floor(seconds)), m = Math.floor(whole / 60), s = whole % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

const ROOM_COLORS = {living: '#ead9bd', bedroom: '#d9e6cb', kitchen: '#f0dcbc', bath: '#cfe3ec', balcony: '#e3e5dc', entry: '#ead9c8', utility: '#e1ddd2', dress: '#e6d8ec', alpha: '#d6e8e3'};
const KIND_COLORS = [[/^(toilet|basin|bathtub|shower)/, '#bcd8e6'], [/door$/, '#8a6a4b'], [/^(sink|cooktop|fridge|base|upper|countertop)/, '#9db8a8'], [/^(washer|dryer)/, '#c9d2da'], [/./, '#c8a57b']];
const kindColor = k => KIND_COLORS.find(([re]) => re.test(k))[1];
const clamp01 = v => Math.min(1, Math.max(0, v));
const ease = p => 1 - Math.pow(1 - clamp01(p), 3);

const STYLE = `.replay-button{position:absolute;z-index:6;left:22px;bottom:58px;background:#2d463b;color:#fff;border:0;border-radius:22px;padding:11px 18px;font-size:12px;font-weight:650;box-shadow:0 6px 24px #0003}
.replay-hud{position:absolute;inset:0;z-index:7;pointer-events:none;font-variant-numeric:tabular-nums}
.replay-top{position:absolute;left:22px;right:22px;top:18px;display:flex;justify-content:space-between;gap:16px;align-items:flex-start}
.replay-stage{background:#ffffffeb;border:1px solid #dfe5d8;border-radius:10px;padding:12px 15px;max-width:520px;box-shadow:0 6px 24px #24382b12}
.replay-stage small{display:block;font-size:10px;color:#7c8a74;letter-spacing:1px;margin-bottom:5px}.replay-stage strong{font-size:17px;color:#243831}
.replay-stage p{margin:6px 0 0;font-size:12px;line-height:1.6;color:#5e6c58}
.replay-clock{background:#243831ee;color:#fff;border-radius:10px;padding:11px 15px;text-align:right;min-width:170px}
.replay-clock small{display:block;font-size:10px;color:#b9c9b5}.replay-clock b{display:block;font-size:24px;font-weight:650;margin:3px 0}.replay-clock span{font-size:11px;color:#dfe8c9}
.replay-chips{position:absolute;left:22px;top:150px;display:flex;flex-direction:column;gap:5px}
.replay-chips span{background:#fff7e3;border:1px solid #ecd9a8;color:#8a6420;border-radius:6px;padding:4px 8px;font-size:11px;width:max-content;animation:replay-in .3s ease-out}
.replay-bottom{position:absolute;left:22px;right:22px;bottom:16px;display:flex;align-items:center;gap:14px}
.replay-bar{flex:1;height:8px;background:#ffffffb8;border:1px solid #d9e0d2;border-radius:6px;position:relative;overflow:hidden}
.replay-bar i{position:absolute;left:0;top:0;bottom:0;background:#5b7a4c}.replay-bar b{position:absolute;top:0;bottom:0;width:2px;background:#ffffffcc}
.replay-skip{pointer-events:auto;background:#fffffff2;border:1px solid #d5dccd;border-radius:16px;padding:7px 13px;font-size:11px;color:#4a5d43}
.replay-caption{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);background:#243831f0;color:#fff;border-radius:14px;padding:22px 30px;text-align:center;max-width:min(640px,86%);box-shadow:0 12px 40px #0004;animation:replay-in .4s ease-out}
.replay-caption strong{display:block;font-size:20px;margin-bottom:8px}.replay-caption p{margin:4px 0;font-size:13px;line-height:1.7;color:#dfe8d6}
.replay-label{position:absolute;transform:translate(-50%,-50%);background:#fffffff2;border:1px solid #dde4d3;border-radius:5px;padding:5px 8px;font-size:11px;color:#4f6448;white-space:nowrap;pointer-events:none;animation:replay-in .35s ease-out}
.replay-label.video{background:#2d463bee;color:#fff;border-color:#2d463b}.replay-label.dim{background:#e8f0f8;color:#2f5b7c;border-color:#bcd2e4}
@keyframes replay-in{from{opacity:0;transform:translate(-50%,-30%)}to{opacity:1}}
.replay-chips span{transform:none}
.replaying .canvas-label,.replaying .north,.replaying .stage-bottom{visibility:hidden}
.replay-photo{position:absolute;left:22px;top:150px;margin:0;background:#fff;border:1px solid #dfe5d8;border-radius:10px;padding:8px;box-shadow:0 6px 24px #24382b1f;animation:replay-in .4s ease-out}
.replay-photo img{display:block;width:min(320px,30vw);border-radius:6px}.replay-photo figcaption{font-size:11px;color:#4f6448;margin-top:6px}`;

export function installReplayStyles(doc = document) {
  if (doc.getElementById('build-replay-style')) return;
  const style = doc.createElement('style'); style.id = 'build-replay-style'; style.textContent = STYLE; doc.head.append(style);
}

export function createBuildReplay({scene, camera, viewport, log, onReveal, onFinish, lang='ko', live=false}) {
  validateReplayLog(log);
  const text=replayText[lang];
  installReplayStyles(viewport.ownerDocument);
  const schedule = replaySchedule(log.stages), stages = Object.fromEntries(log.stages.map(s => [s.id, s]));
  const rows = Object.fromEntries(schedule.stages.map(s => [s.id, s]));
  const y = log.floor.y ?? 0, group = new THREE.Group(); group.name = 'build-replay'; scene.add(group);
  const actors = [], materials = [], labels = [];
  const material = (color, opacity = 1, basic = false) => {
    const m = basic ? new THREE.MeshBasicMaterial({color, transparent: true, opacity}) : new THREE.MeshStandardMaterial({color, roughness: .85, transparent: true, opacity});
    m.userData.base = opacity; materials.push(m); return m;
  };
  const doc = viewport.ownerDocument, el = (tag, cls, parent, text) => { const e = doc.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; parent?.append(e); return e; };

  // HUD
  viewport.classList.add('replaying');
  const hud = el('div', 'replay-hud', viewport), top = el('div', 'replay-top', hud);
  const stageBox = el('div', 'replay-stage', top), stageStep = el('small', '', stageBox), stageTitle = el('strong', '', stageBox), stageText = el('p', '', stageBox);
  const clock = el('div', 'replay-clock', top); el('small', '', clock, text.actual); const clockValue = el('b', '', clock, '0:00'); const clockSpeed = el('span', '', clock);
  const chips = el('div', 'replay-chips', hud), bottom = el('div', 'replay-bottom', hud), bar = el('div', 'replay-bar', bottom), barFill = el('i', '', bar);
  for (const s of schedule.stages) { const tick = el('b', '', bar); tick.style.left = `${s.start / schedule.total * 100}%`; }
  const skip = el('button', 'replay-skip', bottom, text.skip); skip.type = 'button';
  const caption = el('div', 'replay-caption', hud); caption.hidden = true;
  const labelLayer = el('div', '', hud); labelLayer.style.cssText = 'position:absolute;inset:0;';
  const label = (text, x, z, at, cls = '') => { const e = el('span', `replay-label ${cls}`, labelLayer, text); e.hidden = true; labels.push({e, p: new THREE.Vector3(x, y + .15, z), at}); return e; };

  const segment = (a, b, width, height, color, base = y + .02) => {
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]), g = new THREE.BoxGeometry(1, height, width); g.translate(.5, 0, 0);
    const m = material(color, 0), mesh = new THREE.Mesh(g, m); mesh.position.set(a[0], base + height / 2, a[1]); mesh.rotation.y = -Math.atan2(b[1] - a[1], b[0] - a[0]);
    mesh.scale.x = .0001; group.add(mesh); return {mesh, m, len};
  };
  const drop = (items, row, removeIds = []) => {
    const d = row.end - row.start, made = new Map();
    items.forEach((it, i) => {
      const model = FURNISHING_CATALOG[it.k]; if (!model) return;
      const [w, h, dd] = model.size, m = material(kindColor(it.k), 0), mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, dd), m);
      mesh.rotation.y = it.r; const rest = y + (model.elevation ?? 0) + h / 2 + .03; group.add(mesh); made.set(it.id, {mesh, m});
      const at = row.start + .2 + i / Math.max(1, items.length) * (d - .8);
      actors.push({update: t => { const q = ease((t - at) / .55); mesh.position.set(it.x, rest + 1.6 * (1 - q), it.z); m.opacity = q ? Math.min(1, q * 1.5) : 0; }});
    });
    return made;
  };
  const plates=new Map();
  let spawned=new Map();
  function drawRead() {
    const plan = log.plan, read = rows.read;
    if (plan?.image) {
      const [x0, z0, x1, z1] = plan.world, m = material('#ffffff', 0, true); m.toneMapped = false;
      new THREE.TextureLoader().load(plan.image, tex => { tex.colorSpace = THREE.SRGBColorSpace; m.map = tex; m.needsUpdate = true; });
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, z1 - z0), m); mesh.rotation.x = -Math.PI / 2; mesh.position.set((x0 + x1) / 2, y + .004, (z0 + z1) / 2);
      group.add(mesh);
      actors.push({update: t => { const walls=rows.rooms, shown = ease((t - .4) / 1.6), faded = walls ? clamp01((t - (walls.start + walls.end) / 2) / ((walls.end - walls.start) / 2)) : 0; m.opacity = shown * (1 - .72 * faded); }});
    }
    if (stages.read && read) {
      const words = stages.read.words, step = (read.end - read.start - .6) / Math.max(1, words.length);
      words.forEach((w, i) => {
        const [x0, z0, x1, z1] = w.b, m = material('#e0a63a', 0, true), at = read.start + .3 + i * step;
        const mesh = new THREE.Mesh(new THREE.BoxGeometry(Math.max(.08, x1 - x0) + .08, .01, Math.max(.08, z1 - z0) + .08), m);
        mesh.position.set((x0 + x1) / 2, y + .012, (z0 + z1) / 2); group.add(mesh);
        actors.push({update: t => { const p = clamp01((t - at) / .35), end = rows.outline ? clamp01((t - rows.outline.end) / 1) : 0; m.opacity = (p ? .55 + .35 * (1 - p) : 0) * (1 - end); mesh.scale.setScalar(p ? 1 + .6 * (1 - ease(p)) : 1); }});
        actors.push({chip: w.t, at});
      });
    }
  }
  function drawOutline() {
    const outline = rows.outline;
    if (stages.outline && outline) {
      const pts = stages.outline.footprint, d = outline.end - outline.start;
      pts.forEach((p, i) => {
        const s = segment(p, pts[(i + 1) % pts.length], .09, .03, '#355c48'), at = outline.start + i / pts.length * d * .7;
        actors.push({update: t => { const q = clamp01((t - at) / (d * .7 / pts.length)); s.mesh.scale.x = Math.max(.0001, s.len * q); s.m.opacity = q ? 1 : 0; }});
      });
      const dim = stages.outline.dimension;
      if (dim) {
        const s = segment(dim.a, dim.b, .07, .02, '#3d78a8'), at = outline.start + d * .55;
        actors.push({update: t => { const q = ease((t - at) / (d * .3)); s.mesh.scale.x = Math.max(.0001, s.len * q); s.m.opacity = q ? 1 : 0; }});
        label(`${dim.text} → ${dim.meters} m`, (dim.a[0] + dim.b[0]) / 2, (dim.a[1] + dim.b[1]) / 2 - .35, at + d * .25, 'dim');
      }
    }
  }
  function drawRooms() {
    const roomsRow = rows.rooms;
    if (stages.rooms && roomsRow) {
      const d = roomsRow.end - roomsRow.start, rooms = stages.rooms.rooms;
      rooms.forEach((r, i) => {
        const [x0, z0, x1, z1] = r.b, m = material(ROOM_COLORS[r.kind] || '#e7e4d8', 0), at = roomsRow.start + i / rooms.length * d * .45;
        const mesh = new THREE.Mesh(new THREE.BoxGeometry(Math.max(.05, x1 - x0 - .04), .03, Math.max(.05, z1 - z0 - .04)), m); mesh.position.set((x0 + x1) / 2, y + .03, (z0 + z1) / 2); group.add(mesh);
        plates.set(r.id, {mesh, m});
        actors.push({update: t => { const q = ease((t - at) / .5); m.opacity = .92 * q; mesh.scale.set(.7 + .3 * q, 1, .7 + .3 * q); }});
        const tag = label(roomName(r.name, lang), (x0 + x1) / 2, (z0 + z1) / 2, at + .2);
        if (lang === 'en' && !hasRoomName(r.name)) {
          tag.lang = 'ko';
          tag.dataset.homeText = '';
        }
      });
      const walls = stages.rooms.walls;
      walls.forEach((w, i) => {
        const len = Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]), horizontal = Math.abs(w.b[1] - w.a[1]) < 1e-6;
        const m = material('#f6f4ec', 0), mesh = new THREE.Mesh(new THREE.BoxGeometry(horizontal ? len : w.t, w.h, horizontal ? w.t : len), m);
        const at = roomsRow.start + d * .5 + i / walls.length * d * .4, h = Math.min(w.h, 1.1);
        mesh.position.set((w.a[0] + w.b[0]) / 2, y, (w.a[1] + w.b[1]) / 2); group.add(mesh);
        mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry), Object.assign(new THREE.LineBasicMaterial({color: '#7e8a80', transparent: true, opacity: 0}), {userData: {base: .6}})));
        materials.push(mesh.children[0].material);
        actors.push({update: t => { const q = ease((t - at) / .6), s = Math.max(.001, q * h / w.h); mesh.scale.y = s; mesh.position.y = y + w.h * s / 2; m.opacity = q ? 1 : 0; mesh.children[0].material.opacity = q ? .6 : 0; }});
      });
    }
  }
  function drawOpenings() {
    const openRow = rows.openings;
    if (stages.openings && openRow) {
      const d = openRow.end - openRow.start, all = [...stages.openings.doors.map(o => ({door: o})), ...stages.openings.windows.map(o => ({win: o}))];
      all.forEach((o, i) => {
        const at = openRow.start + i / all.length * d * .8;
        if (o.door) {
          const s = segment(o.door.a, o.door.b, .16, .05, '#e2a23b', y + .04);
          actors.push({update: t => { const q = ease((t - at) / .4); s.mesh.scale.x = Math.max(.0001, s.len * q); s.m.opacity = q ? 1 : 0; }});
        } else {
          const [px, py, pz] = o.win.p, [sw, sh, sd] = o.win.s, m = material('#8fc3e4', 0), h = Math.min(sh, 1.1);
          const mesh = new THREE.Mesh(new THREE.BoxGeometry(sw, h, Math.max(sd, .1)), m); mesh.rotation.y = o.win.r; mesh.position.set(px, y + h / 2 + .02, pz); group.add(mesh);
          actors.push({update: t => { const q = ease((t - at) / .4); m.opacity = .85 * q; mesh.scale.y = Math.max(.001, q); }});
        }
      });
    }
  }
  function drawFurniture() {
    if (stages.furniture && rows.furniture) spawned = drop(stages.furniture.items, rows.furniture);
  }
  function drawFixtures() {
    if (stages.fixtures && rows.fixtures) {
      const row = rows.fixtures;
      for (const id of stages.fixtures.removed || []) {
        const hit = spawned.get(id); if (!hit) continue;
        actors.push({update: t => { if (t >= row.start) hit.m.opacity *= clamp01(1 - (t - row.start) / .4); }});
      }
      drop(stages.fixtures.items, row);
    }
  }
  function drawVideo() {
    const videoRow = rows.video;
    if (stages.video && videoRow) {
      const d = videoRow.end - videoRow.start, byRoom = new Map();
      for (const c of stages.video.clips) byRoom.set(c.room, {name: c.name, seconds: (byRoom.get(c.room)?.seconds || 0) + c.seconds});
      [...byRoom].forEach(([room, v], i) => {
        const plate = plates.get(room), r = stages.rooms?.rooms.find(x => x.id === room); if (!plate || !r) return;
        const at = videoRow.start + d * (.35 + .5 * i / Math.max(1, byRoom.size)), base = new THREE.Color(plate.m.color);
        actors.push({update: t => { if (t < at) return; const pulse = t < videoRow.end ? .5 + .5 * Math.sin((t - at) * 6) : 1; plate.m.color.copy(base).lerp(new THREE.Color('#5b7a4c'), .55 * pulse); }});
        label(`${text.video} ${formatDuration(v.seconds,lang)}`, (r.b[0] + r.b[2]) / 2, (r.b[1] + r.b[3]) / 2 + .55, at, 'video');
      });
    }
  }
  function drawWalk() {
    const walkRow = rows.walk;
    if (stages.walk && walkRow) {
      const walks = stages.walk.walks, lengths = walks.map(w => w.path.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - w.path[i][0], p[1] - w.path[i][1]), 0));
      const total = lengths.reduce((a, b) => a + b, 0) || 1, d = walkRow.end - walkRow.start - .5;
      const marker = new THREE.Mesh(new THREE.SphereGeometry(.16, 16, 12), material('#2f7a4f', 0)); group.add(marker);
      let t0 = walkRow.start; const legs = [];
      walks.forEach((w, i) => {
        const dur = d * lengths[i] / total, start = t0; t0 += dur;
        const segs = w.path.slice(1).map((p, j) => segment(w.path[j], p, .05, .015, '#3f8a5d', y + .06));
        legs.push({start, dur, path: w.path, segs, len: lengths[i]});
      });
      actors.push({update: t => {
        marker.material.opacity = t >= walkRow.start && t < walkRow.end + .4 ? 1 : 0;
        for (const leg of legs) {
          const q = clamp01((t - leg.start) / Math.max(.001, leg.dur)); let left = q * leg.len;
          leg.path.slice(1).forEach((p, j) => {
            const a = leg.path[j], seg = leg.segs[j], used = Math.min(seg.len, Math.max(0, left)); left -= seg.len;
            seg.mesh.scale.x = Math.max(.0001, used); seg.m.opacity = used > 0 ? .9 : 0;
            if (q > 0 && q < 1 && used > 0 && used < seg.len) marker.position.set(a[0] + (p[0] - a[0]) * used / seg.len, y + .2, a[1] + (p[1] - a[1]) * used / seg.len);
          });
        }
      }});
    }
  }
  function drawExterior() {
    const extRows = schedule.stages.filter(r => r.id.startsWith('ext-')), extLast = extRows.at(-1);
    if (extLast) {
      const f = log.floor, cx = (f.minX + f.maxX) / 2, cz = (f.minZ + f.maxZ) / 2, reach = Math.max(f.maxX - f.minX, f.maxZ - f.minZ) / 2, blocks = [];
      for (let i = 0; i < 10; i++) {
        // Small and far, so the wide 2735 px view does not show them as slabs in the corners (WO-160).
        const a = i / 10 * Math.PI * 2 + .3, r = reach + 15 + (i % 3) * 3, h = 2.5 + (i * 7) % 4, bm = material('#d3d9de', 0);
        const b = new THREE.Mesh(new THREE.BoxGeometry(2, h, 2), bm); b.position.set(cx + Math.cos(a) * r, y + h / 2, cz + Math.sin(a) * r); group.add(b); blocks.push({b, bm, h, at: extLast.start + .2 + i * .08});
      }
      actors.push({update: t => { for (const k of blocks) { const q = ease((t - k.at) / .8); k.bm.opacity = .7 * q; k.b.scale.y = Math.max(.001, q); k.b.position.y = y + k.h * k.b.scale.y / 2; } }});
      label(text.scenery, cx + Math.cos(.3) * (reach + 15), cz + Math.sin(.3) * (reach + 15), extLast.start + 1);
      // The adopted photo is shown as a card (the same public window texture); a plate outside the
      // window would face away from the overview camera.
      drawExteriorPhoto(extLast,log.exterior);
    }
  }
  function drawExteriorPhoto(row,ext) {
    if(!row || !ext?.photo?.url || hud.querySelector('.replay-photo'))return;
    const card=el('figure','replay-photo',hud);card.hidden=true;
    const img=el('img','',card);img.src=ext.photo.url;img.alt=text.photoAlt;
    el('figcaption','',card,text.photoCaption);
    actors.push({update:t=>{card.hidden=!(t>=row.start+.5 && (live || t<schedule.total-schedule.outro));}});
  }
  const draw={read:drawRead,outline:drawOutline,rooms:drawRooms,openings:drawOpenings,
    furniture:drawFurniture,fixtures:drawFixtures,video:drawVideo,walk:drawWalk};
  for (const row of schedule.stages) draw[row.id]?.();
  drawExterior();
  const chipShown = new Set();
  let started = null, frozen = null, revealed = false, finished = false, last = -1;
  const state = {state: 'ready', stage: null, t: 0};
  // Actors set every opacity each frame, so the outro scales those values (WO-157 cut fixed in WO-159).
  function fade(f) { for (const m of materials) m.opacity *= f; }
  function finish() {
    if (finished) return; finished = true;
    if (!revealed) { revealed = true; onReveal?.(); }
    dispose(); state.state = 'finished'; onFinish?.();
  }
  function dispose() {
    scene.remove(group);
    group.traverse(o => { o.geometry?.dispose(); if (o.material) { o.material.map?.dispose(); o.material.dispose(); } });
    hud.remove(); viewport.classList.remove('replaying');
  }
  skip.addEventListener('click', finish);
  return {
    schedule, group, state, dispose,
    updateExterior(ext){if(live)drawExteriorPhoto(schedule.stages.filter(r=>r.id.startsWith('ext-')).at(-1),ext);},
    append(stage, exterior) {
      if(!live || rows[stage.id])return;
      const observed=[...Object.values(stages),stage];
      const measured=replaySchedule(observed).stages.at(-1);
      const start=schedule.stages.at(-1)?.end ?? schedule.intro;
      const row={...measured,start,end:start+measured.end-measured.start};
      rows[row.id]=row;stages[row.id]=stage;schedule.stages.push(row);
      schedule.total=row.end+schedule.outro;
      log.exterior=exterior;
      draw[row.id]?.();
      if(row.id.startsWith('ext-') && !schedule.stages.slice(0,-1).some(s=>s.id.startsWith('ext-')))drawExterior();
    },
    start(now = performance.now()) { started = now; state.state = 'playing'; },
    stop() { finish(); },
    // Checks only: hold the replay at a time so a slow software renderer can be captured there.
    hold(t) { frozen = t; },
    release() { if (frozen !== null) { started = performance.now() - frozen * 1000; frozen = null; } },
    update(now) {
      if (started === null || finished) return;
      const t = frozen ?? (now - started) / 1000; state.t = t;
      for (const a of actors) a.update?.(t);
      for (const a of actors) if (a.chip && t >= a.at && !chipShown.has(a.chip + a.at)) {
        chipShown.add(a.chip + a.at); const chip = el('span', '', chips, a.chip);
        while (chips.children.length > 7) chips.firstChild.remove(); void chip;
      }
      if (rows.read && t > rows.read.end + .5) chips.replaceChildren();
      const s = stageAt(schedule, t);
      if (s?.index !== last) {
        last = s?.index ?? -1; state.stage = s?.id ?? null;
        if (s) { const full = stages[s.id]; stageStep.textContent = `${s.index + 1} / ${schedule.stages.length} ${text.step}`; stageTitle.textContent = stageTitleFor(full,lang); stageText.textContent = describeStage(full,lang); clockSpeed.textContent = speedLabel(s.speed,lang); }
      }
      const ending = t >= schedule.total - schedule.outro;
      clockValue.textContent = formatClock(ending ? log.totalSeconds : realElapsed(schedule, t));
      if (ending) clockSpeed.textContent = text.withPrep;
      barFill.style.width = `${clamp01(t / schedule.total) * 100}%`;
      for (const l of labels) {
        const p = l.p.clone().project(camera), show = t >= l.at && p.z < 1 && p.z > -1;
        l.e.hidden = !show; if (show) { l.e.style.left = `${(p.x + 1) / 2 * viewport.clientWidth}px`; l.e.style.top = `${(1 - p.y) / 2 * viewport.clientHeight}px`; }
      }
      if(live){
        // Keep labels legible when a small viewport projects neighbouring rooms together.
        const placed=[];
        for(const {e} of labels){
          if(e.hidden)continue;
          const top=parseFloat(e.style.top);
          const box=e.getBoundingClientRect(), h=box.height+2;
          const dy=[0,h,-h].find(offset=>placed.every(r=>box.right+2<r.left || box.left>r.right+2 ||
            box.bottom+offset+2<r.top || box.top+offset>r.bottom+2));
          if(dy===undefined){e.hidden=true;continue;}
          if(dy)e.style.top=(top+dy)+'px';
          placed.push({left:box.left,right:box.right,top:box.top+dy,bottom:box.bottom+dy});
        }
        return;
      }
      if (t < schedule.intro) {
        if (caption.hidden) { caption.hidden = false; caption.replaceChildren(el('strong', '', null, log.title.split(' · ')[0]), el('p', '', null, text.intro(log)), el('p', '', null, text.compressed(formatDuration(log.totalSeconds,lang),formatDuration(schedule.total,lang)))); }
        stageBox.hidden = true;
      } else if (t < schedule.total - schedule.outro) { caption.hidden = true; stageBox.hidden = false; }
      else {
        if (!revealed) {
          revealed = true; onReveal?.(); stageBox.hidden = true;
          caption.hidden = false; caption.replaceChildren(el('strong', '', null, text.finished(log.final,formatDuration(log.totalSeconds,lang))), el('p', '', null, text.preparation), el('p', '', null, recordText(log.after,lang)), ...(log.exterior?.disclosure ? [el('p', '', null, text.outside+recordText(log.exterior.disclosure,lang))] : []));
          for (const l of labels) l.at = Infinity;
        }
        fade(clamp01(1 - (t - (schedule.total - schedule.outro)) / 1.5));
      }
      if (t >= schedule.total) finish();
    },
  };
}
