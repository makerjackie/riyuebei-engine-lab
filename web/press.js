import { clock } from './data.js';
const $ = selector => document.querySelector(selector);
const node = (tag, text) => {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  return el;
};
function makeIcon(icon) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('aria-hidden','true');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href','#i-' + icon);
  svg.append(use);
  return svg;
}

let timer;
export function tell(message) {
  clearTimeout(timer);
  $('#notice').textContent = message;
  $('#notice').hidden = false;
  timer = setTimeout(() => { $('#notice').hidden = true; }, 2700);
}
async function copy(element) {
  const text = element.textContent;
  try {
    await navigator.clipboard.writeText(text);
    tell('已复制');
    return;
  } catch {
    // A LAN review may use HTTP. Keep the original text selectable.
    const selection = getSelection(), r = document.createRange();
    r.selectNodeContents(element);
    selection.removeAllRanges();
    selection.addRange(r);
    let done = false;
    try { done = document.execCommand('copy'); } catch {}
    if (done) selection.removeAllRanges();
    tell(done ? '已复制' : '已选中，请手动复制');
  }
}
document.addEventListener('click', event => {
  const id = event.target.closest('[data-copy]')?.dataset.copy;
  if (id) copy(document.getElementById(id));
});

function fileLink(file) {
  const a = node('a');
  a.href = file;
  a.download = file.split('/').pop();
  return a;
}
function renderKit({files = [], covers = [], posts = []}) {
  $('#press').hidden = $('#press-nav').hidden = false;
  for (const [name,path] of files) {
    const a = fileLink(path);
    a.append(makeIcon('download'),name);
    $('#downloads').append(a);
  }
  for (const [name,path] of covers) {
    const a = fileLink(path), img = new Image();
    img.alt = name;
    img.loading = 'lazy';
    img.src = path;
    a.append(img,node('span',name + '  ↓'));
    $('#covers').append(a);
  }
  posts.forEach(({channel, title, body},i) => {
    const panel = node('details');
    const caption = node('p', title + '\n\n' + body);
    caption.id = 'post-' + i;
    const copy = node('button');
    copy.type = 'button';
    copy.className = 'text-btn';
    copy.dataset.copy = caption.id;
    copy.append(makeIcon('copy'), '复制标题与文案');
    panel.append(node('summary',channel), caption, copy);
    panel.open = i === 0;
    $('#copydesk').append(panel);
  });
}

function setupCinema(film, pause) {
  const open = $('#watch'), modal = $('#cinema'), video = $('#feature');
  $('#cut-length').textContent = clock(Math.round(film.duration));
  open.hidden = false;
  video.poster = film.poster;
  // A change of soundtrack keeps the current shot and playback state.
  const variants = [{name: film.name, src: film.src, tracks: film.tracks}, ...(film.alternates || [])];
  const select = $('#cut-variant');
  if (variants.length > 1) {
    select.hidden = false;
    variants.forEach(({name}, i) => select.add(new Option(name, String(i))));
  }

  let pendingMetadata = null;
  function source(index, position) {
    if (pendingMetadata) video.removeEventListener('loadedmetadata', pendingMetadata);
    const {src,tracks=[]} = variants[index];
    $('#film-fallback').hidden = true;
    video.preload = 'auto';
    video.replaceChildren();
    video.src = src;
    for (const {label, code, url} of tracks) {
      const track = node('track');
      track.kind = 'subtitles';
      track.srclang = code;
      track.label = label;
      track.src = url;
      video.append(track);
    }
    if (position > 0) {
      // A paused movie with preload=none need not fetch its replacement source.
      // Set the time after the replacement's metadata, including on Safari.
      pendingMetadata = () => {
        video.currentTime = Math.min(position, video.duration);
        pendingMetadata = null;
      };
      video.addEventListener('loadedmetadata', pendingMetadata, {once: true});
    }
    video.load();
  }

  select.addEventListener('change', () => {
    const resume = !video.paused;
    source(Number(select.value), video.currentTime);
    if (resume) video.play().catch(() => {});
  });
  const chapters = film.chapters.map(([time, name]) => {
    const button = node('button',clock(time) + '  ' + name);
    button.type = 'button';
    button.addEventListener('click', () => {
      video.currentTime = time;
      video.play().catch(() => {});
    });
    $('#chapters').append(button);
    return { time, button };
  });
  video.addEventListener('timeupdate', () => {
    chapters.forEach(({time,button}, i) => {
      const end = chapters[i+1]?.time ?? Infinity;
      button.setAttribute('aria-current', video.currentTime >= time && video.currentTime < end);
    });
  });
  video.addEventListener('error', () => { $('#film-fallback').hidden = false; });
  open.addEventListener('click', () => {
    pause();
    modal.showModal();
    if (!video.getAttribute('src') || video.error) {
      source(Number(select.value), 0);
    }
    if (video.ended) video.currentTime = 0;
    video.play().catch(() => { /* Native controls remain available. */ });
  });
  function close() {
    video.pause();
    modal.close();
  }
  $('#close').addEventListener('click', close);
  modal.addEventListener('cancel', () => video.pause());
  modal.addEventListener('close', () => {
    if (!modal.open) {
      video.pause();
      open.focus({preventScroll:true});
    }
  });
  modal.addEventListener('click', event => { if (event.target === modal) close(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) video.pause(); });
}

export async function prepareEdition(pause) {
  const response = await fetch('edition.json', {cache:'no-cache'});
  if (!response.ok) throw new Error('edition.json missing');
  const edition = await response.json();
  if (edition.press) renderKit(edition.press);
  if (edition.film) setupCinema(edition.film, pause);
  return edition;
}
