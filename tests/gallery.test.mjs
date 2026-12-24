import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { engines, shots, fps, poster } from '../web/data.js';

const file = path => new URL('../' + path, import.meta.url);
const read = path => JSON.parse(readFileSync(file(path), 'utf8'));
const here = path => file('web/' + path);

test('the gallery covers the same nine tracks as the validation report', () => {
  const report = read('docs/capture.json');
  assert.equal(shots.length, 9);
  assert.equal(Object.keys(engines).length, 4);
  assert.equal(fps, 30);
  assert.equal(report.decoded, shots.reduce((n,s) => n + s.count, 0) * 4);
  assert.equal(report.checks.length, 9 * 3 * 6);
  for (const {id, count} of shots) {
    assert.equal(report.summary.ueCameras[id].n, count);
    assert.ok(existsSync(here('thumbs/' + id + '.webp')));
    for (const t of [0,count/2,count-1]) {
      const pairs = report.checks.filter(a => a.frame === t && a.shot === id);
      assert.equal(pairs.length, 6);
      assert.equal(new Set(pairs.map(a => [a.reference,a.target].sort().join('/'))).size, 6);
      assert.ok(pairs.every(a => a.status === 'ok' && a.shift_px < 1));
    }
    if (existsSync(file('stage/shots.json'))) {
      assert.equal(read('stage/shots.json').shots.find(s => s.id === id).frames.length, count);
    }
  }
});

test('posters are distinct complete WebPs at the frame resolution', () => {
  const bytes = [];
  for (const {id} of shots) for (const name of Object.keys(engines)) {
    const image = readFileSync(here(poster(name,id)));
    assert.equal(image.toString('ascii', 0, 4), 'RIFF');
    assert.equal(image.readUInt32LE(4)+8,image.length);
    assert.equal(image.toString('ascii',8,16), 'WEBPVP8 ');
    assert.equal(image.readUInt16LE(26) & 0x3fff,1280);
    assert.equal(image.readUInt16LE(28) & 0x3fff,720);
    assert.ok(!bytes.some(previous => previous.equals(image)));
    bytes.push(image);
  }
});
