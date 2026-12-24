import test from 'node:test';
import assert from 'node:assert/strict';
import { skyField, surfaceMask } from '../src/visibility.js';
import { attachFixtures } from '../src/fixtures.js';

const grid = { size:[13,13,13], origin:[0,0,0], pitch:1 };

function quad(points, face = [0,1,2,0,2,3]) {
  const data = new ArrayBuffer(points.length*36+face.length*4);
  const p = new Float32Array(data,0,9*points.length);
  points.forEach((v,i) => p.set(v,9*i));
  new Uint32Array(data,points.length*36,face.length).set(face);
  const mesh = { offset:0, vertices:points.length, indices:face.length,
    opacity:1, cast:true, fx:6, cutoff:0 };
  return [[mesh],data,grid];
}

function sector(bytes,x,y,z) {
  const i=4*(x+13*(y+13*z));
  return [...bytes.subarray(i,i+4)];
}

test('roof attenuates the probes below, never the sky above', () => {
  const args = quad([[0,6,0],[13,6,0],[13,6,13],[0,6,13]]);
  const field = skyField(...args);
  assert.ok(sector(field.bytes,6,4,6).every(x => x>=168));
  assert.deepEqual(sector(field.bytes,6,7,6),[0,0,0,0]);
  assert.deepEqual(sector(field.bytes,6,4,6),sector(field.bytes,6,4,6).reverse());
  args[0][0].cast=false;
  assert.ok(!skyField(...args).bytes.some(Boolean));
});

test('wall faces block the correct sectors and never become floor slabs', () => {
  const wall = [[7,0,0],[7,13,0],[7,13,13],[7,0,13]];
  const args = quad(wall);
  const field = skyField(...args);
  const west = sector(field.bytes,5,4,6);
  const east = sector(field.bytes,9,4,6);
  assert.equal(west[0],east[1]);
  assert.ok(west[0]>0 && west[1]===0);
  assert.equal(east[0],0);
  assert.ok(!surfaceMask(...args,true).some(Boolean));
  const other = skyField(...quad(wall.map(([x,y,z]) => [z,y,x]), [3,2,1,0,3,1]));
  const south = sector(other.bytes,6,4,9);
  assert.equal(south[3],east[1]);
  assert.equal(south[2],0);
});

test('shared emitter geometry displaces the legacy glow only when luminous', () => {
  const trim = { id:21, fx:0, label:'Architectural detail' };
  const optic = { id:29, fx:0, label:'Weatherproof lens banks' };
  const guide = { id:97, fx:15, label:'Fritted roof glazing' };
  const list = [trim,optic,guide];
  const old = attachFixtures(list);
  assert.ok(old[0].fitting && old[1].fitting && !old[2].hasLinkLights);
  const active = [4201,4203,4211].map(id=>({ id, fx:11, emission:[1,.87,.67] }));
  const lit = attachFixtures([...active,...list]).slice(-3);
  assert.ok(!lit[0].fitting && !lit[1].fitting && lit[2].hasLinkLights);
  assert.equal(list[0].fitting,undefined);
  assert.equal(list[2].hasLinkLights,undefined);
});
