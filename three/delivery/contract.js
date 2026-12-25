// Installed only in the compact static bundle. The normal Node adapter and
// original static ZIP continue to read the original scene and camera files.
export * from './contract.base.js';
import { stageUrl } from './contract.base.js';
import { documentAt, inflate, restore } from './inflate.js';

let layout;
async function geometry(scene) {
  const { blocks, byteLength, meshes } = scene;
  const target = new Uint32Array(byteLength/4);
  let next = 0;
  async function worker() {
    while (next < blocks.length) {
      const {file, first, end} = blocks[next++];
      const bytes = await inflate(stageUrl(file));
      const limit = meshes[end]?.offset ?? byteLength;
      if (bytes.length !== limit - meshes[first].offset) throw Error('Bad geometry: '+file);
      let cursor = 0;
      for (let i=first; i<end; i++) {
        const {offset,vertices,indices} = meshes[i];
        cursor = restore(bytes,cursor,target,offset/4,vertices,9);
        cursor = restore(bytes,cursor,target,offset/4+9*vertices,indices,1);
      }
      if (cursor !== bytes.length) throw Error('Unread bytes: '+file);
    }
  }
  await Promise.all(Array.from({length:3},worker));
  return target.buffer;
}

export async function resource(path, type='json') {
  if (path === 'shots.json') {
    const book = await documentAt(stageUrl('shots.pack'));
    const id = new URL(location.href).searchParams.get('shot') || book.shots[0].id;
    const shot = book.shots.find(s=>s.id===id);
    if (!shot) throw Error('Unknown shot '+id);
    shot.frames = await documentAt(stageUrl('tracks/'+shot.id+'.pack'));
    return book;
  }
  if (path === 'scene.json') {
    layout = await documentAt(stageUrl('scene.pack'));
    return layout;
  }
  if (path === layout?.data && type==='arrayBuffer') return geometry(layout);
  throw Error('Unexpected resource: '+path);
}
