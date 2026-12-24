import { parseArgs } from 'node:util';
import { startLab, stageDirectory } from './server.mjs';

const { values } = parseArgs({ options: {
  stage: { type: 'string' }, port: { type: 'string', default: '8084' },
  shot: { type: 'string' }, help: { type: 'boolean' },
} });
if (values.help) {
  console.log('node preview.mjs [--stage ../stage] [--port 8084] [--shot bay]');
  process.exit(0);
}
const stage = await stageDirectory(values.stage);
const lab = await startLab(stage, { port: Number(values.port) });
const start = new URL(lab.address);
if (values.shot) start.searchParams.set('shot', values.shot);
console.log('Three.js preview: ' + start.href);
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => void lab.close());
