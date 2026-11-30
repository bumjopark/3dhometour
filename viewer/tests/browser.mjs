// First-screen smoke test against a running viewer (VIEWER_URL, default local).
// Checks the real default entry, not a synthetic home: the first catalog home
// loads without page errors, every room button exists, a room button moves the
// camera to that room, and the phone width has no horizontal overflow.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import { mkdir, writeFile, access } from 'node:fs/promises';
import { homedir } from 'node:os';

const baseURL = (process.env.VIEWER_URL || 'http://127.0.0.1:4173').replace(/\/$/, '');
const candidates = [process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
  `${homedir()}/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome`].filter(Boolean);
let executablePath;
for (const path of candidates) { try { await access(path); executablePath = path; break; } catch {} }
const browser = await chromium.launch({ headless: true, executablePath, args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
const errors = []; page.on('pageerror', e => errors.push(String(e)));
const checks = [];
const snap = () => page.evaluate(() => { const s = window.spatialLab.snapshot(); return { room: s.selectedRoom, position: s.position, frames: s.frames, canOccupy: s.canOccupy }; });
await mkdir('test-results', { recursive: true });
try {
  const catalog = await (await fetch(baseURL + '/homes/index.json')).json();
  const first = (Array.isArray(catalog) ? catalog : catalog.homes)[0];
  const home = await (await fetch(baseURL + '/' + String(first.url ?? `homes/${first.id}.json`).replace(/^\.\//, ''))).json();
  await page.goto(baseURL + '/', { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction(() => window.spatialLab?.snapshot().frames > 3, undefined, { timeout: 120000 });
  let s = await snap(); assert.ok(s.canOccupy); checks.push(`default entry loads ${home.id} at a walkable position`);
  await page.click('#walk');
  const buttons = await page.locator('.room-button').count();
  assert.equal(buttons, home.rooms.length); checks.push(`${buttons} room buttons for ${home.rooms.length} rooms`);
  const target = home.rooms.find(r => r.id !== s.room) ?? home.rooms[0];
  await page.click(`.room-button[data-room="${target.id}"]`); await page.waitForTimeout(1500);
  s = await snap(); assert.equal(s.room, target.id); assert.ok(s.canOccupy); checks.push(`room button moves to ${target.id}`);
  await page.setViewportSize({ width: 390, height: 844 }); await page.waitForTimeout(500);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false); checks.push('phone width without horizontal overflow');
  assert.deepEqual(errors, []);
  const report = { testedAt: new Date().toISOString(), baseURL, firstHome: home.id, checks, errors, limitation: 'SwiftShader software rendering; not a real GPU performance or visual-quality check.' };
  await writeFile('test-results/browser-results.json', JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
} finally { await browser.close(); }
