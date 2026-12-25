import { parseArgs } from 'node:util';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdir, rename, unlink, writeFile } from 'node:fs/promises';
import { performance } from 'node:perf_hooks';
import { startLab, stageDirectory, shotBook } from './server.mjs';
import { chooseShot, frameName, frameRange } from './src/contract.js';

const options = Object.fromEntries(
  ['stage','out','shot','start','end','chrome','angle','samples','shadow','exposure','warmup','height']
    .map(k => [k, { type: 'string' }]),
);
const { values: args } = parseArgs({ options: {
  ...options, 'no-paving': { type: 'boolean' }, 'no-spill': { type: 'boolean' }, 'no-ao': { type: 'boolean' }, help: { type: 'boolean' },
} });
if (args.help) {
  console.log([
    'node render.mjs --stage ../stage --shot bay --start 0 --end 1 --out ./renders/bay',
    '  --end is exclusive. Frame numbers are retained. The default range is the whole shot.',
    '  --height 720|1080 (720)   Capture buffers only. Keep the original 720p shot book.',
    '  --samples 1|2|4|8|16 (4)  --shadow 0|1024|2048|4096|8192 (4096)',
    '  --exposure 1  --warmup 2  --no-ao  --no-spill  --no-paving  --chrome /path/to/chrome  --angle vulkan',
  ].join('\n'));
  process.exit(0);
}
if (!args.out || !args.shot) throw new Error('Required: --shot ID --out DIRECTORY. See --help.');
const height = Number(args.height ?? 720);
if (![720, 1080].includes(height)) throw new Error('Expected --height 720 or 1080');
const width = height * 16 / 9;
const stage = await stageDirectory(args.stage);
const shot = chooseShot(await shotBook(stage), args.shot);
const { start, end } = frameRange(shot.frames.length, Number(args.start ?? 0),
  Number(args.end ?? shot.frames.length));
const warmup = Number(args.warmup ?? 2);
if (!Number.isInteger(warmup) || warmup < 1 || warmup > 64) throw new Error('Expected 1..64 warm-up passes');
const directory = resolve(args.out);
await mkdir(directory, { recursive: true });

async function launch() {
  const { chromium } = await import('playwright-core');
  const flags = ['--enable-gpu', '--disable-software-rasterizer', '--force-color-profile=srgb'];
  if (args.angle === 'vulkan') flags.push('--use-angle=vulkan', '--enable-features=Vulkan');
  else if (args.angle !== undefined) throw new Error('Use --angle vulkan or omit --angle');
  const executablePath = args.chrome || process.env.CHROME_PATH;
  const candidates = executablePath ? [{ executablePath }] : [{ channel: 'chrome' }, { channel: 'msedge' }];
  const errors = [];
  for (const entry of candidates) {
    try {
      return await chromium.launch({ ...entry, headless: true, args: flags });
    } catch (error) {
      errors.push(error.message.split('\n')[0]);
    }
  }
  throw new Error('Unable to open a hardware Chrome/Edge. Pass --chrome. ' + errors.join(' / '));
}

let expected = start;
async function acceptFrame(number, data) {
  const png = data.subarray(0,8).toString('hex') === '89504e470d0a1a0a';
  if (number !== expected || number >= end) throw new Error('Unexpected frame ' + number);
  if (data.length < 48 || !png || data.readUInt32BE(16) !== width || data.readUInt32BE(20) !== height ||
      data[24] !== 8 || data.subarray(-8,-4).toString('ascii') !== 'IEND') {
    throw new Error('Invalid PNG ' + number);
  }
  const file = join(directory, frameName(number));
  const temp = file + '.' + process.pid + '.tmp';
  try {
    await writeFile(temp, data);
    await rename(temp, file);
  } finally {
    await unlink(temp).catch(() => {});
  }
  expected++;
}

const lab = await startLab(stage, { acceptFrame });
let browser;
try {
  browser = await launch();
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  const url = new URL(lab.address);
  for (const [key, value] of Object.entries({
    capture: '1', shot: args.shot, samples: args.samples ?? 4, shadow: args.shadow ?? 4096,
    exposure: args.exposure ?? 1, paving: args['no-paving'] ? 0 : 1,
    ao: args['no-ao'] ? 0 : 1, spill: args['no-spill'] ? 0 : 1,
  })) url.searchParams.set(key, value);
  await page.route('**/*', route => {
    const target = new URL(route.request().url());
    if (target.origin !== url.origin) return route.abort();
    // Only this capture page opts into the FHD adapter. The unmodified player
    // still validates the original shot book and owns the exposure and camera.
    if (height === 1080 && target.pathname === '/src/renderer.js' && !target.search) {
      return route.fulfill({
        path: fileURLToPath(new URL('./capture-fhd.js', import.meta.url)),
        contentType: 'text/javascript',
      });
    }
    return route.continue();
  });
  page.on('pageerror', error => console.error('Browser: ' + error.message));
  page.on('console', msg => {
    if (['error', 'warning'].includes(msg.type())) console.warn(msg.text().slice(0, 2000));
  });
  await page.goto(url.href, { waitUntil: 'domcontentloaded', timeout: 120_000 });
  const info = await page.evaluate(async () => (await window.labReady).info);
  console.log(JSON.stringify({ shot: shot.id, start, end, ...info, width, height }));
  await page.evaluate(async ([first, count]) => {
    const lab = await window.labReady;
    for (let i = 0; i < count; i++) lab.render(first);
  }, [start, warmup]);
  const t0 = performance.now();
  for (let frame = start; frame < end; frame++) {
    await page.evaluate(async ([i, target]) => (await window.labReady).write(i, target),
      [frame, lab.upload]);
    if (expected !== frame + 1) throw new Error('Frame not persisted: ' + frame);
    if (frame === start || frame + 1 === end || (frame + 1 - start) % 30 === 0) {
      console.log(frameName(frame) + ' saved (' + (frame - start + 1) + '/' + (end - start) + ')');
    }
  }
  console.log('Capture + PNG write: ' + ((performance.now() - t0)/1000).toFixed(2) + ' s');
} finally {
  await browser?.close().catch(() => {});
  await lab.close();
}
