import test from 'node:test';
import assert from 'node:assert/strict';
import { bakeSpill } from '../src/irradiance.js';

const grid = { size:[9,9,9], origin:[0,0,0], pitch:1 };
const lamp = [[4.2,5.5,4.2],[4.8,5.5,4.2],[4.8,5.5,4.8],[4.2,5.5,4.8]];
const slab = [[0,3.5,0],[9,3.5,0],[9,3.5,9],[0,3.5,9]];
const faces = [0,1,2,0,2,3];

function sample(points, triangles, includeDeck = false) {
  const storage = new ArrayBuffer(2048);
  let offset = 0;
  const meshes = [];
  function add(vertices, ids, fx, emission) {
    const floats = new Float32Array(storage, offset, vertices.length*9);
    vertices.forEach((v, i) => floats.set(v, i*9));
    new Uint32Array(storage,offset+vertices.length*36,ids.length).set(ids);
    meshes.push({ vertices:vertices.length, indices:ids.length, offset, opacity:1, fx, emission });
    offset += vertices.length*36 + ids.length*4;
  }
  add(points,triangles,11,[1.65,1.07,.55]);
  if (includeDeck) add(slab,faces,6,[0,0,0]);
  return bakeSpill(meshes,storage,grid);
}

const at = (bytes,x,y,z) => {
  const i=4*(x+9*(y+9*z));
  return bytes.slice(i,i+4);
};

test('emissive area survives a changed triangle split', () => {
  const a = sample(lamp,faces);
  const b = sample([...lamp,[4.5,5.5,4.5]],[0,1,4,1,2,4,2,3,4,3,0,4]);
  assert.equal(a.emitters,1);
  assert.deepEqual(a.bytes,b.bytes);
});

test('light falls off, keeps colour and vertical moment, and respects a deck', () => {
  const clear = sample(lamp,faces).bytes;
  const dim = sample(lamp,faces,true).bytes;
  const [r,g,b,up] = at(clear,4,4,4);
  assert.ok(r>g && g>b && b>0);
  assert.ok(up>128 && at(clear,4,6,4)[3]<128);
  assert.ok(r>at(clear,4,1,4)[0]);
  assert.ok(at(clear,4,1,4)[0]>at(dim,4,1,4)[0]);
  assert.equal(at(dim,4,4,4)[0],r);
});

test('a long, narrow strip emits along its length', () => {
  const strip = [[.1,4,4.3],[8.9,4,4.3],[8.9,4,4.7],[.1,4,4.7]];
  const light = sample(strip,faces);
  assert.ok(light.emitters>=7);
  for (let x=0; x<9; x++) assert.ok(at(light.bytes,x,3,4)[0]>0);
});
