import { createServer } from 'node:http';
import { createReadStream } from 'node:fs';
import { realpath, stat } from 'node:fs/promises';
import { dirname, extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PRIVATE_EXTENSIONS } from './private-extensions.mjs';
import { MAX_BODY_BYTES, appendFeedback, createRateLimiter, validateFeedback } from './feedback-store.mjs';

// Serve built assets only. The Cloudflare tunnel connects to this loopback port.
const here = dirname(fileURLToPath(import.meta.url));
const root = await realpath(resolve(here, 'dist'));
// Feedback is written outside dist so it can never be served back.
const feedbackFile = resolve(here, '..', 'data', 'feedback', 'responses.jsonl');
const allowFeedback = createRateLimiter();
const mime = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.mp4': 'video/mp4',
  '.webm': 'video/webm', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8',
};
async function receiveFeedback(request, response) {
  const reply = (status, body) => {
    response.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    response.end(JSON.stringify(body));
  };
  if (!String(request.headers['content-type'] || '').startsWith('application/json')) return reply(415, { ok: false });
  const client = String(request.headers['cf-connecting-ip'] || request.socket.remoteAddress || 'unknown');
  if (!allowFeedback(client)) return reply(429, { ok: false, error: 'too many' });
  let size = 0; const chunks = [];
  try {
    for await (const chunk of request) {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) return reply(413, { ok: false });
      chunks.push(chunk);
    }
    const { record, error: problem } = validateFeedback(JSON.parse(Buffer.concat(chunks).toString('utf8')));
    if (problem) return reply(400, { ok: false, error: problem });
    if (!await appendFeedback(feedbackFile, record)) return reply(503, { ok: false });
    reply(201, { ok: true });
  } catch {
    if (!response.headersSent) reply(400, { ok: false });
  }
}

createServer(async (request, response) => {
  const error = (status, message) => {
    response.writeHead(status, { 'Content-Type': 'text/plain; charset=utf-8' });
    response.end(request.method === 'HEAD' ? undefined : message);
  };
  if (request.method === 'POST' && request.url === '/api/feedback') return receiveFeedback(request, response);
  if (!['GET', 'HEAD'].includes(request.method)) {
    response.setHeader('Allow', 'GET, HEAD');
    return error(405, 'Method not allowed');
  }
  try {
    const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    if (pathname.includes('\0') || pathname.split('/').some(part => part.startsWith('.'))) {
      return error(404, 'Not found');
    }
    // Defense in depth: the build already excludes these, but a stale copy must not leak.
    if (PRIVATE_EXTENSIONS.has(extname(pathname).toLowerCase())) return error(404, 'Not found');
    let file = resolve(root, `.${pathname}`);
    if (file !== root && !file.startsWith(root + sep)) return error(404, 'Not found');
    let info = await stat(file);
    if (info.isDirectory()) {
      file = resolve(file, 'index.html');
      info = await stat(file);
    }
    file = await realpath(file);
    if (!file.startsWith(root + sep) || !info.isFile()) return error(404, 'Not found');
    let start = 0, end = info.size - 1, status = 200;
    const headers = {
      'Content-Type': mime[extname(file).toLowerCase()] || 'application/octet-stream',
      'Accept-Ranges': 'bytes', 'Cache-Control': 'no-cache',
      'X-Content-Type-Options': 'nosniff',
    };
    if (request.headers.range) {
      const match = /^bytes=(\d*)-(\d*)$/.exec(request.headers.range);
      if (!match || (!match[1] && !match[2]) || !info.size) {
        response.setHeader('Content-Range', `bytes */${info.size}`);
        return error(416, 'Invalid range');
      }
      if (match[1]) {
        start = Number(match[1]);
        end = match[2] ? Math.min(Number(match[2]), end) : end;
      } else start = Math.max(0, info.size - Number(match[2]));
      if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start > end || start < 0) {
        response.setHeader('Content-Range', `bytes */${info.size}`);
        return error(416, 'Invalid range');
      }
      status = 206;
      headers['Content-Range'] = `bytes ${start}-${end}/${info.size}`;
    }
    headers['Content-Length'] = Math.max(0, end - start + 1);
    response.writeHead(status, headers);
    if (request.method === 'HEAD' || !info.size) return response.end();
    const stream = createReadStream(file, { start, end });
    stream.on('error', () => response.destroy());
    response.on('close', () => stream.destroy());
    stream.pipe(response);
  } catch (err) {
    if (response.headersSent) return response.destroy();
    error(err instanceof URIError ? 400 : 404, 'Not found');
  }
}).listen(4173, '127.0.0.1', () => {
  console.log('Home tour: http://127.0.0.1:4173/review.html');
});
