import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { byteRange, pipeRange } from './media.mjs';

test('single byte, suffix, open end and invalid ranges', () => {
  for (const [value, expected] of [
    ['0-0', [0, 0]], ['-3', [7, 9]], ['6-', [6, 9]], ['0-40', [0, 9]], ['-50', [0, 9]]
  ]) assert.deepEqual(Object.values(byteRange('bytes=' + value, 10)), expected);
  for (const r of ['bytes=-0','bytes=10-', 'bytes=8-3']) assert.equal(byteRange(r, 10), false);
  for (const r of [null, '', 'bytes=-', 'chars=2-7','bytes=0-1,3-5']) assert.equal(byteRange(r, 10), null);
});

test('cross-chunk slices and exact boundary bytes', async () => {
  for (const [a,b] of [[0,0],[2,4],[3,5],[0,6],[6,6]]) {
    const buf = new TextEncoder().encode('abcdefg');
    const body = new ReadableStream({ start(c) {
      c.enqueue(buf.slice(0,3)); c.enqueue(buf.slice(3,6)); c.enqueue(buf.slice(6)); c.close();
    }});
    const { readable, writable } = new TransformStream();
    const done = pipeRange(body, writable, a, b);
    assert.equal(await new Response(readable).text(), 'abcdefg'.slice(a, b + 1));
    await done;
  }
});

test('pass through full body and upstream errors, advertise 416 length', async () => {
  const run = (range, status = 200, extra = {}) => worker.fetch(
    new Request('https://example.org/ocean.mp4', { headers: {Range: range, ...extra} }),
    { ASSETS: { fetch: () => new Response('abc', { status, headers: {'Content-Length':'3'} }) } });
  assert.equal((await run('bytes=0-1', 404)).status, 404);
  assert.equal((await run('bytes=0-1', 206)).status, 206);
  assert.equal(await (await run('bytes=0-1', 200, {'If-Range':'"other"'})).text(), 'abc');
  const bad = await run('bytes=4-');
  assert.equal(bad.status, 416);
  assert.equal(bad.headers.get('Content-Range'), 'bytes */3');
});

test('the size ledger serves an origin stream that has no Content-Length', async () => {
  const req = new Request('https://example.org/ocean.mp4', {headers: {Range:'bytes=99999999-'}});
  const res = await worker.fetch(req, {ASSETS: {fetch: () => new Response('abc')}});
  assert.equal(res.status, 416);
  assert.match(res.headers.get('Content-Range'), /^bytes \*\/[1-9]\d+$/);
});
