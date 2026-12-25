import { center, clamp, draw, Editions, engines, fps, frameAt, posterIndex, Reel } from './atlas.mjs';

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const pad = n => String(n).padStart(2, '0');
function chapterTime(frame) {
  const ticks = Math.round(frame * 100 / fps);
  return pad(Math.floor(ticks / 6000)) + ':' + pad(Math.floor(ticks / 100) % 60) + '.' + pad(ticks % 100);
}
const icon = (selector, name) => $(selector + ' use').setAttribute('href', '#i-' + name);
const pressed = (el, value) => el.setAttribute('aria-pressed', String(value));
const elem = (tag, text) => {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  return el;
};

const canvas = $('canvas'), deck = $('#deck'), screen = $('#screen'), divider = $('#divider');
const seek = $('#seek'), rail = $('#shots'), cinema = $('#cinema'), film = $('#film');
const oceanFilm = $('#oceanFilm');
const selects = [$('#left'), $('#right')];
const hints = {
  bay: '先看渔船之间的金色反光，再看远山轮廓。点「前后」对照同一引擎的首版和四版。',
  skyline: '顺着桥面看向对岸，比较远处楼群的清晰度和空气透视。',
  plaza: '看门厅玻璃后的结构、挑檐下的阴影和地砖接缝。',
  sail: '看弧面上的板缝、穿孔和斜撑，留意移动时细线是否闪烁。',
  arc: '看两座贝壳依次重叠时，背光面的接缝和层次。',
  coast: '把水面放大到 2×，看看波纹如何打散岸墙的倒影，再比较逆光处的海面亮度。',
  crest: '看屋脊的细边和远山能否分开，观察高光里的细节。',
  steps: '对照檐下的暗部、门厅的玻璃和脚下的灯光倒影。',
  dusk: '从点亮的贝壳下缘看到顶部，再看天空与水面的冷暖变化。'
};

let shots = [], index = 0, edition = 'native', mode = 'grid', blind = false;
let pair = [0, 2], fraction = .5, view = center(1, .5, .5);
let editionEngine = 2, resume = false, pairFraction = .5;
const before = new Editions();
const versionNames = () => before.reversed ? ['四版', '首版'] : ['首版', '四版'];
const name = i => blind ? 'ABCD'[i] : engines[i];
function status(line, busy = false) {
  screen.setAttribute('aria-busy', String(busy));
  $('#status').textContent = line;
  $('#status').hidden = !line;
}
const reel = new Reel({
  attach: video => screen.append(video),
  render, controls,
  status(line, busy) { if (mode !== 'before') status(line, busy); }
});

function render() {
  if (mode === 'before') return before.paint(canvas, editionEngine, view, fraction);
  if (reel.current) {
    if (reel.current === reel.video && (reel.video.seeking || reel.video.readyState < 2)) return;
    draw(canvas, reel.current, mode, pair, view, fraction);
  } else if (reel.badPoster) {
    canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
  }
}

function controls() {
  if (reel.playing && !oceanFilm.paused) oceanFilm.pause();
  const f = reel.pos, first = reel.shot.first ?? 0, last = reel.shot.frames - 1;
  seek.value = f;
  seek.style.setProperty('--progress', (f / Math.max(last, 1) * 100) + '%');
  seek.setAttribute('aria-valuetext', '原轨第 ' + (first + f) + ' 帧');
  $('#frame').textContent = 'F ' + String(first + f).padStart(3, '0') + ' / ' + String(first + last).padStart(3, '0');
  $('#prev').disabled = f === 0;
  $('#next').disabled = f === last;
  const play = $('#play'), label = reel.playing ? '暂停' : '同步播放';
  if (play.title !== label + ' (空格)') {
    icon('#play', reel.playing ? 'pause' : 'play');
    play.title = label + ' (空格)';
    play.setAttribute('aria-label', label);
  }
}

function describe() {
  if (mode === 'before') {
    canvas.setAttribute('aria-label', [shots[index].name, name(editionEngine), ...versionNames(), '中点静帧'].join(' · '));
    $('#hint').textContent = view.scale > 1 ? '拖动画面平移，双击还原' : '拖动白线，对比同一引擎的两版画面';
    return;
  }
  const ids = mode === 'grid' ? [0, 1, 2, 3] : mode === 'single' ? [pair[0]] : pair;
  canvas.setAttribute('aria-label', [shots[index]?.name, ...ids.map(name)].join(' · '));
  $('#hint').textContent = view.scale > 1
    ? '拖动画面平移，双击还原'
    : mode === 'split' ? '拖动白线，点名称换引擎' : '双击放大，点名称切换单屏';
  if (mode === 'single' && view.scale === 1) $('#hint').textContent = '双击放大，点名称换引擎';
}

function applyView() {
  const comparing = mode === 'before';
  $('#editions').hidden = comparing;
  $('#editionPick').hidden = !comparing;
  if (comparing) {
    $('#editionEngine').replaceChildren(...engines.map((_, i) => new Option(name(i), String(i))));
    $('#editionEngine').value = editionEngine;
  }
  for (const btn of $$('#modes button')) pressed(btn, btn.dataset.mode === mode);
  screen.dataset.mode = mode;
  $('#gridLabels').hidden = mode !== 'grid';
  $$('#gridLabels button').forEach((button, i) => {
    button.textContent = name(i);
    button.title = '单独查看 ' + name(i);
  });
  $('#pair').hidden = mode === 'grid';
  divider.hidden = $('#swap').hidden = selects[1].parentElement.hidden = mode !== 'split' && !comparing;
  for (const [i, select] of selects.entries()) {
    select.replaceChildren(...engines.map((_, id) => new Option(name(id), String(id))));
    select.value = pair[i];
    select.parentElement.querySelector('strong').textContent = comparing ? versionNames()[i] : name(pair[i]);
    select.setAttribute('aria-label', mode === 'single' ? '选择画面' : i ? '右侧画面' : '左侧画面');
  }
  pressed($('#blind'), blind);
  icon('#blind', blind ? 'show' : 'hide');
  $('#blind span').textContent = blind ? '揭晓' : '盲看';
  $('#blind').title = blind ? '显示引擎名称 (B)' : '隐藏引擎名称 (B)';
  describe();
  split(fraction);
}

function chooseSide(i, selected) {
  if (selected === pair[1 - i]) pair[1 - i] = pair[i];
  pair[i] = selected;
  applyView();
}

function split(at) {
  fraction = clamp(at, 0, 1);
  divider.style.left = fraction * 100 + '%';
  divider.setAttribute('aria-valuenow', Math.round(fraction * 100));
  const left = mode === 'before' ? versionNames()[0] : name(pair[0]);
  divider.setAttribute('aria-valuetext', left + ' 占 ' + Math.round(fraction * 100) + '%');
  render();
}

function zoom(scale, x = view.x, y = view.y) {
  view = center(clamp(scale, 1, 4), x, y);
  screen.classList.toggle('zoomed', view.scale > 1);
  for (const btn of $$('#zoom button')) pressed(btn, +btn.dataset.scale === view.scale);
  describe();
  render();
}

function transport(shot) {
  const comparing = mode === 'before', motion = !comparing && !!shot[edition].video;
  $('#size').textContent = comparing ? '2 × 1280 × 720' : '4 × 1280 × 720' + (motion ? '  ·  30 fps' : '');
  $('#motion').hidden = !motion;
  $('#still').hidden = motion;
  const f = posterIndex(shot) + (shot.first ?? 0);
  $('#still').textContent = comparing ? '仅中点静帧 · F ' + f : '静帧 · F ' + f;
  seek.max = shot.frames - 1;
}

async function loadEditions(shot) {
  status('正在对齐两版静帧…', true);
  try {
    if (!await before.load(shot)) return;
    render();
    status('');
  } catch {
    if (mode !== 'before' || shot !== shots[index]) return;
    canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height);
    status('无法载入两版中点静帧，请切换机位。');
  }
}

function changeMode(next) {
  if (next === mode) return;
  const wasBefore = mode === 'before', shot = shots[index];
  if (next === 'before') {
    if (mode !== 'grid') editionEngine = pair[0];
    resume = reel.playing;
    reel.pause();
    before.reversed = false;
    pairFraction = fraction;
    fraction = .5;
  }
  mode = next;
  if (mode === 'before') {
    transport(shot);
    loadEditions(shot);
  } else if (wasBefore) {
    before.reset();
    fraction = pairFraction;
    transport(shot);
    status('');
    if (reel.shot !== shot) reel.load(shot, edition);
    else if (resume && reel.video && !reel.playing) reel.toggle();
    else if (reel.badPoster && !reel.video) reel.still();
    controls();
  }
  applyView();
}

function load(indexToUse, version) {
  if (!shots[indexToUse]) return;
  const changed = index !== indexToUse;
  index = indexToUse;
  edition = version;
  const shot = shots[index];
  for (const button of $$('#editions button')) pressed(button, button.dataset.edition === edition);
  for (const [i, button] of [...rail.children].entries()) {
    pressed(button, i === index);
  }
  const chosen = rail.children[index];
  // Scroll only the strip, leaving the viewer at its current page position.
  if (changed) {
    const r = rail.getBoundingClientRect(), box = chosen.getBoundingClientRect();
    if (box.left < r.left || box.right > r.right)
      rail.scrollLeft += box.left - r.left + (box.width - r.width) / 2;
    if (box.top < r.top || box.bottom > r.bottom)
      rail.scrollTop += box.top - r.top + (box.height - r.height) / 2;
  }
  $('#count').textContent = pad(index + 1) + ' / ' + pad(shots.length);
  $('#eye').textContent = shot.hint || hints[shot.id] || '对照同一局部的阴影、反光和远景。';
  transport(shot);
  if (mode === 'before') loadEditions(shot);
  else reel.load(shot, edition);
  if (changed) zoom(1);
  describe();
}

function setupStrip() {
  for (const [i, shot] of shots.entries()) {
    const btn = elem('button'), thumb = elem('span'), img = new Image();
    btn.type = 'button';
    btn.className = 'shot';
    thumb.className = 'thumb';
    img.loading = i === 0 ? 'eager' : 'lazy';
    img.alt = '';
    img.draggable = false;
    img.classList.toggle('preview', !!shot.thumb);
    img.src = shot.thumb || shot.native.image;
    thumb.append(img);
    const caption = elem('span', shot.name);
    const seconds = shot.frames / fps;
    caption.append(elem('small', pad(i + 1) + '  /  ' + (shot.native.video ? Number(seconds.toFixed(2)) + 's' : shot.id)));
    btn.append(thumb, caption);
    btn.addEventListener('click', () => { if (i !== index) load(i, edition); });
    rail.append(btn);
  }
}

let drag = null, lastTap = null;
function dragLine(e) {
  const r = canvas.getBoundingClientRect();
  split((e.clientX - r.left) / r.width);
}
function tap(e) {
  const when = performance.now(), x = e.clientX, y = e.clientY;
  if (lastTap && when - lastTap.when < 340 && Math.hypot(lastTap.x - x, lastTap.y - y) < 24) {
    const r = canvas.getBoundingClientRect(), n = mode === 'grid' ? 2 : 1;
    const u = clamp((x - r.left) / r.width, 0, .99999);
    const v = clamp((y - r.top) / r.height, 0, .99999);
    if (view.scale === 1) zoom(2, (u * n) % 1, (v * n) % 1);
    else zoom(1);
    lastTap = null;
  } else lastTap = { when, x, y };
}

function setupGestures() {
  divider.addEventListener('pointerdown', e => {
    if (!e.isPrimary || e.button !== 0) return;
    divider.setPointerCapture(e.pointerId);
    dragLine(e);
  });
  divider.addEventListener('pointermove', e => {
    if (divider.hasPointerCapture(e.pointerId)) dragLine(e);
  });
  divider.addEventListener('dblclick', () => split(.5));
  divider.addEventListener('keydown', e => {
    const d = e.shiftKey ? .1 : .01;
    const value = { ArrowLeft: fraction - d, ArrowRight: fraction + d, Home: 0, End: 1 }[e.key];
    if (value == null) return;
    e.preventDefault();
    split(value);
  });
  canvas.addEventListener('pointerdown', e => {
    if (!e.isPrimary || e.button !== 0) return;
    canvas.setPointerCapture(e.pointerId);
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, view, moved: false };
  });
  canvas.addEventListener('pointermove', e => {
    if (drag?.id !== e.pointerId) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    if (view.scale === 1) return;
    const ratio = (mode === 'grid' ? 2 : 1) / view.scale;
    view = center(view.scale, drag.view.x - dx * ratio / canvas.clientWidth, drag.view.y - dy * ratio / canvas.clientHeight);
    render();
  });
  canvas.addEventListener('pointerup', e => {
    if (drag?.id !== e.pointerId) return;
    if (!drag.moved) tap(e);
    drag = null;
  });
  canvas.addEventListener('pointercancel', () => { drag = lastTap = null; });
}

function expanded(value) {
  deck.classList.toggle('expanded', value);
  icon('#expand', value ? 'contract' : 'expand');
  const label = value ? '退出全屏' : '全屏';
  $('#expand').setAttribute('aria-label', label);
  $('#expand').title = label + ' (F)';
}

async function fullscreen() {
  if (document.fullscreenElement === deck) {
    await document.exitFullscreen();
  } else if (deck.classList.contains('expanded')) {
    expanded(false);
  } else {
    expanded(true);
    // The fixed deck also works on browsers without element fullscreen.
    try { await deck.requestFullscreen?.(); } catch { /* keep expanded layout */ }
  }
}

function keys(e) {
  if (e.defaultPrevented || e.altKey || e.metaKey || e.ctrlKey || cinema.open ||
      e.target.closest('#prompts,#measurements,#advice,#press,#credits') ||
      e.target.matches('select, input, textarea, [contenteditable]')) return;
  if (e.key === ' ' && e.target.closest('button, summary')) return;
  const key = e.key.toLowerCase();
  if (mode === 'before' && [' ', 'arrowleft', 'arrowright'].includes(key)) return;
  if (/^[1-9]$/.test(key)) {
    if (+key <= shots.length && +key !== index + 1) load(+key - 1, edition);
    return;
  }
  const actions = {
    b: () => $('#blind').click(), f: fullscreen,
    x: () => { if (mode === 'split' || mode === 'before') $('#swap').click(); },
    escape: () => { if (deck.classList.contains('expanded')) fullscreen(); },
    ' ': () => reel.toggle(),
    arrowleft: () => reel.request(reel.pos - 1), arrowright: () => reel.request(reel.pos + 1),
    '=': () => zoom(view.scale + 1), '+': () => zoom(view.scale + 1),
    '-': () => zoom(view.scale - 1), '0': () => zoom(1)
  };
  if (!Object.hasOwn(actions, key)) return;
  e.preventDefault();
  actions[key]();
}

function bind() {
  for (const i of engines.keys()) {
    const button = elem('button');
    button.type = 'button';
    button.className = 'badge';
    button.addEventListener('click', () => { mode = 'single'; chooseSide(0, i); });
    $('#gridLabels').append(button);
  }
  for (const button of $$('#editions button')) button.addEventListener('click', () => {
    if (button.dataset.edition !== edition) load(index, button.dataset.edition);
  });
  for (const button of $$('#modes button')) button.addEventListener('click', () => {
    changeMode(button.dataset.mode);
  });
  $('#editionEngine').addEventListener('change', e => {
    editionEngine = +e.target.value;
    applyView();
  });
  for (const button of $$('#zoom button')) button.addEventListener('click', () => zoom(+button.dataset.scale));
  selects.forEach((s, i) => s.addEventListener('change', () => chooseSide(i, +s.value)));
  $('#swap').addEventListener('click', () => {
    if (mode === 'before') before.reversed = !before.reversed;
    else pair.reverse();
    applyView();
  });
  $('#blind').addEventListener('click', () => { blind = !blind; applyView(); });
  $('#expand').addEventListener('click', fullscreen);
  document.addEventListener('fullscreenchange', () => expanded(document.fullscreenElement === deck));
  $('#play').addEventListener('click', () => reel.toggle());
  $('#prev').addEventListener('click', () => reel.request(reel.pos - 1));
  $('#next').addEventListener('click', () => reel.request(reel.pos + 1));
  seek.addEventListener('input', () => reel.request(+seek.value));
  document.addEventListener('visibilitychange', () => { if (document.hidden) reel.pause(); });
  document.addEventListener('keydown', keys);
  new ResizeObserver(render).observe(canvas);
  setupGestures();
}

function addTable(parent, { rows, name: heading, id, link, summary, footnote, zipColumns = [] }) {
  const container = elem('section');
  parent.append(container);
  if (id && link) {
    const jump = elem('a', link);
    container.id = id;
    jump.href = '#' + id;
    $('#factLinks').append(jump);
    $('#factLinks').hidden = false;
  }
  if (heading) container.append(elem('h3', heading));
  if (summary) container.append(elem('p', summary));
  const region = elem('div'), table = elem('table');
  region.className = 'tableScroll';
  region.setAttribute('role', 'region');
  region.setAttribute('aria-label', (heading || '实测数据') + '，可横向滚动');
  region.tabIndex = 0;
  // Both editions share a single scale. Only full archives in MB enter this chart.
  const totals = rows.slice(1).flatMap(row => zipColumns.map(j => parseFloat(row[j])));
  const max = Math.max(0, ...totals);
  for (const [i, row] of rows.entries()) {
    const tr = elem('tr');
    for (const [j, value] of row.entries()) {
      const td = elem(i && j ? 'td' : 'th', value);
      if (!i || !j) td.scope = i ? 'row' : 'col';
      if (i && max > 0 && zipColumns.includes(j)) {
        td.className = j === zipColumns[0] ? 'amount latest' : 'amount';
        td.style.setProperty('--proportion', String(parseFloat(value) / max));
      }
      tr.append(td);
    }
    const part = i ? 'tbody' : 'thead';
    if (!table.querySelector(part)) table.append(elem(part));
    table.querySelector(part).append(tr);
  }
  region.append(table);
  container.append(region);
  if (footnote) {
    const p = elem('p', footnote);
    p.className = 'footnote';
    container.append(p);
  }
}

function setupOcean(src) {
  const panel = $('#ocean'), clip = oceanFilm, button = $('#oceanPlay');
  const split = $('#oceanSplit'), line = $('#oceanDivider'), range = $('#oceanSeek');
  const target = $('#oceanCanvas'), ctx = target.getContext('2d', { alpha: false });
  const { width, height } = target, last = +range.max, message = $('#oceanStatus');
  let tick = null;

  function paint(time = clip.currentTime) {
    if (!panel.open || clip.readyState < 2 || clip.seeking || button.disabled) return;
    // Preserve the same horizontal coordinate in both halves of the one decoded frame.
    const x = Math.round(width * +split.value / 100), rest = width - x;
    if (x) ctx.drawImage(clip, 0, 0, x, height, 0, 0, x, height);
    if (rest) ctx.drawImage(clip, width + x, 0, rest, height, x, 0, rest, height);
    const frame = frameAt(time, last + 1);
    range.value = frame;
    range.style.setProperty('--progress', (frame / last * 100) + '%');
    $('#oceanFrame').textContent = 'F ' + String(frame).padStart(3, '0') + ' / ' + last;
    message.hidden = true;
  }
  function schedule() {
    if (clip.paused || !panel.open || tick != null) return;
    const next = (_, info) => {
      tick = null;
      paint(info?.mediaTime);
      schedule();
    };
    tick = clip.requestVideoFrameCallback?.(next) ?? requestAnimationFrame(next);
  }
  function updateButton() {
    icon('#oceanPlay', clip.paused ? 'play' : 'pause');
    button.setAttribute('aria-label', clip.paused ? '播放海面对照' : '暂停海面对照');
  }
  function play() {
    if (button.disabled || cinema.open || document.hidden) return;
    resume = false;
    reel.pause();
    film.pause();
    if (!clip.src) clip.src = src;
    clip.play().catch(error => {
      if (error.name === 'AbortError' || button.disabled || !panel.open) return;
      message.textContent = '请点播放继续';
      message.hidden = false;
      updateButton();
    });
  }
  function fail() {
    clip.pause();
    button.disabled = range.disabled = true;
    message.textContent = '无法读取海面动片，请核对视频格式和尺寸。';
    message.hidden = false;
  }
  clip.addEventListener('error', fail);
  clip.addEventListener('loadedmetadata', () => {
    if (clip.videoWidth !== 2 * width || clip.videoHeight !== height ||
        Math.round(clip.duration * fps) !== last + 1) return fail();
    range.disabled = false;
  });
  clip.addEventListener('play', updateButton);
  clip.addEventListener('playing', schedule);
  clip.addEventListener('loadeddata', () => paint());
  clip.addEventListener('seeked', () => paint());
  clip.addEventListener('pause', () => {
    if (tick != null) {
      if (clip.cancelVideoFrameCallback) clip.cancelVideoFrameCallback(tick);
      else cancelAnimationFrame(tick);
      tick = null;
    }
    updateButton();
    paint();
  });
  split.addEventListener('input', () => {
    line.style.left = split.value + '%';
    // Keep each caption on its own side, including on narrow phones.
    const available = target.clientWidth * +split.value / 100;
    const [left, right] = $('#oceanLabels').children;
    left.style.visibility = available < left.offsetWidth + 20 ? 'hidden' : '';
    right.style.visibility = target.clientWidth - available < right.offsetWidth + 20 ? 'hidden' : '';
    paint();
  });
  range.addEventListener('input', () => {
    const requested = +range.value;
    clip.pause();
    clip.currentTime = (requested + .35) / fps;
  });
  button.addEventListener('click', () => clip.paused ? play() : clip.pause());
  panel.addEventListener('keydown', e => e.stopPropagation());
  panel.addEventListener('toggle', () => {
    if (!panel.open) return clip.pause();
    panel.scrollIntoView({ block: 'nearest' });
    play();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) clip.pause(); });
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => {
      if (panel.open && !entry.isIntersecting) clip.pause();
    }).observe(panel);
  }
  $('#oceanLink').hidden = false;
  $('#oceanLink').addEventListener('click', () => { panel.open = true; });
  panel.hidden = false;
  const visit = () => {
    if (location.hash !== '#ocean') return;
    panel.open = true;
    panel.scrollIntoView({ block: 'center' });
  };
  window.addEventListener('hashchange', visit);
  visit();
}

function editorial(data) {
  if (data.production) {
    $('#production').textContent = data.production + (data.film && data.filmNote ? data.filmNote : '');
    $('#production').hidden = false;
  }
  const tables = data.tables || [], root = $('#tables');
  if (data.rows?.length) addTable(root, { rows: data.rows });
  for (const t of data.capture || []) addTable(root, t);
  for (const t of tables.filter(t => t.featured && !t.archive)) addTable(root, t);
  for (const t of data.delivery || []) addTable(root, t);
  for (const t of tables.filter(t => !t.featured && !t.archive)) addTable(root, t);
  if (tables.some(t => t.archive)) {
    const history = elem('details');
    history.append(elem('summary', '查看二版的调校、录制和启动复测记录'));
    for (const t of tables.filter(t => t.archive)) addTable(history, t);
    root.append(history);
  }
  for (const note of data.notes || []) $('#notes').append(elem('li', note));
  const measured = !!$('#tables').children.length || !!$('#notes').children.length;
  $('#measurements').hidden = $('a[href="#measurements"]').hidden = !measured;
  if (data.prompts?.length) setupPrompts(data.prompts);
  if (data.ocean) setupOcean(data.ocean);
  if (!data.film) return;
  $('#publicSite').hidden = $('#watch').hidden = false;
  film.src = $('#filmLink').href = data.film;
  function runtime(frames) {
    if (!Number.isSafeInteger(frames) || frames < 1) return;
    const text = frames.toLocaleString('en-US') + ' 帧 · ' + (frames / fps).toFixed(2) + ' 秒';
    $('#runtime').textContent = text;
    $('#watch').title = '看完整对比片 · ' + text;
  }
  runtime(data.filmFrames);
  if (!data.filmFrames) film.addEventListener('loadedmetadata', () => runtime(Math.round(film.duration * fps)));
  if (data.captions) {
    const track = elem('track');
    Object.assign(track, { kind: 'subtitles', label: '中文旁白', srclang: 'zh-CN', src: data.captions });
    film.append(track);
  }
  if (data.chapters?.length) {
    const chapters = $('#chapters');
    chapters.hidden = false;
    const marks = data.chapters.map(({ name, frame }) => {
      const button = elem('button', name);
      button.type = 'button';
      button.title = chapterTime(frame) + ' · 第 ' + frame + ' 帧';
      button.setAttribute('aria-label', name);
      button.append(elem('small', chapterTime(frame)));
      button.addEventListener('click', () => {
        film.currentTime = (frame + .35) / fps;
      });
      chapters.append(button);
      return { button, frame };
    });
    let selected = null;
    function highlight() {
      const current = Math.floor(film.currentTime * fps + .001);
      marks.forEach(({ button, frame }, i) => {
        const active = frame <= current && (!marks[i + 1] || marks[i + 1].frame > current);
        button.setAttribute('aria-current', String(active));
        if (!active || selected === button) return;
        selected = button;
        if (cinema.open && chapters.scrollWidth > chapters.clientWidth) {
          const rect = button.getBoundingClientRect(), bounds = chapters.getBoundingClientRect();
          if (rect.left < bounds.left || rect.right > bounds.right)
            chapters.scrollLeft += rect.left - bounds.left + (rect.width - bounds.width) / 2;
        }
      });
    }
    film.addEventListener('timeupdate', highlight);
    highlight();
  }
  $('#watch').addEventListener('click', () => {
    reel.pause();
    oceanFilm.pause();
    cinema.showModal();
    film.play().catch(() => { if (film.error) $('#filmError').hidden = false; });
  });
  film.addEventListener('error', () => { $('#filmError').hidden = false; });
  $('#close').addEventListener('click', () => cinema.close());
  cinema.addEventListener('close', () => film.pause());
  if (data.covers?.length || data.copy || data.title) setupPress(data);
}

function choices(root, items, display) {
  const buttons = items.map((item, i) => {
    const button = elem('button', item.name || '方案 ' + (i + 1));
    button.type = 'button';
    button.addEventListener('click', () => choose(i));
    return button;
  });
  function choose(i) {
    buttons.forEach((button, j) => pressed(button, i === j));
    display(items[i]);
  }
  root.replaceChildren(...buttons);
  root.hidden = items.length < 2;
  choose(0);
}

// Local HTTP playback usually lacks the secure-context clipboard API.
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const field = elem('textarea'), previous = document.activeElement;
    field.value = text;
    field.readOnly = true;
    field.style.cssText = 'position:fixed;left:-120vw;top:0';
    document.body.append(field);
    field.select();
    try { return document.execCommand('copy'); } catch { return false; }
    finally {
      field.remove();
      previous?.focus({ preventScroll: true });
    }
  }
}

function copyControl(button) {
  const label = button.textContent;
  let text, timer, revision = 0;
  button.addEventListener('click', async () => {
    const request = ++revision;
    clearTimeout(timer);
    const success = await copyText(text);
    if (revision !== request) return;
    button.textContent = success ? '已复制' : '请选中文字复制';
    timer = setTimeout(() => { button.textContent = label; }, 2500);
  });
  return value => {
    revision++;
    clearTimeout(timer);
    text = value;
    button.hidden = !text;
    button.textContent = label;
  };
}

function setupPrompts(items) {
  $('#prompts').hidden = $('#promptLink').hidden = false;
  const copy = copyControl($('#copyPrompt'));
  choices($('#promptChoices'), items, item => {
    $('#promptSource').textContent = item.source;
    $('#promptBody').textContent = item.text;
    copy(item.text);
  });
}

function setupPress(data) {
  $('#press').hidden = $('#pressLink').hidden = false;
  const both = copyControl($('#copyText')), title = copyControl($('#copyTitle')), body = copyControl($('#copyBody'));
  choices($('#pressChoices'), [data, ...(data.alternatives || [])], item => {
    $('#covers').replaceChildren(...(item.covers || []).map(cover => {
      const link = elem('a'), image = new Image();
      image.loading = 'lazy';
      image.src = link.href = cover.src;
      image.alt = [item.name, cover.name].filter(Boolean).join(' · ');
      link.target = '_blank';
      link.rel = 'noopener';
      link.append(image, elem('span', cover.name + ' ↗'));
      return link;
    }));
    $('#title').textContent = item.title || '';
    $('#copy').textContent = item.copy || '';
    both([item.title, item.copy].filter(Boolean).join('\n\n'));
    title(item.title);
    body(item.copy);
  });
}

async function start() {
  const response = await fetch('data.json', { cache: 'no-cache' });
  if (!response.ok) throw new Error('读取 data.json 失败');
  const data = await response.json();
  shots = data.shots;
  if (!shots?.length || !shots.every(s => s.native?.image && s.base?.image && Number.isInteger(s.frames) &&
      Number.isInteger(s.first ?? 0) && (s.first ?? 0) >= 0 &&
      s.frames > 0 && Number.isInteger(posterIndex(s)) && posterIndex(s) >= 0 && posterIndex(s) < s.frames))
    throw new Error('请核对机位清单和静帧序号');
  const paths = shots.flatMap(s => [s.thumb, s.base.image, s.base.video, s.native.image, s.native.video]);
  paths.push(data.film, data.captions, data.ocean);
  for (const item of [data, ...(data.alternatives || [])]) paths.push(...(item.covers || []).map(c => c.src));
  if (paths.some(path => path && new URL(path, location.href).origin !== location.origin))
    throw new Error('画面与影片应与页面位于同一来源');
  setupStrip();
  bind();
  applyView();
  load(0, 'native');
  editorial(data);
  if (['#prompts', '#press', '#measurements', '#advice', '#credits', '#water-settings', '#capture'].includes(location.hash))
    $(location.hash).scrollIntoView({ block: 'start' });
}

start().catch(error => {
  console.error(error);
  reel.status('未能加载对照页，请通过 HTTP 打开并检查 data.json。');
});
