import test from 'node:test';
import assert from 'node:assert/strict';
import { gzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import { decodeBakedPayload } from '../src/baked-mesh.js';

const buffer=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
test('lossless baked transfer retains the exact reviewed GLB and rejects corruption',async()=>{
  const raw=Buffer.from('glTF'+('unchanged geometry, UV and image bytes;'.repeat(1000)));
  const packed=gzipSync(raw),payload=buffer(packed);
  const spec={encoding:'gzip',encodedBytes:packed.length,decodedBytes:raw.length,encodedSha256:createHash('sha256').update(packed).digest('hex')};
  assert.deepEqual(Buffer.from(await decodeBakedPayload(spec,payload)),raw);
  assert.equal(await decodeBakedPayload({},payload),payload);
  await assert.rejects(decodeBakedPayload({...spec,encodedSha256:'0'.repeat(64)},payload),/Compressed/);
  await assert.rejects(decodeBakedPayload({...spec,decodedBytes:1},payload),/Decoded/);
  await assert.rejects(decodeBakedPayload({...spec,encoding:'unknown'},payload),/Unsupported/);
});
