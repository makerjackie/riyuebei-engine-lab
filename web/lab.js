import { engines, shots, fps, poster, footage, two } from './data.js';
import { TwinPlayer } from './sync-view.js';
import { prepareEdition, tell } from './press.js';

const $ = selector => document.querySelector(selector);
const icon = (element, name) => element.querySelector('use').setAttribute('href', '#i-' + name);
const screen = $('#screen'), wipe = $('#wipe'), seek = $('#seek'), play = $('#play');
const images = [$('#left img'), $('#right img')], videos = [$('#left video'), $('#right video')];
const selectors = [$('#a'), $('#b')], names = Object.keys(engines);
const splitTab = $('#split-tab'), blindTab = $('#blind-tab');
const theatre = $('#focus'), cinema = $('#cinema'), quiz = $('#quiz');
const pair = ['three', 'unreal'];
let view = shots[0], fraction = 54, blind = false, answer = '', revealed = false;
let player = null, active = false, hasMotion = false, noteTimer = 0;
let generation = 0, failed = false;
let previousQuestion = -1;
const rail = $('#shots');

function chooseShot(shot) {
  if (shot === view) return;
  view = shot;
  reset();
  // Scroll just the horizontal strip. Leave the page where the user put it.
  const item = rail.querySelector('[aria-pressed=true]');
  if (rail.scrollWidth > rail.clientWidth) {
    const left = item.getBoundingClientRect().left - rail.getBoundingClientRect().left;
    rail.scrollBy({left: left - (rail.clientWidth - item.offsetWidth) / 2, behavior: 'instant'});
  }
}

function setupStrip() {
  for (const [i, shot] of shots.entries()) {
    const item = document.createElement('button');
    item.className = 'shot';
    item.type = 'button';
    const thumb = new Image();
    thumb.alt = '';
    thumb.src = 'thumbs/' + shot.id + '.webp';
    thumb.addEventListener('error', () => { thumb.src = poster('unity', shot.id); }, {once:true});
    thumb.draggable = false;
    const label = document.createElement('span');
    const title = document.createElement('strong');
    const duration = document.createElement('time');
    const index = document.createElement('span');
    index.className = 'shot-index';
    index.textContent = two(i+1);
    title.textContent = shot.name;
    duration.textContent = '00:' + two(shot.count / fps);
    duration.dateTime = 'PT' + shot.count / fps + 'S';
    label.append(title, duration);
    item.append(thumb, label, index);
    item.addEventListener('click', () => chooseShot(shot));
    rail.append(item);
  }
}

function move(value) {
  fraction = Math.min(100, Math.max(0, value));
  screen.style.setProperty('--split', fraction + '%');
  wipe.setAttribute('aria-valuenow', Math.round(fraction));
  wipe.setAttribute('aria-valuetext', engines[pair[0]].title + ' ' + Math.round(fraction) + '%');
}
function drag(event) {
  const rect = screen.getBoundingClientRect();
  move((event.clientX - rect.left) * 100 / rect.width);
}
wipe.addEventListener('pointerdown', event => {
  if (!event.isPrimary || event.button !== 0) return;
  wipe.setPointerCapture(event.pointerId);
  drag(event);
});
wipe.addEventListener('pointermove', event => {
  if (event.isPrimary && wipe.hasPointerCapture(event.pointerId)) drag(event);
});
wipe.addEventListener('dblclick', () => move(50));
wipe.addEventListener('keydown', event => {
  const delta = event.shiftKey ? 10 : 2;
  const next = {ArrowLeft:fraction-delta,ArrowRight:fraction+delta,Home:0,End:100}[event.key];
  if (next == null) return;
  event.preventDefault();
  move(next);
});

function showNote(line = '', hideAfter = 0) {
  clearTimeout(noteTimer);
  const el = $('#screen-note');
  el.textContent = line;
  el.hidden = !line;
  if (line && hideAfter) noteTimer = setTimeout(() => { el.hidden = true; }, hideAfter);
}
function paintSeek(frame) {
  const n = Math.min(view.count - 1, Math.max(0, Math.round(frame)));
  seek.value = String(n);
  seek.style.setProperty('--progress', (n / (view.count - 1) * 100) + '%');
  seek.setAttribute('aria-valuetext', '第 ' + n + ' 帧，共 ' + view.count + ' 帧，编号从 0 开始');
  $('#clock').textContent = (n/fps).toFixed(2).padStart(5, '0') + ' / ' + view.count/fps + 's';
}
function playState(playing) {
  icon(play, playing ? 'pause' : 'play');
  play.querySelector('span').textContent = playing ? '暂停画面' : '同步播放';
}
function unload() {
  player?.destroy();
  player = null;
  active = false;
  screen.classList.remove('live');
  playState(false);
  showNote();
}
function showStatus(status) {
  if (status.error) {
    failed = true;
    unload();
    paintSeek(view.count / 2);
    showNote(status.error + '，已切回静帧。可再试一次。', 4800);
    return;
  }
  if (status.ready) screen.classList.add('live');
  if (status.busy && !status.ready) showNote('正在对齐两个镜头…');
  else if (status.ready) showNote();
  if (status.ready && !status.busy) active = status.playing;
  playState(active || status.playing);
  paintSeek(status.position * fps);
}
function preparePlayer(pos) {
  failed = false;
  player = new TwinPlayer(videos[0], videos[1], showStatus);
  player.load(...pair.map(name => footage(name, view.id)), pos);
}
function toggle() {
  if (blind || !hasMotion) return;
  const start = +seek.value >= view.count - 1 ? 0 : +seek.value / fps;
  // A newly requested camera starts at frame zero. Scrubbing after the
  // initial frame leaves the pair on the requested part of the shot.
  if (!player) preparePlayer(start === view.count / (2 * fps) ? 0 : start);
  if (failed || !player) return;
  active = !active;
  player.toggle();
  playState(active);
}
function pause() {
  active = false;
  player?.pause();
  playState(false);
}
play.addEventListener('click', toggle);
seek.addEventListener('input', () => {
  const f = +seek.value;
  paintSeek(f);
  if (!player) preparePlayer(f/fps);
  else player.seek(f/fps);
});

function displayPair() {
  const current = ++generation;
  move(fraction);
  const pending = pair.map((engine, index) => {
    const select = selectors[index], data = engines[engine];
    select.value = engine;
    select.parentElement.querySelector('strong').textContent = engine === 'unreal' ? 'UE5' : data.title;
    select.parentElement.style.setProperty('--tint', data.color);
    const img = new Image();
    img.src = poster(engine, view.id);
    return img.decode().then(() => img);
  });
  // Keep the last valid split intact until both replacements have decoded.
  screen.setAttribute('aria-busy', 'true');
  Promise.all(pending).then(loaded => {
    if (generation !== current) return;
    loaded.forEach((img, i) => {
      images[i].src = img.src;
      images[i].alt = engines[pair[i]].title + ' · ' + view.name;
    });
    screen.removeAttribute('aria-busy');
  }).catch(() => {
    if (generation !== current) return;
    screen.removeAttribute('aria-busy');
    showNote('静帧加载失败，请检查网络后重试');
  });
}

function changePair(i, next) {
  if (blind || pair[i] === next) return;
  const n = +seek.value;
  const resume = active;
  const movie = !!player;
  if (pair[1-i] === next) pair[1-i] = pair[i];
  pair[i] = next;
  unload();
  displayPair();
  if (movie) {
    preparePlayer(n/fps);
    if (resume) toggle();
  }
}
selectors.forEach((select,i) => {
  names.forEach(key => select.add(new Option(engines[key].title, key)));
  select.addEventListener('change', () => changePair(i,select.value));
});
$('#swap').addEventListener('click', () => changePair(0,pair[1]));

function question() {
  revealed = false;
  const shuffled = [...names];
  for (let i=shuffled.length-1; i>0; i--) {
    const j = Math.floor(Math.random()*(i+1));
    [shuffled[i],shuffled[j]] = [shuffled[j],shuffled[i]];
  }
  // Ask about UE on the first round, then vary the target.
  const target = previousQuestion < 0 ? 3 : (previousQuestion + 1 + Math.floor(Math.random()*3)) % 4;
  previousQuestion = target;
  answer = names[target];
  $('#verdict').textContent = '哪一格是 ' + engines[answer].title + ' 渲染的？';
  $('#again').textContent = '换一题';
  const letters = ['A','B','C','D'];
  quiz.replaceChildren();
  shuffled.forEach((name,index) => {
    const cell = document.createElement('button');
    cell.type = 'button';
    const img = new Image();
    img.alt = view.name + '对照图';
    img.draggable = false;
    img.src = poster(name, view.id);
    img.addEventListener('error', () => {
      if (cell.isConnected) showNote('盲猜图没有载入，请重选镜头');
    });
    const label = document.createElement('b');
    label.textContent = letters[index];
    cell.append(img,label);
    cell.addEventListener('click', () => {
      if (revealed) {
        pair[0] = name;
        pair[1] = name === answer ? shuffled[(index+1)%4] : answer;
        setMode(false);
        return;
      }
      revealed = true;
      const winner = shuffled.indexOf(answer);
      [...quiz.children].forEach((child,i) => {
        child.querySelector('b').textContent = letters[i] + '  ' + engines[shuffled[i]].title;
        child.classList.toggle('correct', i===winner);
        child.title = '切回左右对照';
      });
      if (index !== winner) cell.classList.add('no');
      $('#verdict').textContent = (index===winner ? '猜对了！' : '答案是 ' + letters[winner] + '，') + engines[answer].title + '。点图可并排对照。';
      $('#again').textContent = '下一题';
    });
    quiz.append(cell);
  });
}

function reset() {
  unload();
  generation++;
  const i = shots.indexOf(view);
  $('#current').textContent = two(i+1);
  [...rail.children].forEach((item,index) => item.setAttribute('aria-pressed', i===index));
  $('#outline').textContent = two(i+1) + '  /  ' + view.name;
  $('#observation').textContent = view.hint;
  $('#tech').textContent = blind ? '点击画面揭晓答案' : '拖动分界线 · 点击引擎名切换';
  $('#motion').hidden = !hasMotion || blind;
  $('#hint').hidden = hasMotion || blind;
  $('#answer').hidden = !blind;
  seek.max = view.count - 1;
  paintSeek(view.count / 2);
  if (blind) question();
  else displayPair();
}

function setMode(guess) {
  if (guess === blind) return;
  blind = guess;
  $('#compare').hidden = blind;
  quiz.hidden = !blind;
  splitTab.setAttribute('aria-pressed', !blind);
  blindTab.setAttribute('aria-pressed', blind);
  reset();
}
splitTab.addEventListener('click', () => setMode(false));
blindTab.addEventListener('click', () => setMode(true));
$('#again').addEventListener('click', () => {
  if (revealed) chooseShot(shots[(shots.indexOf(view)+1)%shots.length]);
  else question();
});

function focusMode() {
  const on = document.body.classList.toggle('theatre');
  const title = on ? '退出放大' : '放大对照';
  theatre.title = title + '（F）';
  theatre.setAttribute('aria-label', title);
  icon(theatre, on ? 'mini' : 'size');
  document.querySelectorAll('header,footer,.intro,.rail,main>section:not(#lab)').forEach(el => el.inert = on);
  theatre.focus({preventScroll:true});
}
theatre.addEventListener('click', focusMode);
document.addEventListener('keydown', event => {
  if (event.metaKey || event.ctrlKey || event.altKey || cinema.open) return;
  const k = event.key.toLowerCase();
  if (k === 'escape' && document.body.classList.contains('theatre')) return focusMode();
  if (event.target.closest('input,select,textarea,[contenteditable]')) return;
  if (k === 'f' && !event.repeat) focusMode();
  if (k === 'x' && !event.repeat) changePair(0,pair[1]);
  if (/^[1-9]$/.test(k)) chooseShot(shots[Number(k)-1]);
  if (k === ' ' && !event.target.closest('button,a,summary') && hasMotion && !blind) {
    event.preventDefault();
    toggle();
  }
});
setupStrip();
reset();
prepareEdition(pause).then(edition => {
  hasMotion = Boolean(edition.motion);
  $('#motion').hidden = !hasMotion || blind;
  $('#hint').hidden = hasMotion || blind;
}).catch(() => tell('已打开静帧对照版'));
