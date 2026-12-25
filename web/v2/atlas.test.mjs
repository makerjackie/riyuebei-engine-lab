import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { center, draw, Editions, frameAt, plan, posterIndex, Reel } from './atlas.mjs';

test('same source crop for every quadrant, both orders of every pair and every zoom', () => {
  for (const scale of [1, 2, 3, 4]) for (const x of [-1, .37, .5, .71, 1.2]) for (const y of [-1, .51, 2]) {
    const view = center(scale, x, y);
    const args = [view, 2560, 1440, 1600, 900];
    const grid = plan('grid', null, ...args);
    for (const i of grid.keys()) {
      const [u, v, w, h, dx, dy, dw, dh] = grid[i];
      const localX = u - 1280 * (i % 2), localY = v - 720 * (i >> 1);
      assert.ok(localX >= -1e-9 && localX + w <= 1280 + 1e-9);
      assert.ok(localY >= -1e-9 && localY + h <= 720 + 1e-9);
      assert.ok(Math.abs(localX - grid[0][0]) < 1e-9);
      assert.ok(Math.abs(localY - grid[0][1]) < 1e-9);
      assert.deepEqual([dx, dy, dw, dh], [800 * (i % 2), 450 * (i >> 1), 800, 450]);
      const single = plan('single', [i], ...args);
      assert.deepEqual(single, [[u, v, w, h, 0, 0, 1600, 900]]);
      for (const j of grid.keys()) if (i !== j)
        assert.deepEqual(plan('split', [i, j], ...args), [...single, ...plan('single', [j], ...args)]);
    }
  }
});

test('split clips one complete view without stretching it to the seam', () => {
  globalThis.devicePixelRatio = 2;
  const ops = [];
  const context = Object.fromEntries(['drawImage','save','beginPath','rect','clip','restore']
    .map(name => [name, (...args) => ops.push([name, ...args])]));
  const canvas = { clientWidth: 1920, getContext: () => context };
  const frame = { videoWidth: 2560, videoHeight: 1440 };
  draw(canvas, frame, 'split', [2, 1], center(2, .5, .5), .25);
  assert.deepEqual(ops, [
    ['drawImage', frame, 320, 900, 640, 360, 0, 0, 2560, 1440],
    ['save'], ['beginPath'], ['rect', 640, 0, 1920, 1440], ['clip'],
    ['drawImage', frame, 1600, 180, 640, 360, 0, 0, 2560, 1440], ['restore']
  ]);
});

test('30 fps, nonzero first frame, absolute poster and end-of-track clamping', () => {
  for (const first of [0, 37, 100]) for (const frames of [1, 37, 60, 300]) {
    assert.equal(posterIndex({ frames, first }), Math.floor(frames / 2));
    assert.equal(posterIndex({ frames, first, posterFrame: first + frames - 1 }), frames - 1);
    for (let i = 0; i < frames; i++) {
      assert.equal(frameAt(i / 30 - 1e-6, frames), i);
      assert.equal(frameAt((i + .35) / 30, frames), i);
    }
    assert.equal(frameAt(frames / 30, frames), frames - 1);
  }
});

class FakeVideo extends EventTarget {
  readyState = 0;
  paused = true;
  videoWidth = 2560;
  videoHeight = 1440;
  duration = 2;
  setAttribute() {}
  removeAttribute() {}
  remove() {}
  pause() { this.paused = true; }
  play() { this.paused = false; this.fire('playing'); return Promise.resolve(); }
  load() {}
  fire(event) { this.dispatchEvent(new Event(event)); }
  requestVideoFrameCallback(callback) { this.callback = callback; return 1; }
  cancelVideoFrameCallback() { this.callback = null; }
  decode() {
    this.readyState = 1;
    this.fire('loadedmetadata');
    this.readyState = 2;
    this.fire('seeked');
  }
}

function setup() {
  globalThis.Image = class { naturalWidth = 2560; naturalHeight = 1440; };
  globalThis.document = { createElement: () => new FakeVideo() };
  const shot = {
    frames: 60, first: 42, native: { image: 'n.webp', video: 'n.mp4' },
    base: { image: 'b.webp', video: 'b.mp4' }
  };
  const renders = [];
  const reel = new Reel({
    render: () => renders.push(reel.current),
    controls() {}, status() {}, attach() {}
  });
  reel.load(shot, 'native');
  return { reel, shot, renders };
}

test('poster survives until the first decoded video frame, changing edition preserves timestamp and intent', () => {
  const { reel, shot, renders } = setup();
  const image = reel.image;
  image.onload();
  reel.toggle();
  assert.equal(reel.pos, 0);
  assert.deepEqual(renders, [image]);
  const first = reel.video;
  first.decode();
  assert.equal(first.paused, false);
  assert.equal(renders.at(-1), first);
  first.callback(0, { mediaTime: 13 / 30 });
  assert.equal(reel.pos, 13);
  reel.load(shot, 'base');
  assert.ok(first.paused);
  const second = reel.video;
  first.fire('error');
  reel.image.onload();
  assert.equal(renders.at(-1), first);
  second.decode();
  assert.equal(reel.pos, 13);
  assert.equal(renders.at(-1), second);
  assert.equal(second.paused, false);
  reel.request(12);
  second.fire('seeked');
  assert.equal(second.paused, true);
  assert.equal(reel.pos, 12);
  assert.ok(renders.every(Boolean));
});

test('late poster loads cannot replace the next shot, invalid motion falls back to its own still', () => {
  const { reel, shot, renders } = setup();
  const old = reel.image;
  reel.load({ ...shot }, 'base');
  old.onload();
  assert.equal(renders.length, 0);
  reel.image.onload();
  reel.request(59);
  reel.video.videoWidth = 1280;
  reel.video.decode();
  assert.equal(reel.video, null);
  assert.equal(reel.current, reel.image);
  assert.equal(reel.pos, 30);
  assert.equal(reel.playing, false);
  assert.match(reel.warning, /尺寸/);
});

test('before and after show the identical engine and coordinates, including after swapping sides', async () => {
  globalThis.devicePixelRatio = 1;
  globalThis.Image = class {
    naturalWidth = 2560;
    naturalHeight = 1440;
    async decode() {}
  };
  const ops = [];
  const context = {
    drawImage(image, ...rect) { ops.push([image.src, ...rect]); },
    save() {}, beginPath() {}, rect(...bounds) { ops.push(bounds); }, clip() {}, restore() {}
  };
  const canvas = { clientWidth: 1280, getContext: () => context };
  const wipe = new Editions();
  const shot = { first: 51, frames: 60, posterFrame: 81, base: { image: 'first' }, native: { image: 'second' } };
  assert.equal(await wipe.load(shot), true);
  for (const engine of [0, 1, 2, 3]) for (const reversed of [true, false]) {
    const view = center(3, .72, .4);
    wipe.reversed = reversed;
    wipe.paint(canvas, engine, view, .375);
    const [rect] = plan('single', [engine], view, 2560, 1440, 1280, 720);
    assert.deepEqual(ops.splice(0), [
      [reversed ? 'second' : 'first', ...rect], [480, 0, 800, 720],
      [reversed ? 'first' : 'second', ...rect]
    ]);
  }
  await assert.rejects(wipe.load({ ...shot, posterFrame: 80 }), /中点/);
  assert.equal(wipe.images, null);
});

test('late edition loads, errors and mode exit cannot replace a newer pair or reset the paused clip', async () => {
  const { reel, shot } = setup();
  reel.request(19);
  const paused = reel.video;
  paused.decode();
  const pending = {};
  globalThis.Image = class {
    naturalWidth = 2560;
    naturalHeight = 1440;
    decode() { return new Promise((ok, fail) => { pending[this.src] = { ok, fail }; }); }
  };
  const wipe = new Editions();
  const stale = wipe.load(shot);
  const current = wipe.load({ ...shot, base: { image: 'b2' }, native: { image: 'n2' } });
  pending.b2.ok();
  assert.equal(wipe.images, null);
  pending.n2.ok();
  assert.equal(await current, true);
  pending['b.webp'].fail(new Error('obsolete'));
  pending['n.webp'].ok();
  assert.equal(await stale, false);
  assert.deepEqual(wipe.images.map(img => img.src), ['b2', 'n2']);
  const cancelled = wipe.load(shot);
  wipe.reset();
  pending['b.webp'].ok();
  pending['n.webp'].ok();
  assert.equal(await cancelled, false);
  assert.equal(wipe.images, null);
  assert.equal(reel.video, paused);
  assert.equal(reel.pos, 19);
  reel.toggle();
  assert.equal(paused.paused, false);
});

test('public manifest points to complete local source sheets', t => {
  const file = path => new URL(path, import.meta.url);
  if (!existsSync(file('data.json'))) return t.skip('no data.json installed');
  const data = JSON.parse(readFileSync(file('data.json')));
  assert.ok(data.shots.length > 0);
  for (const shot of data.shots) {
    const index = posterIndex(shot);
    assert.equal(index, Math.floor(shot.frames / 2));
    for (const variant of [shot.base, shot.native]) {
      const bytes = readFileSync(file(variant.image));
      assert.ok(bytes.length > 1000);
      if (bytes.toString('ascii', 8, 16) === 'WEBPVP8 ') {
        assert.equal(bytes.readUInt32LE(4) + 8, bytes.length);
        assert.equal(bytes.readUInt16LE(26) & 0x3fff, 2560);
        assert.equal(bytes.readUInt16LE(28) & 0x3fff, 1440);
      }
    }
  }
});

test('the measurement tables preserve cell counts and unique navigation targets', () => {
  const data = JSON.parse(readFileSync(new URL('data.json', import.meta.url)));
  const targets = new Set();
  for (const table of [...(data.capture ?? []), ...data.tables, ...data.delivery]) {
    const [header, ...body] = table.rows;
    assert.ok(header.length && body.length, table.name);
    assert.ok(body.every(row => row.length === header.length), table.name);
    if (table.link) {
      assert.ok(table.id && !table.archive && !targets.has(table.id), table.name);
      targets.add(table.id);
    }
    for (const j of table.zipColumns ?? []) {
      assert.match(header[j], /ZIP/);
      for (const row of body) assert.match(row[j], /^\d+\.\d{2} MB$/);
    }
  }
  for (const id of ['downloads', 'first-load', 'contents', 'setup', 'tools']) assert.ok(targets.has(id));
});

test('the viewer distinguishes the archive, HTTP body, headers and measured cold first frame', () => {
  const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
  const data = read('data.json');
  const previous = read('../../docs/v2-measurements.json');
  const web = read('../../docs/web-delivery.json');
  const bundles = data.tables.find(t => t.id === 'downloads').rows.slice(1);
  const cold = data.delivery.find(t => t.id === 'first-load').rows.slice(1);
  const mb = bytes => (bytes / 1e6).toFixed(2) + ' MB';
  for (const [i, engine] of ['three', 'unity', 'unreal', 'godot'].entries())
    assert.equal(bundles[i][2], mb(previous[engine].zipBytes));
  for (const i of [1, 3]) assert.equal(bundles[i][1], bundles[i][2]);
  for (const [i, edition] of ['original', 'compact'].entries()) {
    const sample = web.firstFrame.bay[edition];
    assert.equal(bundles[0][2 - i], mb(web.packages[edition].zipBytes));
    assert.equal(cold[i][1], mb(sample.bodyBytes));
    assert.equal(cold[i][4], mb(sample.httpBytes));
    for (const [col, mbps] of [[2, 100], [3, null]]) {
      const group = web.bayTrials.find(trial => trial.mbps === mbps);
      const times = group.msInRunOrder.filter(t => t.edition === edition).map(t => t.ms);
      assert.equal(times.length, 3);
      if (mbps) assert.equal(cold[i][5], times.map(ms => (ms / 1000).toFixed(3)).join(' / '));
      assert.equal(cold[i][col], (times.sort((a, b) => a - b)[1] / 1000).toFixed(2) + ' 秒');
    }
  }
});

test('the archived third edition UE Ocean footage and ZIP agree with the measurement record', () => {
  const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
  const data = read('data.json');
  const record = read('../../docs/v3-measurements.json');
  const ue = record.unreal;
  const downloads = data.tables.find(t => t.id === 'downloads').rows;
  const mb = bytes => (bytes / 1e6).toFixed(2) + ' MB';
  assert.equal(downloads[3][1], mb(ue.zipBytes));
  assert.equal(downloads[3][2], mb(record.previous.zipBytes));
  assert.equal(downloads[3][4], mb(ue.playerBytes));
  assert.equal(downloads[3][5], ue.firstExtraction.extractSeconds + ' 秒');
  for (const sel of [ue, record.previous]) {
    assert.equal(Object.values(sel.zipBreakdown).reduce((a,b) => a + b), sel.zipBytes);
    assert.equal(Object.values(sel.containerBreakdown).reduce((a,b) => a + b), sel.primaryContainerBytes);
  }
  for (const key of ['geometry', 'textures'])
    assert.equal(ue.containerBreakdown[key], record.previous.containerBreakdown[key]);
  assert.equal(ue.containerBreakdown.nneDenoiser, 0);
  assert.ok(ue.containerBreakdown.waterPlugin > 0);
  assert.ok(ue.extractedPlayerChecks.length > 0);
  for (const run of ue.extractedPlayerChecks) assert.equal(run.verifiedFiles, ue.playerFiles);
  for (const shot of data.shots) assert.equal(record.captures[shot.id].frames, shot.frames);
  const frames = data.shots.reduce((sum, shot) => sum + shot.frames, 0);
  for (const n of [record.audit.decoded, record.ueCameraLog.frames]) assert.equal(n, frames);
  assert.equal(record.audit.errors, 0);
  assert.ok(record.ueCameraLog.maxPrintedPositionErrorCm <= 0.01);
  assert.ok(record.ueCameraLog.maxHorizontalFovErrorDegrees <= 0.001);
});

test('public viewer separates the README quote from reconstruction prompts and contains no screening copy', () => {
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
  const data = JSON.parse(read('data.json'));
  const quote = data.prompts[0];
  assert.equal(quote.source, '项目 README 记录原文');
  assert.ok(read('../../README.md').split(/\r?\n/).includes('> ' + quote.text));
  assert.deepEqual(data.prompts.map(p => p.name), ['总任务', '统一镜头', '海面排障', '同帧剪辑']);
  for (const p of data.prompts.slice(1)) {
    assert.equal(p.source, '整理的复现提示词');
    assert.ok(p.text.length > 80);
  }
  for (const key of ['film', 'captions', 'chapters', 'covers', 'title', 'copy', 'alternatives'])
    assert.ok(!Object.hasOwn(data, key), key);
  const markup = read('index.html');
  assert.match(markup, /首版和四版/);
  assert.match(markup, /每格 1280 × 720/);
  assert.match(markup, /三版 · 调整前.*四版 · 调整后/);
  assert.match(markup, /href="#prompts"/);
  assert.match(markup, /docs\/credits\.md/);
  const sizes = data.tables.find(t => t.id === 'downloads');
  assert.match(sizes.summary, /四版未重新打包/);
  assert.deepEqual(sizes.rows[0].slice(1, 3), ['三版完整 ZIP', '二版完整 ZIP']);
});

test('three distinct cover sets match the measured ZIP difference and carry credits', () => {
  const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
  const press = read('../../edit/v2/press.json');
  const record = read('../../docs/v3-measurements.json');
  const options = [press, ...press.alternatives];
  assert.equal(options.length, 3);
  assert.equal(new Set(options.map(p => p.title)).size, 3);
  assert.equal(new Set(options.map(p => p.copy)).size, 3);
  assert.equal(new Set(options.flatMap(p => p.covers.map(c => c.src))).size, 8);
  for (const [index, option] of options.entries()) {
    const prefix = ['', 'ocean-', 'size-'][index];
    const names = ['wide', 'standard', ...(index ? [] : ['portrait', 'tall'])];
    assert.deepEqual(option.covers.map(c => c.src), names.map(name => prefix + name + '.jpg'));
    assert.match(option.copy, /docs\/credits\.md/);
    assert.match(option.copy, /二、三版实测/);
  }
  const delta = ((record.previous.zipBytes - record.unreal.zipBytes) / 1e6).toFixed(2);
  assert.ok(options[2].title.includes(delta + ' MB'));
});

test('fourth edition capture table matches coast and the controlled UE test presets', () => {
  const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
  const data = read('data.json');
  const setups = read('../../unreal/Config/OceanTests.json');
  const capture = data.capture.find(t => t.id === 'capture');
  const ocean = data.capture.find(t => t.id === 'water-settings');
  assert.deepEqual(capture.rows.slice(1).map(row => row.at(-1)), ['2 遍', '2 遍', '48 帧', '18 帧']);
  assert.equal(data.shots.reduce((sum, s) => sum + s.frames, 0), 1470);
  const poster = posterIndex(data.shots.find(s => s.id === 'coast'));
  assert.ok(ocean.summary.includes('第 ' + poster + ' 帧'));
  assert.ok(ocean.summary.includes('49.389°') && ocean.summary.includes('45.5 秒'));
  const row = label => ocean.rows.find(r => r[0] === label);
  const numbers = (label, index) => row(label)[index].replaceAll(',', '').match(/\d+(?:\.\d+)?/g).map(Number);
  const reflection = 'r.Water.SingleLayer.Reflection';
  assert.equal(setups.v3[reflection], setups.delay[reflection]);
  assert.equal(setups.scene[reflection], setups.lumen[reflection]);
  assert.deepEqual({ ...setups.long, [reflection]: setups.scene[reflection] }, setups.lumen);
  assert.deepEqual(setups.offset, {'Water Distant Normal Offset': 24000});
  assert.equal(setups.harbor[reflection], setups.scene[reflection]);
  for (const [index, preset] of [[1, setups.delay], [2, setups.harbor]]) {
    assert.deepEqual(numbers('单层水反射', index), [preset[reflection]]);
    assert.deepEqual(numbers('近处法线', index), [preset['Default Near Water Scale'], preset['Default Near Normal Strength']]);
    assert.deepEqual(numbers('远处法线', index), [preset['Default Distant Water Scale'],
      preset['Default Distant Normal Strength'], preset['Default Distant Normal StrengthB']]);
  }
  for (const [label, key, previous] of [['起点', 'Offset', 5000], ['长度', 'Length', 10000]]) {
    const parameter = 'Water Distant Normal ' + key;
    assert.equal(setups.delay[parameter], setups.lumen[parameter]);
    assert.deepEqual(numbers('远处法线过渡' + label, 1), [previous]);
    assert.deepEqual(numbers('远处法线过渡' + label, 2), [setups.lumen[parameter]]);
  }
});

test('frame ledger matches the six native reels and both sides of the Water wipe', () => {
  const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
  const data = read('data.json');
  const r = read('../../docs/v4-measurements.json');
  const w = read('../../docs/v4-water.json');
  assert.deepEqual(r.output, [1920, 1080]);
  assert.equal(r.fps, 30);
  assert.equal(w.cases.length, 19);
  assert.equal(w.preload + w.warmup, 54);
  const times = data.tables.find(t => t.id === 'recording');
  for (const [i,e] of ['three','unity','unreal','godot','previous'].entries()) {
    const list = data.shots.filter(s => e !== 'previous' || s.id === 'coast');
    let total = 0;
    for (const {id, frames} of list) {
      const shot = r.captures[e][id];
      assert.equal(shot.frames, frames);
      assert.match(shot.losslessRollSHA256, /^[a-f0-9]{64}$/);
      total += shot.processSeconds;
      if (e === 'previous' || e === 'unreal') {
        assert.ok(shot.camera.waterTimeMaxDeltaS <= .001);
        assert.ok(shot.camera.hfovMaxDeltaDegrees <= .001);
        assert.ok(shot.camera.maxPositionErrorCm <= .01);
        const control = e === 'previous';
        assert.equal(shot.water['r.Water.SingleLayer.Reflection'], control ? 3 : 1);
        assert.equal(shot.water['Water Distant Normal Offset'], control ? 5000 : 24000);
      }
    }
    assert.equal(r.audit[e].decoded, list.reduce((a, s) => a + s.frames, 0));
    assert.equal(r.audit[e].errors, 0);
    assert.equal(+total.toFixed(2), r.recordingProcessSeconds[e]);
    if (i < 4) assert.equal(times.rows[i + 1].at(-1), total.toFixed(2) + ' 秒');
  }
  assert.equal(r.alignment.measurements.length, 108);
  assert.ok(r.alignment.measurements.every(t => t.status === 'ok' && t.shift_px <= 4));
});
