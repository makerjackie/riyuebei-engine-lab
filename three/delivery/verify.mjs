// Verify data recovery independently of the GPU, using the packaged JS decoder.
// node three/delivery/verify.mjs artifacts/web
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { gunzipSync } from 'node:zlib';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';

const base = process.argv[2];
if (!base) throw Error('Expected the parent of original/ and compact/');
const original = resolve(base,'original/three/stage');
const compact = resolve(base,'compact/three/stage');
const {restore, radiance} = await import(pathToFileURL(resolve(compact,'../src/inflate.js')));
const sha = data => createHash('sha256').update(data).digest('hex');
const source = name => readFile(resolve(original,name));
const unpack = async name => gunzipSync(await readFile(resolve(compact,name)));
const json = bytes => JSON.parse(bytes.toString('utf8'));

async function checkScene() {
  const {blocks,byteLength,...layout} = json(await unpack('scene.pack'));
  assert.deepEqual(layout,json(await source('scene.json')));
  const output = new Uint32Array(byteLength/4);
  let next = 0;
  for (const {file,first,end} of blocks) {
    assert.equal(first,next);
    const bytes = await unpack(file);
    let cursor = 0;
    for (const mesh of layout.meshes.slice(first,end)) {
      const {offset,vertices,indices} = mesh;
      cursor = restore(bytes,cursor,output,offset/4,vertices,9);
      cursor = restore(bytes,cursor,output,offset/4+9*vertices,indices,1);
      next++;
    }
    assert.equal(cursor,bytes.length);
  }
  assert.equal(next,layout.meshes.length);
  const hash = createHash('sha256');
  for await (const chunk of createReadStream(resolve(original,layout.data))) hash.update(chunk);
  const geometrySha256 = sha(output);
  assert.equal(geometrySha256,hash.digest('hex'));
  const maps = new Set(layout.meshes.map(m=>m.map).filter(Boolean));
  for (const path of maps) assert.equal(sha(await readFile(resolve(compact,path))),sha(await source(path)));
  return {geometrySha256,byteLength,blocks:blocks.length,meshes:next,textures:maps.size};
}

async function checkRails() {
  const book = json(await unpack('shots.pack'));
  for (const shot of book.shots) shot.frames = json(await unpack('tracks/'+shot.id+'.pack'));
  assert.deepEqual(book,json(await source('shots.json')));
  return book.shots;
}

async function checkSky(path) {
  const loader = new HDRLoader();
  const input = await source(path);
  const originalImage = loader.parse(input.buffer.slice(input.byteOffset,input.byteOffset+input.length));
  const flat = radiance(await unpack(path+'.pack'));
  const packedImage = loader.parse(await flat.arrayBuffer());
  const digest = img => [img.width, img.height, sha(img.data)];
  assert.deepEqual(digest(packedImage),digest(originalImage));
  return sha(packedImage.data);
}

const scene = await checkScene();
const shots = await checkRails();
const skyHalfFloatSha256 = {};
for (const sky of new Set(shots.map(s=>s.sky))) skyHalfFloatSha256[sky] = await checkSky(sky);
console.log(JSON.stringify({...scene,skyHalfFloatSha256,tracks:shots.length,
  cameraFrames:shots.reduce((n,s)=>n+s.frames.length,0)},null,2));
