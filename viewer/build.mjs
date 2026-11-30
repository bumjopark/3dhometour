import { build, context } from 'esbuild';
import { createHash } from 'node:crypto';
import { cp, mkdir, readdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { basename, dirname, extname, resolve } from 'node:path';
import { PRIVATE_EXTENSIONS } from './private-extensions.mjs';
import { existsSync } from 'node:fs';

const reviewArgument = process.argv.find(arg => arg.startsWith('--review-pages-only='));
if (reviewArgument) {
  if (process.argv.includes('--serve')) throw Error('Review-only build cannot serve');
  if (!existsSync('review-build.mjs')) throw Error('Review pages are unavailable in this package');
  const {buildReviewPages} = await import('./review-build.mjs');
  console.log(JSON.stringify(await buildReviewPages(reviewArgument.split('=')[1])));
} else {

// The deployed site is public: source archives and redistributed source videos stay local.
const listedOnly = (await readFile('public/index.html', 'utf8')).includes(' data-listed-homes-only>');
// The release checkout also holds regression fixtures. Only catalogued home files belong in its web root.
const homeDir = resolve('public/homes');
const replayDir = resolve('public/replay');
const homeFiles = new Set(['index.json']);
if (listedOnly) {
  const homes = JSON.parse(await readFile('public/homes/index.json', 'utf8'));
  for (const home of homes) homeFiles.add(home.id + '.json');
}
const publicOnly = (source) => {
  if (PRIVATE_EXTENSIONS.has(extname(source).toLowerCase())) return false;
  const dir = resolve(dirname(source));
  if (listedOnly && (dir === homeDir || (dir === replayDir && extname(source) === '.json'))) {
    return homeFiles.has(basename(source));
  }
  return true;
};
const serve = process.argv.includes('--serve');

// The CDN gives CSS/JS a browser lifetime of hours, so a plain reload can keep an old
// stylesheet. Pages are revalidated, so each page names its local assets by content hash.
async function versionPageAssets(dir) {
  for (const page of (await readdir(dir)).filter((name) => name.endsWith('.html'))) {
    const html = await readFile(`${dir}/${page}`, 'utf8');
    const hashes = new Map();
    for (const [, path] of html.matchAll(/(?:href|src)="\.\/([\w./-]+\.(?:css|js))"/g)) {
      hashes.set(path, createHash('sha256').update(await readFile(`${dir}/${path}`)).digest('hex').slice(0, 10));
    }
    await writeFile(`${dir}/${page}`, html.replace(/((?:href|src)="\.\/)([\w./-]+\.(?:css|js))"/g,
      (match, prefix, path) => `${prefix}${path}?v=${hashes.get(path)}"`));
  }
}
// A full build is assembled beside the live directory and swapped in, so the running
// server never serves a half-copied tree and files removed from public/ do not linger.
const out = serve ? 'dist' : 'dist.next';
if (!serve) await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });
await cp('public', out, { recursive: true, filter: publicOnly });
await mkdir(`${out}/licenses`, { recursive: true });
await cp('node_modules/three/LICENSE', `${out}/licenses/three.txt`);
await cp('node_modules/@sparkjsdev/spark/LICENSE', `${out}/licenses/spark.txt`);
const options = { entryPoints: ['src/main.js', ...(existsSync('src/experiments.js') ? ['src/experiments.js'] : []), 'src/live.js'], bundle: true, splitting: true,
  format: 'esm', outdir: `${out}/assets`, minify: true, sourcemap: true,
  target: ['es2022'], logLevel: 'info' };
if (serve) {
  const ctx = await context(options);
  await ctx.watch();
  const server = await ctx.serve({ servedir: 'dist', host: '127.0.0.1', port: 4173 });
  console.log(`Local: http://127.0.0.1:${server.port}`);
} else {
  await build(options);
  await versionPageAssets(out);
  await rm('dist.prev', { recursive: true, force: true });
  await rename('dist', 'dist.prev').catch((error) => { if (error.code !== 'ENOENT') throw error; });
  await rename(out, 'dist');
  await rm('dist.prev', { recursive: true, force: true });
}
}
