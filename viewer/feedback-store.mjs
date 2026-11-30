import { appendFile, mkdir, stat } from 'node:fs/promises';
import { dirname } from 'node:path';

// Visitor feedback for the value test. Only the fixed choices and a short comment are kept:
// no IP address, user agent or contact detail is stored.
export const CHOICES = {
  useful: ['walk', 'overview', 'plan', 'size', 'photo', 'video'],
  lacking: ['photo_quality', 'missing_rooms', 'controls', 'speed', 'unclear', 'other'],
  would_use: ['yes', 'maybe', 'no'],
  searching: ['now', 'recent', 'no'],
  device: ['pc', 'mobile'],
  homes: ['pyeongchon84b', 'suwon84a', 'suwon84aot', 'woomioryong84a'],
};
const KEYS = new Set(['helpful', 'useful', 'lacking', 'would_use', 'searching', 'device', 'homes_tried', 'comment', 'elapsed_s']);
export const MAX_BODY_BYTES = 4096;

export function validateFeedback(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body)) return { error: 'body must be an object' };
  const unknown = Object.keys(body).filter(key => !KEYS.has(key));
  if (unknown.length) return { error: `unknown field ${unknown[0]}` };
  if (!Number.isInteger(body.helpful) || body.helpful < 1 || body.helpful > 5) return { error: 'helpful must be 1-5' };
  const subset = (value, allowed, field) => {
    if (value === undefined) return [];
    if (!Array.isArray(value) || value.length > allowed.length || value.some(v => !allowed.includes(v))) throw new Error(field);
    return [...new Set(value)];
  };
  const one = (value, allowed, field) => {
    if (value === undefined || value === null) return null;
    if (!allowed.includes(value)) throw new Error(field);
    return value;
  };
  try {
    const comment = body.comment ?? '';
    if (typeof comment !== 'string' || comment.length > 800) throw new Error('comment');
    const elapsed = body.elapsed_s ?? null;
    if (elapsed !== null && (!Number.isInteger(elapsed) || elapsed < 0 || elapsed > 86400)) throw new Error('elapsed_s');
    return { record: {
      helpful: body.helpful,
      useful: subset(body.useful, CHOICES.useful, 'useful'),
      lacking: subset(body.lacking, CHOICES.lacking, 'lacking'),
      would_use: one(body.would_use, CHOICES.would_use, 'would_use'),
      searching: one(body.searching, CHOICES.searching, 'searching'),
      device: one(body.device, CHOICES.device, 'device'),
      homes_tried: subset(body.homes_tried, CHOICES.homes, 'homes_tried'),
      comment: comment.trim(),
      elapsed_s: elapsed,
    } };
  } catch (err) {
    return { error: `invalid ${err.message}` };
  }
}

// Sliding-window limit per client key (the tunnel's CF-Connecting-IP); the key is never written to disk.
export function createRateLimiter({ limit = 5, windowMs = 10 * 60 * 1000 } = {}) {
  const hits = new Map();
  return (key, now = Date.now()) => {
    const recent = (hits.get(key) || []).filter(t => now - t < windowMs);
    if (recent.length >= limit) { hits.set(key, recent); return false; }
    recent.push(now); hits.set(key, recent);
    if (hits.size > 10000) hits.clear();
    return true;
  };
}

export async function appendFeedback(file, record, { maxBytes = 2 * 1024 * 1024, now = new Date() } = {}) {
  await mkdir(dirname(file), { recursive: true });
  const size = await stat(file).then(s => s.size, () => 0);
  if (size > maxBytes) return false;
  await appendFile(file, JSON.stringify({ received_at: now.toISOString(), ...record }) + '\n', { mode: 0o600 });
  return true;
}
