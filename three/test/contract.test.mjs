import test from 'node:test';
import assert from 'node:assert/strict';
import { chooseShot, frameRange, frameName, stageUrl, meshViews } from '../src/contract.js';

test('partial capture keeps the original frame numbers and exclusive end', () => {
  const { start, end } = frameRange(25, 17, 19);
  assert.deepEqual(Array.from({ length: end-start }, (_, i) => frameName(start+i)), ['00017.png', '00018.png']);
  assert.equal(frameName(0), '00000.png');
  assert.deepEqual(frameRange(25), { start: 0, end: 25 });
  for (const [a,b] of [[-1,5],[1,1],[2.4,3],[2,26]]) assert.throws(() => frameRange(25,a,b));
});

test('the stage selects arbitrary shot ids and exact absolute seconds', () => {
  const shot = {
    id: 'orbit-21', sky: 'sky/cloud.hdr', skyGain: .4,
    sun: [.7,.1,.7], sunColor: [1,.7,.4], night: .53, fog: .003, haze: [1,1,1],
    frames: [{ eye: [9,23,-16], target: [-11,27,38], vfov: 27.3, time: 137.32 }],
  };
  const book = { width: 1280, height: 720, fps: 30, version: 1, shots: [shot] };
  assert.equal(chooseShot(book, shot.id), shot);
  assert.equal(chooseShot(book).frames[0].time, 137.32);
  assert.throws(() => chooseShot(book,'another'));
  assert.throws(() => chooseShot({ ...book, width: 720 }));
});

test('world coordinates, UVs, outward winding and RGB bytes survive the packed tags', () => {
  const offset = 12, count = 3;
  const array = new ArrayBuffer(offset + 36*count + 4*3);
  const view = new DataView(array);
  const positions = [[1,0,3], [1,0,4], [2,0,3]]; // triangle faces +Y
  for (let i=0; i<count; i++) {
    const data = [...positions[i], 0,1,0,.125,-.375];
    data.forEach((x,k) => view.setFloat32(offset+36*i+4*k, x, true));
    new Uint8Array(array,offset+36*i+32,4).set([255,120,i,tag(i)]);
  }
  function tag(i) { return [1,2,255][i]; }
  new Uint32Array(array,offset+36*count,3).set([0,1,2]);
  const source = { label: 'panel', vertices: count, indices: 3, offset };
  const { floats, index, colour } = meshViews(array,source);
  assert.deepEqual([...floats.slice(9,17)], [1,0,4, 0,1,0, .125,-.375]);
  assert.deepEqual([...index],[0,1,2]);
  assert.deepEqual([...colour], [255,120,0, 255,120,1, 255,120,2]);
  assert.throws(() => meshViews(array.slice(0,-1),source), /truncated/);
  index[2]=4;
  assert.throws(() => meshViews(array,source), /index out of range/);
});

test('relative texture references stay inside the shared stage', () => {
  assert.equal(stageUrl('sky/晚霞 01.hdr'), '/stage/sky/%E6%99%9A%E9%9C%9E%2001.hdr');
  for (const p of ['/secret','x/../scene.bin','..\\outside','https://example.com/a.png']) {
    assert.throws(() => stageUrl(p));
  }
});
