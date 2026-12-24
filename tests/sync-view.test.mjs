import test from 'node:test';
import assert from 'node:assert/strict';
import { TwinPlayer } from '../web/sync-view.js';

// No network, timers, browser or codec. Drive the lifecycle by hand, including
// play promises from a source that has already been discarded.
class Clock extends EventTarget {
  now = 0;
  next = 1;
  jobs = new Map();
  frames = new Map();
  performance = { now: () => this.now };
  setTimeout(fn, ms) {
    const id = this.next++;
    this.jobs.set(id, { at: this.now+ms, fn });
    return id;
  }
  clearTimeout(id) { this.jobs.delete(id); }
  requestAnimationFrame(fn) { const id = this.next++; this.frames.set(id,fn); return id; }
  cancelAnimationFrame(id) { this.frames.delete(id); }
  step(ms = 16) {
    this.now += ms;
    for (const [id, job] of [...this.jobs]) {
      if (this.now >= job.at && this.jobs.delete(id)) job.fn();
    }
    for (const [id, fn] of [...this.frames]) {
      if (this.frames.delete(id)) fn(this.now);
    }
  }
}
class Video extends EventTarget {
  src = '';
  paused = true;
  seeking = false;
  ended = false;
  playbackRate = 1;
  readyState = 0;
  duration = NaN;
  time = 0;
  reads = [];
  seeks = [];
  plays = 0;
  constructor(doc) { super(); this.ownerDocument = doc; }
  setAttribute() {}
  getAttribute(key) { return this[key] || null; }
  removeAttribute(key) { this[key] = ''; }
  load() {
    this.error = null;
    this.readyState = this.time = 0;
    this.duration = NaN;
    this.seeking = this.ended = false;
    if (this.src) this.reads.push(this.src);
  }
  metadata(duration = 10, state = 3) {
    this.duration = duration;
    this.readyState = state;
    this.dispatchEvent(new Event('loadedmetadata'));
  }
  get currentTime() { return this.time; }
  set currentTime(value) {
    this.seeks.push(value);
    this.ended = false;
    this.seeking = true;
    this.time = value;
  }
  decoded() {
    this.seeking = false;
    this.readyState = 3;
    this.dispatchEvent(new Event('seeked'));
  }
  pause() { this.paused = true; }
  play() { this.paused = false; ++this.plays; return this.pending ?? Promise.resolve(); }
  requestVideoFrameCallback(fn) { this.frame = fn; return 1; }
  cancelVideoFrameCallback() { this.frame = null; }
}

function fixture(hidden = false) {
  const clock = new Clock();
  const doc = Object.assign(new EventTarget(), { hidden, defaultView: clock });
  const a = new Video(doc), b = new Video(doc);
  const log = [];
  const player = new TwinPlayer(a,b,state => log.push(state));
  const step = n => clock.step(n);
  function load() {
    player.load('a.mp4','b.mp4');
    a.metadata(); b.metadata(); step();
  }
  async function start() {
    player.toggle();
    await Promise.resolve();
    step();
  }
  function hide(value) {
    doc.hidden = value;
    doc.dispatchEvent(new Event('visibilitychange'));
  }
  return { player,a,b,clock,step,log,load,start,hide,state: () => log.at(-1) };
}

test('no eager traffic, first frame barrier, muted inline, shortest duration', () => {
  const {a,b,player,state,step} = fixture();
  assert.equal(a.reads.length+b.reads.length,0);
  player.load('left.mp4','right.mp4',3.5);
  assert.equal(state().busy,true);
  a.metadata(); step();
  player.seek(4.125);
  b.metadata(8); step();
  assert.deepEqual(a.seeks,[4.125]);
  assert.deepEqual(b.seeks,a.seeks);
  a.decoded(); step();
  assert.equal(state().ready,false);
  b.decoded(); step();
  assert.deepEqual(state(),{ ready:true, playing:false, busy:false, position:4.125, duration:8, error:'' });
  for (const video of [a,b]) {
    assert.ok(video.muted && video.defaultMuted && video.playsInline && video.paused);
    video.muted = false;
    video.dispatchEvent(new Event('volumechange'));
    assert.ok(video.muted);
  }
  player.destroy();
});

test('rapid seeks coalesce, supersede a slow decode and resume both together', async () => {
  const {player,a,b,load,start,state,step} = fixture();
  load(); await start();
  assert.ok(state().playing);
  for (let i=0;i<100;i++) player.seek(i/20);
  step();
  assert.deepEqual(a.seeks,[4.95]);
  player.seek(7); step();
  assert.deepEqual(a.seeks,[4.95]);
  player.seek(9); step(95);
  assert.deepEqual(a.seeks,[4.95,9]);
  assert.deepEqual(a.seeks,b.seeks);
  a.decoded(); step();
  assert.ok(a.paused && b.paused);
  b.decoded(); step();
  await Promise.resolve(); step();
  assert.ok(state().playing && !state().busy);
  player.pause();
  player.seek(250); step();
  assert.ok(a.paused && b.paused && a.time<10 && a.time>9.966);
  a.decoded(); b.decoded(); step();
  assert.ok(!state().playing);
  player.destroy();
});

test('switching a side cancels an old start; same-side data is retained', async () => {
  const {player,a,b,load,state,step} = fixture();
  load();
  let reject;
  a.pending = new Promise((_, no) => { reject = no; });
  player.toggle();
  assert.equal(a.plays,1);
  assert.equal(b.plays,1);
  player.load('a.mp4','c.mp4');
  b.metadata();
  reject(new Error('obsolete')); await Promise.resolve(); step();
  assert.equal(state().error,'');
  assert.ok(a.paused && b.paused && state().ready);
  assert.deepEqual(a.reads,['a.mp4']);
  assert.deepEqual(b.reads,['b.mp4','c.mp4']);
  player.destroy();
});

test('modest drift slows only the leader, large drift seeks and loops use one barrier', async () => {
  const {player,a,b,load,start,state,step} = fixture();
  load(); await start();
  a.time = 2.055; b.time = 2; step();
  assert.ok(a.playbackRate<1 && b.playbackRate===1);
  a.time = b.time = 2.4; step();
  assert.equal(a.playbackRate,1);
  a.time = 3; b.time = 3.5; step(); step();
  assert.ok(a.paused && b.paused);
  assert.equal(b.time,3);
  b.decoded(); step(); await Promise.resolve(); step();
  assert.ok(state().playing);
  a.ended = true; a.time = 10; b.time = 9.98;
  step(); step();
  assert.ok(a.paused && b.paused && a.time<.002 && b.time<.002);
  a.decoded(); b.decoded(); step(); await Promise.resolve(); step();
  assert.ok(state().playing);
  player.destroy();
});

test('late presented frame can be detected even with matching media clocks', async () => {
  const {player,a,b,clock,load,start,step} = fixture();
  load(); await start();
  a.time = b.time = 1.2;
  a.frame(clock.now, { mediaTime:1.2 });
  b.frame(clock.now, { mediaTime:1.1333 });
  step();
  assert.ok(a.playbackRate<1);
  player.destroy();
  assert.equal(a.frame,null);
  assert.equal(a.playbackRate,1);
});

test('a hidden tab defers new loads and restores one common playhead', async () => {
  const {player,a,b,step,state,start,hide} = fixture(true);
  player.load('a','b');
  step(60_000);
  assert.equal(a.reads.length,0);
  hide(false); a.metadata(); b.metadata(); step();
  await start();
  a.time = 4.2; b.time = 4.17;
  hide(true);
  assert.ok(a.paused && b.paused);
  step(60_000);
  hide(false); step();
  assert.equal(a.time,b.time);
  a.decoded(); b.decoded(); step(); await Promise.resolve(); step();
  assert.ok(state().playing);
  hide(true); player.pause(); hide(false); step();
  assert.ok(!state().playing && a.paused && b.paused);
  player.destroy();
});

test('metadata only can be primed at frame zero, playback also works without frame callbacks', async () => {
  const {player,a,b,step,start,state} = fixture();
  a.requestVideoFrameCallback = b.requestVideoFrameCallback = undefined;
  player.load('a','b');
  a.metadata(10,1); b.metadata(10,1); step();
  assert.ok(a.time>0 && a.time<.002 && a.time===b.time);
  a.decoded(); b.decoded(); step(); await start();
  assert.equal(state().playing,true);
  player.destroy();
});

test('timeouts, play rejection and media errors all release both sources; retry works', async () => {
  const {player,a,b,clock,step,state,load} = fixture();
  function failed() {
    assert.ok(state().error && !state().ready && !state().playing && !state().busy);
    assert.ok(a.paused && b.paused && !a.src && !b.src);
    assert.equal(clock.jobs.size+clock.frames.size,0);
  }
  player.load('a','b'); step(30_000); failed();
  load(); b.pending = Promise.reject(Object.assign(new Error(), { name:'NotAllowedError' }));
  player.toggle(); await Promise.resolve(); failed();
  b.pending = new Promise(() => {});
  load(); player.toggle(); step(30_000); failed();
  b.pending = undefined;
  load(); b.error = { code:3 }; b.dispatchEvent(new Event('error')); step(); failed();
  load(); assert.equal(state().error,'');
  player.seek(6); step(); step(30_000); failed();
  player.destroy();
});

test('destroy is final and idempotent even with a pending start', async () => {
  const {player,a,b,clock,load,step,hide,log} = fixture();
  load(); player.toggle();
  const count = log.length;
  player.destroy(); player.destroy();
  await Promise.resolve(); step(31_000);
  hide(true); hide(false); player.toggle(); player.load('c','d');
  assert.equal(log.length,count);
  assert.ok(a.paused && b.paused && !a.src && !b.src);
  assert.equal(clock.jobs.size+clock.frames.size,0);
});

test('a delayed start and a buffer underrun hold the leader without a stale restart', async () => {
  const {player,a,b,clock,load,step,state} = fixture();
  load();
  let resolve;
  b.pending = new Promise(done => { resolve = done; });
  player.toggle();
  a.time = .09;
  b.readyState = 2;
  step(); step();
  assert.ok(a.paused && b.paused && state().busy && !state().playing);
  resolve(); await Promise.resolve();
  a.decoded(); step();
  assert.equal(a.plays,1);
  b.pending = undefined;
  b.decoded(); step(); await Promise.resolve(); step();
  assert.ok(state().playing);
  a.time = 3.04; b.time = 3; b.readyState = 2;
  b.dispatchEvent(new Event('waiting'));
  step(); step();
  a.decoded(); step();
  assert.ok(a.paused && b.paused && a.time===b.time);
  b.decoded(); step(); await Promise.resolve(); step();
  assert.ok(state().playing);
  player.destroy();
  assert.equal(clock.frames.size+clock.jobs.size,0);
});

test('a permanently frozen clock has a bounded recovery budget', async () => {
  const {player,a,b,step,start,load,state} = fixture();
  load(); await start();
  for (let i=0; i<5 && !state().error; i++) {
    step(900); step(); await Promise.resolve(); step();
  }
  assert.ok(state().error && !state().playing && !state().busy);
  assert.ok(!a.src && !b.src);
  player.destroy();
});

test('an old ended event cannot loop the new edit and no timers run during pause', () => {
  const {player,a,b,clock,step,state} = fixture();
  player.load('old-a','old-b',9);
  a.metadata(); b.metadata(); step();
  player.load('new-a','new-b',4);
  a.dispatchEvent(new Event('ended'));
  b.dispatchEvent(new Event('error'));
  step();
  assert.ok(state().busy && !state().error);
  a.metadata(); b.metadata(); step(); a.decoded(); b.decoded(); step();
  assert.equal(state().position,4);
  assert.ok(state().ready && !state().busy && !state().playing);
  assert.equal(clock.frames.size+clock.jobs.size,0);
  player.destroy();
});
