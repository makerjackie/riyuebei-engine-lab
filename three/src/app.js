import { chooseShot, resource } from './contract.js';
import { createEngine } from './renderer.js';

const canvas = document.querySelector('#view');
const message = document.querySelector('#status');
const query = new URL(location.href).searchParams;
const capture = query.get('capture') === '1';
if (capture) message.hidden = true;

function settings() {
  const samples = Number(query.get('samples') ?? (capture ? 4 : 1));
  const shadow = Number(query.get('shadow') ?? (capture ? 4096 : 2048));
  const exposure = Number(query.get('exposure') ?? 1);
  if (![0,1024,2048,4096,8192].includes(shadow)) throw new Error('Invalid shadow size');
  if (!Number.isFinite(exposure) || exposure <= 0 || exposure > 32) throw new Error('Invalid exposure');
  return {
    capture, samples, shadow, exposure,
    ao: query.get('ao') !== '0', spill: query.get('spill') !== '0', paving: query.get('paving') !== '0',
  };
}

function error(reason) {
  if (!capture) {
    message.hidden = false;
    message.textContent = '无法绘制此镜头\n' + reason.message;
  }
  console.error(reason.stack || String(reason));
}

async function captureView(engine) {
  const render = i => {
    engine.frame(i);
    engine.verify();
  };
  return {
    info: engine.info, render,
    async write(i, target) {
      render(i);
      const data = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
      if (!data) throw new Error('Could not encode frame ' + i);
      const reply = await fetch(target, {
        method: 'POST', headers: { 'Content-Type': 'image/png', 'X-Frame': String(i) }, body: data,
      });
      if (!reply.ok) throw new Error('Write failed: HTTP ' + reply.status);
    }
  };
}

window.labReady = (async () => {
  const book = await resource('shots.json');
  const shot = chooseShot(book, query.get('shot'));
  const engine = await createEngine(canvas, book, shot, settings());
  if (capture) return captureView(engine);
  const { preview } = await import('./preview.js');
  preview(canvas, book, shot, engine, error);
  message.hidden = true;
  return { info: engine.info };
})();
window.labReady.catch(error);
