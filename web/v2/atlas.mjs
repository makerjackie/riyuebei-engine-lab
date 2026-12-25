// One 2×2 sheet supplies all four views at one presentation timestamp.
export const fps = 30;
export const engines = ['Three.js', 'Unity', 'UE5', 'Godot'];
export const clamp = (x, low, high) => Math.min(high, Math.max(low, x));

export function posterIndex(shot) {
  return shot.posterFrame == null ? Math.floor(shot.frames / 2) : shot.posterFrame - (shot.first ?? 0);
}

export function frameAt(seconds, frames) {
  // Container timestamps can round just below a 1/30 s boundary.
  return clamp(Math.floor(seconds * fps + 0.0001), 0, frames - 1);
}

export function center(scale, x, y) {
  const half = 0.5 / scale;
  return { scale, x: clamp(x, half, 1 - half), y: clamp(y, half, 1 - half) };
}

export function plan(mode, pair, view, sourceWidth, sourceHeight, width, height) {
  const w = sourceWidth / 2, h = sourceHeight / 2;
  const cropW = w / view.scale, cropH = h / view.scale;
  const x = view.x * w - cropW / 2, y = view.y * h - cropH / 2;
  const slots = mode === 'grid' ? [0, 1, 2, 3] : mode === 'split' ? pair : [pair[0]];
  return slots.map((i) => {
    const left = i % 2, top = i >> 1;
    const dest = mode === 'grid'
      ? [left * width / 2, top * height / 2, width / 2, height / 2]
      : [0, 0, width, height];
    return [left * w + x, top * h + y, cropW, cropH, ...dest];
  });
}

export function draw(canvas, source, mode, pair, view, fraction, rightSource = source) {
  const w = source.videoWidth || source.naturalWidth, h = source.videoHeight || source.naturalHeight;
  if (!w || !h) return;
  const width = Math.min(w, Math.max(32, Math.round(canvas.clientWidth * (devicePixelRatio || 1) / 32) * 32));
  if (canvas.width !== width) {
    canvas.width = width;
    canvas.height = width * 9 / 16;
  }
  const ctx = canvas.getContext('2d', { alpha: false });
  const tiles = plan(mode, pair, view, w, h, canvas.width, canvas.height);
  ctx.drawImage(source, ...tiles[0]);
  if (mode === 'split') {
    // Clip the second complete view. Resizing two half-images would distort alignment.
    const split = Math.round(canvas.width * fraction);
    ctx.save();
    ctx.beginPath();
    ctx.rect(split, 0, canvas.width - split, canvas.height);
    ctx.clip();
    ctx.drawImage(rightSource, ...tiles[1]);
    ctx.restore();
  } else {
    for (const tile of tiles.slice(1)) ctx.drawImage(source, ...tile);
  }
}

// Fixed stills use a separate lifetime. The paused clip and its seeks never
// supply either side of the before/after wipe.
export class Editions {
  generation = 0;
  images = null;
  reversed = false;

  reset() {
    this.generation++;
    this.images = null;
  }

  async load(shot) {
    this.reset();
    const ticket = this.generation;
    if (posterIndex(shot) !== Math.floor(shot.frames / 2))
      throw new Error('该机位未提供中点静帧');
    const images = await Promise.all([shot.base, shot.native].map(async source => {
      const image = new Image();
      image.src = source.image;
      await image.decode();
      if (image.naturalWidth !== 2560 || image.naturalHeight !== 1440) throw new Error('静帧尺寸不符');
      return image;
    })).catch(error => {
      if (ticket === this.generation) throw error;
    });
    if (ticket !== this.generation) return false;
    this.images = images;
    return true;
  }

  paint(canvas, engine, view, fraction) {
    if (!this.images) return;
    const left = Number(this.reversed);
    draw(canvas, this.images[left], 'split', [engine, engine], view, fraction, this.images[1 - left]);
  }
}

export class Reel {
  constructor({ attach, render, controls, status }) {
    this.attach = attach;
    this.render = render;
    this.controls = controls;
    this.status = status;
  }

  load(shot, edition) {
    const keep = this.shot === shot && !!this.video && !!shot[edition].video;
    const resume = keep && this.playing;
    const pos = keep ? this.pos : posterIndex(shot);
    this.dispose();
    this.shot = shot;
    this.source = shot[edition];
    this.poster = this.current = null;
    this.pos = pos;
    this.warning = '';
    this.controls();
    this.status('切换机位…', true);
    const img = this.image = new Image();
    img.onload = () => {
      if (this.image !== img) return;
      if (img.naturalWidth !== 2560 || img.naturalHeight !== 1440) return img.onerror();
      this.poster = img;
      if (!this.video) this.still();
    };
    img.onerror = () => {
      if (this.image !== img) return;
      this.badPoster = true;
      if (!this.video) this.still();
    };
    this.badPoster = false;
    img.src = this.source.image;
    if (keep) this.request(pos, resume);
  }

  still() {
    if (!this.poster && !this.badPoster) return;
    this.current = this.poster;
    this.pos = posterIndex(this.shot);
    this.controls();
    this.render();
    this.status(this.poster ? this.warning : '静帧不可用，请检查文件或切换机位');
  }

  dispose() {
    this.playing = false;
    const clip = this.video;
    this.video = null;
    if (!clip) return;
    this.stopTick(clip);
    clip.pause();
    clip.removeAttribute('src');
    clip.load();
    clip.remove();
  }

  open() {
    const clip = this.video = document.createElement('video');
    clip.muted = true;
    clip.playsInline = true;
    clip.preload = 'auto';
    clip.setAttribute('aria-hidden', 'true');
    this.attach(clip);
    const when = (event, action) => clip.addEventListener(event, () => {
      if (this.video === clip) action();
    });
    when('error', () => this.fail('动片无法解码，已返回静帧。可重试。'));
    when('loadedmetadata', () => {
      if (clip.videoWidth !== 2560 || clip.videoHeight !== 1440 ||
          Math.abs(clip.duration * fps - this.shot.frames) > 0.6) {
        return this.fail('尺寸或时长与清单不符，已返回静帧。');
      }
      this.seekToPosition();
    });
    when('loadeddata', () => this.ready());
    when('seeked', () => this.ready());
    when('waiting', () => { if (this.playing) this.status('正在缓冲…'); });
    when('playing', () => { this.status(''); this.tick(); });
    when('ended', () => { this.pause(); this.display(clip.duration); });
    clip.src = this.source.video;
    clip.load();
  }

  fail(message) {
    this.dispose();
    this.warning = message;
    this.still();
  }

  request(index, play = false) {
    if (!this.source?.video) return;
    this.pos = clamp(index, 0, this.shot.frames - 1);
    this.playing = play;
    this.pending = true;
    this.controls();
    if (!this.video) {
      this.status('正在载入动片…');
      this.open();
    } else {
      this.stopTick(this.video);
      this.video.pause();
      if (this.video.readyState >= 1) this.seekToPosition();
    }
  }

  seekToPosition() {
    // Land inside the frame even if the browser rounds the seek timestamp.
    this.video.currentTime = (this.pos + .35) / fps;
  }

  ready() {
    const clip = this.video;
    if (!this.pending || clip.seeking || clip.readyState < 2 ||
        frameAt(clip.currentTime, this.shot.frames) !== this.pos) return;
    this.pending = false;
    this.display(clip.currentTime);
    this.status('');
    if (this.playing) this.run();
  }

  display(seconds) {
    if (this.video.seeking || this.video.readyState < 2) return;
    this.current = this.video;
    this.pos = frameAt(seconds, this.shot.frames);
    this.render();
    this.controls();
  }

  tick() {
    const clip = this.video;
    if (!this.playing || this.tickId != null) return;
    const next = (_, meta) => {
      if (clip !== this.video || !this.playing) return;
      this.tickId = null;
      if (!this.pending) this.display(meta?.mediaTime ?? clip.currentTime);
      this.tick();
    };
    this.tickId = clip.requestVideoFrameCallback ? clip.requestVideoFrameCallback(next) : requestAnimationFrame(next);
  }

  stopTick(clip) {
    if (this.tickId == null) return;
    if (clip.cancelVideoFrameCallback) clip.cancelVideoFrameCallback(this.tickId);
    else cancelAnimationFrame(this.tickId);
    this.tickId = null;
  }

  run() {
    const clip = this.video;
    this.playing = true;
    this.controls();
    clip.play().catch(() => {
      if (this.video === clip && this.playing && !this.pending) {
        this.pause();
        this.status('播放已暂停，点播放继续。');
      }
    });
  }

  pause() {
    if (!this.playing) return;
    this.playing = false;
    this.stopTick(this.video);
    this.video.pause();
    if (!this.pending) this.display(this.video.currentTime);
    this.controls();
    this.status('');
  }

  toggle() {
    if (!this.source?.video) return;
    if (this.playing) return this.pause();
    if (!this.video || this.pos === this.shot.frames - 1) this.request(0, true);
    else if (this.pending) { this.playing = true; this.controls(); }
    else this.run();
  }
}
