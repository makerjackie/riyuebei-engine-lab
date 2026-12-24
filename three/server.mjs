import { createServer } from 'node:http';
import { readFile, realpath, stat } from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import { pipeline } from 'node:stream/promises';
import { dirname, extname, isAbsolute, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomBytes } from 'node:crypto';

const here = dirname(fileURLToPath(import.meta.url));
const vendor = join(here, 'node_modules', 'three');
const files = new Map([
  ['/', join(here, 'index.html')],
  ['/screen.css', join(here, 'screen.css')],
  ['/engine/three.module.js', join(vendor, 'build', 'three.module.js')],
  ['/engine/three.core.js', join(vendor, 'build', 'three.core.js')],
  ['/engine/HDRLoader.js', join(vendor, 'examples', 'jsm', 'loaders', 'HDRLoader.js')],
]);
const mime = {
  '.html':'text/html; charset=utf-8', '.css':'text/css; charset=utf-8',
  '.js':'text/javascript; charset=utf-8', '.json':'application/json',
  '.png':'image/png', '.jpg':'image/jpeg', '.jpeg':'image/jpeg',
  '.webp':'image/webp', '.avif':'image/avif',
  '.bin':'application/octet-stream', '.hdr':'image/vnd.radiance',
};

export async function stageDirectory(argument) {
  const stage = await realpath(argument ? resolve(argument) : join(here, '..', 'stage'));
  await Promise.all(['scene.json', 'shots.json'].map(name => stat(join(stage, name))));
  return stage;
}

export async function shotBook(stage) {
  const raw = await readFile(join(stage, 'shots.json'), 'utf8');
  return JSON.parse(raw.replace(/^\uFEFF/, ''));
}

async function source(stage, path) {
  if (files.has(path)) return files.get(path);
  if (/^\/src\/[a-z-]+\.js$/.test(path)) return join(here, path);
  if (!path.startsWith('/stage/')) return;
  const name = decodeURIComponent(path.slice(7));
  if (/[\\:\0]/.test(name) || name.split('/').some(s => !s || s.startsWith('.'))) return;
  if (!/^\.(bin|json|png|jpe?g|webp|avif|hdr)$/.test(extname(name).toLowerCase())) return;
  const file = await realpath(join(stage, name));
  const inside = relative(stage, file);
  if (isAbsolute(inside) || inside.startsWith('..' + sep) || inside === '..') return;
  return file;
}

// The only writable endpoint belongs to a single CLI job. The browser has no
// way to choose a filename. The output path is owned by the Node process.
export async function startLab(stage, { port = 0, acceptFrame } = {}) {
  const upload = '/capture/' + randomBytes(18).toString('hex');
  let host;
  const server = createServer(async (req, res) => {
    const stop = (status, message) => { res.writeHead(status); res.end(message); };
    try {
      if (req.headers.host !== host) return stop(403, 'Local origin only');
      const path = new URL(req.url, 'http://' + host).pathname;
      if (acceptFrame && req.method === 'POST' && path === upload) {
        if (req.headers.origin !== 'http://' + host || req.headers['content-type'] !== 'image/png') {
          return stop(403, 'Unexpected upload');
        }
        const chunks = [];
        let bytes = 0;
        for await (const chunk of req) {
          bytes += chunk.length;
          if (bytes > 8 * 1024 * 1024) return stop(413, 'PNG too large');
          chunks.push(chunk);
        }
        await acceptFrame(Number(req.headers['x-frame']), Buffer.concat(chunks));
        return stop(204);
      }
      if (req.method !== 'GET') return stop(405, 'GET only');
      if (path === '/favicon.ico') return stop(204);
      const file = await source(stage, path);
      if (!file) return stop(404, 'Not found');
      const info = await stat(file);
      if (!info.isFile()) return stop(404, 'Not found');
      res.writeHead(200, {
        'Content-Type': mime[extname(file).toLowerCase()],
        'Content-Length': info.size,
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'no-referrer',
        'Cross-Origin-Resource-Policy': 'same-origin',
        'Cache-Control': 'no-store',
      });
      await pipeline(createReadStream(file), res);
    } catch (e) {
      if (res.headersSent) return res.destroy();
      if (e.code === 'ENOENT') return stop(404, 'Not found');
      if (e instanceof URIError) return stop(400, 'Bad path');
      console.error(e.message);
      stop(500, 'Server error');
    }
  });
  await new Promise((ok, fail) => {
    server.once('error', fail);
    server.listen(port, '127.0.0.1', ok);
  });
  host = '127.0.0.1:' + server.address().port;
  return {
    address: 'http://' + host + '/', upload,
    close: () => new Promise(resolve => {
      server.close(resolve);
      server.closeAllConnections();
    }),
  };
}
