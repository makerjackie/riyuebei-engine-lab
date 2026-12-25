// SPDX-License-Identifier: MIT
// Workers can omit Content-Length on streamed static responses. Bind exact edited reel sizes.
import { readFileSync, statSync, writeFileSync } from 'node:fs';
const root = new URL('../artifacts/site/', import.meta.url);
const data = JSON.parse(readFileSync(new URL('data.json', root), 'utf8'));
const paths = [data.ocean, ...data.shots.flatMap(s => [s.base.video, s.native.video])];
if (paths.length !== 13 || new Set(paths).size !== paths.length || paths.some(p => !/^[a-z/]+\.mp4$/.test(p)))
  throw new Error('Expected 13 unique MP4 paths');
const sizes = Object.fromEntries(paths.sort().map(p => ['/' + p, statSync(new URL(p, root)).size]));
writeFileSync(new URL('lengths.json', import.meta.url), JSON.stringify(sizes, null, 2) + '\n');
