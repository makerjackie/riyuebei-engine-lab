import * as THREE from 'three';
import { SEA_LEVEL } from './contract.js';

// The interactive viewport and capture run the same pipeline. Refresh timing
// only schedules which frame to display. Each frame has its own stage time.
export function preview(canvas, book, shot, engine, error) {
  const hud = document.querySelector('#hud');
  const select = document.querySelector('#shots');
  const play = document.querySelector('#play');
  const slider = document.querySelector('#scrub');
  const counter = document.querySelector('#counter');
  hud.hidden = false;
  for (const item of book.shots) select.add(new Option(item.id, item.id, false, item === shot));
  select.onchange = () => {
    const url = new URL(location.href);
    url.searchParams.set('shot', select.value);
    location.href = url.href;
  };
  const keys = new Set();
  const camera = engine.camera;
  const turn = new THREE.Euler(0,0,0,'YXZ');
  const direction = new THREE.Vector3();
  const frames = shot.frames;
  const count = frames.length;
  let playing = false, dirty = true, free = false;
  let lastTick, ticks = 0;
  const pointers = new Map();
  const mode = document.querySelector('#mode');
  let index = 0;
  slider.max = String(count - 1);

  function pause() { playing = false; ticks = 0; play.textContent = '播放'; }
  function view(detached) {
    free = detached;
    mode.textContent = free ? '自由机位' : '原机位';
  }
  function seek(i) {
    index = ((i % count) + count) % count;
    slider.value = String(index);
    counter.textContent = (index+1) + ' / ' + count;
    if (!free) engine.setFrame(frames[index]);
    dirty = true;
  }
  function toggle() {
    if (playing) pause();
    else { playing = true; play.textContent = '暂停'; }
  }
  slider.oninput = () => { pause(); seek(Number(slider.value)); };
  function reset() { pause(); view(false); seek(index); }
  document.querySelector('#reset').onclick = reset;
  play.onclick = toggle;
  function zoom(ratio) {
    view(true);
    camera.fov = THREE.MathUtils.clamp(camera.fov*ratio,12,100);
    camera.updateProjectionMatrix();
    dirty = true;
  }
  canvas.onpointerdown = e => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
  };
  canvas.onpointermove = e => {
    const drag = pointers.get(e.pointerId);
    if (!drag) return;
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
    if (pointers.size===2) {
      const other = [...pointers.keys()].find(key => key!==e.pointerId);
      const [x,y] = pointers.get(other);
      const before = Math.hypot(x-drag[0],y-drag[1]);
      const after = Math.hypot(x-e.clientX,y-e.clientY);
      if (before>10 && after>10) zoom(before/after);
      return;
    }
    if (pointers.size>2) return;
    view(true);
    const scale = THREE.MathUtils.degToRad(camera.fov) / canvas.clientHeight;
    turn.setFromQuaternion(camera.quaternion);
    turn.y -= (e.clientX - drag[0]) * scale;
    turn.x = THREE.MathUtils.clamp(turn.x - (e.clientY - drag[1])*scale, -1.552, 1.552);
    camera.quaternion.setFromEuler(turn);
    dirty = true;
  };
  canvas.onlostpointercapture = e => pointers.delete(e.pointerId);
  canvas.onwheel = e => {
    e.preventDefault();
    zoom(Math.exp(e.deltaY*(e.deltaMode===1 ? .025 : .001)));
  };
  window.onkeydown = e => {
    if (e.target instanceof HTMLSelectElement) return;
    if (e.code === 'KeyH' && !e.repeat) hud.hidden = !hud.hidden;
    if (e.code === 'Space') { e.preventDefault(); if (!e.repeat) toggle(); }
    if (e.code === 'KeyR') reset();
    if (['ArrowLeft','ArrowRight'].includes(e.code)) {
      e.preventDefault(); pause(); seek(index + (e.code === 'ArrowRight' ? 1 : -1));
    }
    if (['KeyW','KeyA','KeyS','KeyD','ShiftLeft','ShiftRight'].includes(e.code)) {
      keys.add(e.code);
    }
  };
  window.onkeyup = e => keys.delete(e.code);
  window.onblur = () => { keys.clear(); pointers.clear(); };
  const axis = (a,b) => Number(keys.has(a)) - Number(keys.has(b));
  function update(timestamp) {
    try {
      const elapsed = lastTick === undefined ? 0 : Math.min(.125, (timestamp-lastTick)/1000);
      lastTick = timestamp;
      if (playing) {
        ticks += elapsed*book.fps;
        const step = Math.floor(ticks);
        if (step) { ticks -= step; seek(index+step); }
      }
      direction.set(axis('KeyD','KeyA'),0,axis('KeyS','KeyW'));
      if (direction.lengthSq() > 0) {
        view(true);
        const step = elapsed*(keys.has('ShiftLeft') || keys.has('ShiftRight') ? 143 : 21);
        camera.position.addScaledVector(direction.normalize().applyQuaternion(camera.quaternion),step);
        camera.position.y = Math.max(SEA_LEVEL + .42, camera.position.y);
        dirty = true;
      }
      if (dirty) {
        engine.draw(camera, frames[index].time);
        dirty = false;
      }
      requestAnimationFrame(update);
    } catch (reason) { error(reason); }
  }
  view(false);
  seek(0);
  requestAnimationFrame(update);
}
