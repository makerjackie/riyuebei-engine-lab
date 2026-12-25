// SPDX-License-Identifier: MIT
import sizes from './lengths.json' with { type: 'json' };

// Return at most one byte range. Never buffer an entire reel in a Worker isolate.
export function byteRange(header, length) {
  const m = /^bytes=(\d*)-(\d*)$/i.exec(header?.trim());
  if (!m || !(m[1] || m[2])) return null; // ignore malformed or multipart requests
  const start = m[1] ? Number(m[1]) : Math.max(0, length - Number(m[2]));
  const end = m[1] && m[2] ? Math.min(length - 1, Number(m[2])) : length - 1;
  return start >= length || start > end ? false : { start, end };
}

export async function pipeRange(body, output, start, end) {
  const reader = body.getReader(), writer = output.getWriter();
  let pos = 0;
  try {
    while (pos <= end) {
      const { value, done } = await reader.read();
      if (done) throw new Error('Short reel');
      const next = pos + value.byteLength;
      if (next > start) {
        await writer.write(value.subarray(Math.max(0, start - pos), end + 1 - pos));
      }
      pos = next;
    }
    await writer.close();
  } catch (error) {
    await writer.abort(error).catch(() => {});
  } finally {
    await reader.cancel().catch(() => {});
  }
}

export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (!path.endsWith('.mp4') || !['GET', 'HEAD'].includes(request.method))
      return env.ASSETS.fetch(request);
    const response = await env.ASSETS.fetch(request);
    if (response.status !== 200) return response;
    const headers = new Headers(response.headers);
    const length = Number(headers.get('Content-Length')) || sizes[path];
    if (!Number.isSafeInteger(length) || length <= 0 || (headers.has('Content-Encoding') && headers.get('Content-Encoding') !== 'identity')) return response;
    headers.set('Accept-Ranges', 'bytes');
    headers.set('X-Reel-Bytes', String(length));
    headers.set('Cache-Control', 'public, max-age=900, no-transform');
    const range = byteRange(request.headers.get('Range'), length);
    const check = request.headers.get('If-Range');
    if (range === null || request.method === 'HEAD' || (check && check !== headers.get('ETag')))
      return new Response(response.body, { headers });
    if (!range) {
      await response.body.cancel();
      return new Response(null, { status: 416, headers: {
        'Content-Range': 'bytes */' + length, 'Accept-Ranges': 'bytes'
      }});
    }
    const { start, end } = range;
    headers.set('Content-Range', 'bytes ' + start + '-' + end + '/' + length);
    headers.delete('Content-Length');
    const { readable, writable } = new FixedLengthStream(end - start + 1);
    // The reader supplies backpressure and cancellation if the player seeks again.
    void pipeRange(response.body, writable, start, end);
    return new Response(readable, { status: 206, headers });
  }
};
