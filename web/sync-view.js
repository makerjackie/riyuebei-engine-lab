// Two muted, 30 fps, equal-edit MP4s. Native media elements keep hardware
// decoding available. The comparison never draws, fetches or copies a frame.
const FRAME = 1 / 30;
const SKEW = FRAME - .0005; // Allow for media clocks rounded to milliseconds.
const LOAD_LIMIT = 18_000;
const ACTION_LIMIT = 10_000;
const BUSY = new Set(['loading', 'seeking', 'starting']);
const clampTime = (value, duration) => Math.max(0,
  Math.min(Number.isFinite(value) ? value : 0, duration ? duration - .001 : Infinity));

function rate(video, value) {
  // Some mobile decoders permit only 1x. The common seek barrier still works.
  try { if (video.playbackRate !== value) video.playbackRate = value; } catch {}
}

function release(video) {
  video.pause();
  video.preload = 'none';
  video.removeAttribute('src');
  // Abort any outstanding range request and drop the previous decoder.
  video.load();
}

export class TwinPlayer {
  #pair;
  #doc;
  #host;
  #report;
  #unbind = [];
  #urls = null;
  #phase = 'idle';
  #ready = false;
  #wantPlay = false;
  #position = 0;
  #duration = 0;
  #error = '';
  #suspended = false;
  #last = null;
  #generation = 0;
  #tickId = null;
  #timer = null;
  #frames = [null, null];
  #frameIds = [null, null];
  #lastSeek = [null, null];
  #drifting = null;
  #progress = 0;
  #repairs = [];

  constructor(leftVideo, rightVideo, onState) {
    if (!leftVideo || !rightVideo || leftVideo === rightVideo || typeof onState !== 'function') {
      throw new TypeError('Expected two distinct video elements and an onState callback');
    }
    this.#pair = [leftVideo, rightVideo];
    this.#doc = leftVideo.ownerDocument;
    this.#host = this.#doc.defaultView;
    this.#report = onState;
    this.#suspended = this.#doc.hidden;
    const listen = (target, type, handler) => {
      target.addEventListener(type, handler);
      this.#unbind.push(() => target.removeEventListener(type, handler));
    };
    for (const video of this.#pair) {
      video.autoplay = video.loop = video.controls = false;
      video.defaultMuted = video.muted = video.playsInline = true;
      video.setAttribute('muted', '');
      video.setAttribute('playsinline', '');
      video.setAttribute('webkit-playsinline', '');
      video.preload = 'none';
      listen(video, 'volumechange', () => { if (!video.muted) video.muted = true; });
      // The browser may deliver an old seeked, ended or abort after a source
      // change. Events only wake the clock. Decisions read current state.
      for (const event of ['loadedmetadata', 'loadeddata', 'canplay', 'seeked', 'ended', 'waiting', 'error']) {
        listen(video, event, () => this.#schedule());
      }
    }
    listen(this.#doc, 'visibilitychange', () => this.#hide(this.#doc.hidden));
    listen(this.#host, 'pagehide', () => this.#hide(true));
    listen(this.#host, 'pageshow', () => this.#hide(this.#doc.hidden));
  }

  /** Replace the pair, decode the requested frame and leave it paused. */
  load(urlA, urlB, positionSeconds = 0) {
    if (this.#phase === 'destroyed') return;
    this.#stop();
    this.#urls = [urlA, urlB].map(url => String(url ?? '').trim());
    this.#wantPlay = this.#ready = false;
    this.#error = '';
    this.#duration = 0;
    this.#position = clampTime(positionSeconds, 0);
    this.#phase = 'loading';
    this.#repairs.length = 0;
    if (this.#urls.some(url => !url)) return this.#fail('视频地址无效');
    if (this.#suspended) {
      for (const video of this.#pair) release(video);
    } else {
      this.#attach();
    }
    this.#emit();
  }

  toggle() {
    if (!this.#urls) return;
    if (this.#wantPlay) return this.pause();
    this.#wantPlay = true;
    if (this.#suspended) return;
    // Preserve the user gesture on iOS. Both play() calls happen in this
    // event handler when the media are already positioned.
    if (this.#phase === 'paused') this.#start();
    else this.#schedule();
    this.#emit();
  }

  pause() {
    if (!this.#urls) return;
    this.#wantPlay = false;
    if (this.#phase === 'playing' || this.#phase === 'starting') {
      this.#hold(this.#commonTime());
    }
    this.#emit();
  }

  /** A drag replaces the pending target, including during initial loading. */
  seek(seconds) {
    if (!this.#urls || !Number.isFinite(seconds)) return;
    this.#repairs.length = 0;
    this.#hold(seconds);
    this.#emit();
  }

  destroy() {
    if (this.#phase === 'destroyed') return;
    for (const remove of this.#unbind) remove();
    this.#unbind.length = 0;
    this.#stop();
    this.#urls = null;
    this.#phase = 'destroyed';
    for (const video of this.#pair) release(video);
    this.#report = null;
  }

  #emit() {
    if (!this.#report) return;
    const next = {
      ready: this.#ready, playing: this.#phase === 'playing',
      busy: !this.#suspended && BUSY.has(this.#phase),
      position: this.#position, duration: this.#duration, error: this.#error,
    };
    const prev = this.#last;
    if (prev && prev.ready === next.ready && prev.playing === next.playing &&
        prev.busy === next.busy && prev.error === next.error && prev.duration === next.duration &&
        Math.abs(prev.position - next.position) < (next.playing ? FRAME * .8 : .00001)) return;
    this.#last = next;
    this.#report(next);
  }

  #attach() {
    try {
      this.#pair.forEach((video, i) => {
        video.preload = 'auto';
        if (video.getAttribute('src') === this.#urls[i] && !video.error) return;
        video.src = this.#urls[i];
        video.load();
      });
      this.#arm(LOAD_LIMIT);
      this.#schedule();
    } catch {
      this.#fail('当前浏览器无法载入视频');
    }
  }

  #arm(limit = 0) {
    if (this.#timer !== null) this.#host.clearTimeout(this.#timer);
    this.#timer = null;
    if (!limit || this.#suspended) return;
    const generation = this.#generation;
    const timer = this.#host.setTimeout(() => {
      if (generation === this.#generation && timer === this.#timer) this.#fail('视频载入超时，请重试');
    }, limit);
    this.#timer = timer;
  }

  #stop() {
    ++this.#generation;
    this.#arm();
    if (this.#tickId !== null) this.#host.cancelAnimationFrame(this.#tickId);
    this.#tickId = null;
    this.#drifting = null;
    this.#pair.forEach((video, i) => {
      const id = this.#frameIds[i];
      if (id !== null) video.cancelVideoFrameCallback?.(id);
      this.#frameIds[i] = this.#frames[i] = this.#lastSeek[i] = null;
      video.pause();
      rate(video, 1);
    });
  }

  #fail(message) {
    this.#stop();
    this.#urls = null;
    this.#phase = 'failed';
    this.#wantPlay = this.#ready = false;
    this.#error = message;
    for (const video of this.#pair) release(video);
    this.#emit();
  }

  #hide(hidden) {
    if (hidden === this.#suspended) return;
    this.#suspended = hidden;
    if (!this.#urls) return;
    if (hidden) {
      if (this.#phase === 'playing' || this.#phase === 'starting') {
        this.#position = this.#commonTime();
      }
      this.#stop();
      this.#phase = this.#duration ? 'seeking' : 'loading';
      for (const video of this.#pair) video.preload = 'none';
    } else {
      this.#attach();
    }
    this.#emit();
  }

  #commonTime() {
    const seconds = Math.min(this.#pair[0].currentTime, this.#pair[1].currentTime);
    return clampTime(seconds, this.#duration);
  }

  #hold(seconds) {
    this.#position = clampTime(seconds, this.#duration);
    if (!this.#duration) return;
    if (this.#phase !== 'seeking') this.#stop();
    this.#phase = 'seeking';
    this.#arm(ACTION_LIMIT);
    this.#schedule();
  }

  #schedule() {
    if (!this.#urls || this.#suspended || this.#tickId !== null) return;
    const generation = this.#generation;
    this.#tickId = this.#host.requestAnimationFrame(now => {
      if (generation !== this.#generation) return;
      this.#tickId = null;
      if (this.#pair.some(v => v.error)) return this.#fail('视频无法载入或解码，请重试');
      if (this.#phase === 'loading' && this.#pair.every(v => v.readyState >= 1)) {
        this.#duration = Math.min(...this.#pair.map(v => v.duration));
        if (!(this.#duration > 0 && Number.isFinite(this.#duration))) {
          return this.#fail('无法读取视频时长');
        }
        this.#position = clampTime(this.#position, this.#duration);
        this.#phase = 'seeking';
      }
      if (this.#phase === 'seeking') this.#align(now);
      else if (this.#phase === 'playing') this.#follow(now);
      else if (this.#phase === 'starting') {
        // One play() can take much longer to resolve. Don't let the faster
        // side run visibly ahead while the other is still on the first frame.
        const [a,b] = this.#pair;
        if (Math.abs(a.currentTime - b.currentTime) > 2*FRAME) this.#repair(now, this.#position);
      }
      if (this.#phase !== 'paused' && this.#phase !== 'loading') this.#schedule();
      this.#emit();
    });
  }

  #align(now) {
    let aligned = true;
    for (let i = 0; i < 2; i++) {
      const video = this.#pair[i];
      const last = this.#lastSeek[i];
      const delta = Math.abs(video.currentTime - this.#position);
      const sameFrame = Math.floor(video.currentTime/FRAME) === Math.floor(this.#position/FRAME);
      const settled = delta < .0015 || (last?.target === this.#position && sameFrame);
      if (!video.seeking && video.readyState >= 2 && settled) {
        if (video.videoWidth === 0) return this.#fail('视频没有可显示的画面');
        if (this.#wantPlay && this.#repairs.length && video.readyState < 3 &&
            this.#duration - this.#position > FRAME) aligned = false;
        continue;
      }
      aligned = false;
      // Permit a decode already in flight to complete. If it gets stuck
      // behind a fast scrub, supersede it with the latest target after 90 ms.
      if (last && (last.target === this.#position || (video.seeking && now-last.at < 90))) continue;
      this.#lastSeek[i] = { target: this.#position, at: now };
      try {
        // Seeking just inside frame zero also primes the first image on iOS.
        video.currentTime = this.#position || .001;
      } catch {
        return this.#fail('无法定位到所选画面');
      }
    }
    if (!aligned) return;
    this.#ready = true;
    this.#arm();
    if (this.#wantPlay) return this.#start();
    this.#phase = 'paused';
    for (const video of this.#pair) video.preload = 'metadata';
  }

  #start() {
    const generation = this.#generation;
    this.#phase = 'starting';
    this.#arm(ACTION_LIMIT);
    this.#schedule();
    let count = 0;
    const failed = reason => {
      if (generation !== this.#generation) return;
      this.#fail(reason?.name === 'NotAllowedError'
        ? '浏览器未允许播放，请点按重试' : '当前环境无法同步播放');
    };
    try {
      for (const video of this.#pair) {
        video.preload = 'auto';
        video.muted = true;
        Promise.resolve(video.play()).then(() => {
          if (generation !== this.#generation || ++count !== 2) return;
          this.#arm();
          this.#phase = 'playing';
          this.#progress = this.#host.performance.now();
          this.#pair.forEach((v, i) => this.#observe(v, i, generation));
          this.#schedule();
        }, failed);
      }
    } catch (reason) {
      failed(reason);
    }
  }

  #observe(video, i, generation) {
    if (!video.requestVideoFrameCallback) return;
    const capture = (now, frame) => {
      if (generation !== this.#generation) return;
      this.#frames[i] = { time: frame.mediaTime, due: frame.expectedDisplayTime ?? now };
      this.#frameIds[i] = video.requestVideoFrameCallback(capture);
    };
    this.#frameIds[i] = video.requestVideoFrameCallback(capture);
  }

  #repair(now, position) {
    // A frozen decoder cannot be cured by repeatedly issuing play().
    this.#repairs = this.#repairs.filter(t => now-t < 7000);
    if (this.#repairs.length >= 3) return this.#fail('视频同步中断，请重试');
    this.#repairs.push(now);
    this.#hold(position);
  }

  #follow(now) {
    const [a, b] = this.#pair;
    if (a.ended || b.ended || Math.max(a.currentTime, b.currentTime) >= this.#duration-.0001) {
      this.#hold(0);
      return;
    }
    const position = this.#commonTime();
    if (position !== this.#position) this.#progress = now;
    this.#position = position;
    let delta = a.currentTime - b.currentTime;
    const [l, r] = this.#frames;
    // Only compare frames that reached the compositor at the same refresh.
    // Their timestamps can expose a late decoder behind two matching clocks.
    if (l && r && Math.abs(l.due-r.due) < 8 && now-Math.min(l.due,r.due) < 80 &&
        Math.abs(l.time-r.time) > Math.abs(delta)) delta = l.time-r.time;
    const gap = Math.abs(delta);
    if (gap >= SKEW) this.#drifting ??= now;
    else this.#drifting = null;
    const starved = (a.readyState < 3 || b.readyState < 3) && gap >= SKEW;
    if (a.paused || b.paused || a.seeking || b.seeking || starved || gap >= FRAME*4 ||
        now-this.#progress > 800 || (this.#drifting !== null && now-this.#drifting > 1250)) {
      return this.#repair(now, position);
    }
    // Slow the leading decoder briefly. Never skip frames on a slower device
    // to catch up. Hysteresis prevents toggling the rate on every refresh.
    const slow = gap > FRAME*2 ? .89 : .945;
    rate(a, delta > (a.playbackRate < 1 ? FRAME*.32 : SKEW) ? slow : 1);
    rate(b, -delta > (b.playbackRate < 1 ? FRAME*.32 : SKEW) ? slow : 1);
  }
}
