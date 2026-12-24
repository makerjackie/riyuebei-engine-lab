// The sole coordinate conversion here is from unorm8 to linear colour in
// the vertex shader. Positions, winding, UVs and camera vectors stay untouched.
export const SEA_LEVEL = -2.35;
export const NEAR = 0.25;
export const FAR = 30_000;
export const STRIDE = 36;

function check(value, message) {
  if (!value) throw new Error(message);
}

export function stageUrl(path) {
  check(typeof path === 'string' && path.length > 0, 'Missing asset path');
  const pieces = path.split('/');
  check(pieces.every(part => part && part !== '..' && part !== '.' && !/[\\:\0]/.test(part)),
    'Unsafe stage path: ' + path);
  return '/stage/' + pieces.map(encodeURIComponent).join('/');
}

export function chooseShot(book, shotId) {
  check(book?.version === 1 && Array.isArray(book.shots), 'Unsupported shots.json');
  check(book.width === 1280 && book.height === 720 && book.fps === 30, 'Expected 1280×720 @ 30');
  const shot = shotId ? book.shots.find(item => item.id === shotId) : book.shots[0];
  check(shot, 'Unknown shot "' + shotId + '". Available: ' + book.shots.map(s => s.id).join(', '));
  const vector = p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
  check(vector(shot.sun) && Math.hypot(...shot.sun) > 0 && vector(shot.sunColor) && vector(shot.haze)
    && [shot.skyGain, shot.night, shot.fog].every(Number.isFinite), 'Invalid lighting');
  stageUrl(shot.sky);
  check(Array.isArray(shot.frames) && shot.frames.length > 0, 'No frames in ' + shot.id);
  for (const [i, f] of shot.frames.entries()) {
    check(vector(f.eye) && vector(f.target) && f.vfov > 0 && f.vfov < 179 && Number.isFinite(f.time),
      'Invalid camera at frame ' + i);
  }
  return shot;
}

export function frameRange(count, start = 0, end = count) {
  check(Number.isInteger(start) && Number.isInteger(end) && start >= 0 && start < end && end <= count,
    'Invalid capture range [' + start + ', ' + end + ') for ' + count + ' frames');
  return { start, end };
}

export const frameName = i => String(i).padStart(5, '0') + '.png';

export function meshViews(binary, mesh) {
  const { offset, vertices, indices } = mesh;
  const id = mesh.label || mesh.id;
  const fail = message => 'Bad mesh ' + id + ': ' + message;
  check([offset, vertices, indices].every(n => Number.isSafeInteger(n) && n >= 0)
    && offset % 4 === 0 && indices % 3 === 0, fail('alignment or counts'));
  const triangles = offset + vertices * STRIDE;
  const end = triangles + indices * 4;
  check(end <= binary.byteLength, fail('truncated vertex/index buffer'));
  const index = new Uint32Array(binary, triangles, indices);
  for (let i = 0; i < indices; i++) {
    if (index[i] >= vertices) throw new Error(fail('index out of range'));
  }
  // Do not bind the packed tag as an alpha component. Several fx values are
  // small enough to make a perfectly opaque mesh vanish if used as opacity.
  const raw = new Uint8Array(binary, offset, vertices * STRIDE);
  const colour = new Uint8Array(vertices * 3);
  for (let i = 0, p = 32; i < colour.length; i += 3, p += STRIDE) {
    colour[i] = raw[p];
    colour[i + 1] = raw[p + 1];
    colour[i + 2] = raw[p + 2];
  }
  return { floats: new Float32Array(binary, offset, vertices * 9), index, colour };
}

export async function resource(path, type = 'json') {
  const response = await fetch(stageUrl(path));
  if (!response.ok) throw new Error(path + ': HTTP ' + response.status);
  return response[type]();
}
