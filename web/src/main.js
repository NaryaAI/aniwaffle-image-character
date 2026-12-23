import { Actor, Stage } from './player.js';
import { Clip, unlock, unlocked } from './sound.js';
import { Call } from './call.js';
import { SERVICE, SITE, lang, problem, speak, t } from './i18n.js';
import { MOODS, face, giant, h, icon, nippon, paint, player } from './poster.js';

const $app = document.getElementById('app');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let stage; try { stage = new Stage(); } catch (e) { console.warn(e.message); stage = null; }
let me, leave = () => {}, spot = 0, everyone = false, star = 0;  // what the server says about keys and characters; undo of the current screen; where on the front page the visitor was, whether they unfolded the wall, who was on the poster

// ---- small helpers ----
async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  let r;
  try { r = await fetch('/api' + path, { method, ...(body instanceof FormData ? { body } : body !== undefined && body !== null ? { body: JSON.stringify(body), headers: { 'content-type': 'application/json' } } : {}) }); }
  catch { throw Object.assign(new Error(path), { code: 'network' }); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(path), { code: d.code ?? 'failed', status: r.status });
  return d;
}
const go = (path, state) => { history.pushState(state ?? null, '', path + (new URLSearchParams(location.search).has('lang') ? '?lang=' + lang : '')); route(); };
if (lang === 'ja') nippon();
const toast = msg => { document.querySelector('.toast')?.remove(); const e = h('p', { class: 'toast', role: 'status' }, msg); document.body.append(e); setTimeout(() => e.remove(), 5000); };
const btn = (cls, label, onclick, extra) => h('button', { class: cls, onclick, ...extra }, label);

// ---- animated pictures: every canvas registered here is drawn on each frame ----
const live = new Map();             // canvas -> { actor, level(t) }
function show(canvas, char, { level = () => null, ...from } = {}) { const actor = new Actor(char, stage, from); live.set(canvas, { actor, level }); stage.sync(char); return actor; }
function frame(now) {
  requestAnimationFrame(frame);
  for (const [c, { actor, level }] of live) {
    if (!c.isConnected) { live.delete(c); continue; }
    const r = c.getBoundingClientRect(); if (!r.width || r.bottom < 0 || r.top > innerHeight) continue;
    const k = Math.min(devicePixelRatio, 2), w = Math.round(r.width * k), hh = Math.round(r.height * k);
    if (c.width !== w || c.height !== hh) { c.width = w; c.height = hh; }
    actor.update(now, level(now), calm.matches);
    if (stage.draw(actor, c) && !c.parentNode.classList.contains('on')) c.parentNode.classList.add('on');
  }
}
if (stage) requestAnimationFrame(frame);
addEventListener('pointermove', e => { for (const [c, { actor }] of live) { const r = c.getBoundingClientRect(); actor.look = [Math.max(-1, Math.min(1, (e.clientX - r.x - r.width / 2) / innerWidth * 2)), Math.max(-1, Math.min(1, (e.clientY - r.y - r.height * .4) / innerHeight * 2))]; } }, { passive: true });

const tap = f => e => { e.preventDefault(); f(e); };
const top = (...kids) => h('header', { class: 'top' }, h('a', { class: 'logo', href: '/', 'aria-label': t('name'), onclick: tap(() => { spot = 0; go('/'); }) }, h('img', { src: '/static/icon.svg', alt: '' }), h('b', {}, 'Aniwaffle'), h('span', {}, t('short'))), ...kids);
const slab = () => h('i', { class: 'slab', 'aria-hidden': 'true' });
const can = (...services) => services.every(s => me?.keys[s]);
const gear = () => h('button', { class: 'plain gear' + (can('aniwaffle', 'openai', 'deepgram') ? '' : ' todo'), onclick: () => go('/settings') }, t('settings'));
const media = (c, small) => `/media/${c.id}/${c.base}${small ? '?small=1' : ''}`;

// The poster of the front page and of a call: giant name, card with the character, expression tiles, player, words.
function board(level, onplay) {
  const name = h('div', { class: 'giant' }), copy = h('section', { class: 'copy' }), side = h('p', { class: 'aside' }), ava = h('span', { class: 'ava' }), img = h('img', { alt: '' }), fig = h('canvas', { class: 'fig', 'aria-hidden': 'true' });
  const win = h('div', { class: 'win' }), faces = h('ul', { class: 'faces', 'aria-label': t('faces') }), cap = h('div', { class: 'cap' }), play = player(onplay, [t('hear'), t('stop')]);
  const post = h('article', { class: 'post' }, h('header', {}, ava), win, play.el, cap), el = h('section', { class: 'poster' }, slab(), slab(), slab(), name, copy, post, side);
  win.append(img, fig, faces); let actor, called, tiles, back;
  const b = {
    el, copy, post, win, cap, play, get actor() { return actor; },
    call(text, letters) { if (called !== text + letters) { called = text + letters; name.replaceChildren(giant(text, letters)); } },
    picture(src, alt = '') { if (img.getAttribute('src') !== src) img.src = src; img.alt = alt; },
    clear() { live.delete(fig); actor = null; win.classList.remove('on'); b.moods(null); play.el.hidden = true; ava.replaceChildren(); delete ava.dataset.of; side.textContent = ''; },
    enter(c, from) { win.classList.remove('on'); if (stage && c.crop) actor = show(fig, c, { level, ...from }); },
    know(c) { b.picture(media(c), c.name); side.textContent = c.tagline ?? ''; if (c.crop && ava.dataset.of !== c.base) { ava.dataset.of = c.base; ava.replaceChildren(face(c)); play.face(c); } if (actor) { actor.char = c; stage.sync(c); } },
    moods(c, waiting = false) {     // one tile per drawn expression; empty tiles for the ones being drawn
      const list = c ? MOODS.filter(m => c.cells?.[m] || waiting) : [], is = list.map(m => m + (c.cells?.[m] ?? '')).join() + (c?.id ?? '');
      if (is === tiles) return; tiles = is; const was = faces.children.length;
      faces.replaceChildren(...list.map((m, i) => h('li', {}, c.cells?.[m] ? h('button', { 'aria-label': t('mood_' + m), title: t('mood_' + m), 'aria-pressed': 'false', style: `animation-delay:${was ? 0 : 250 + i * 70}ms`, onclick: e => b.pull(m, e.currentTarget) }, face(c, m)) : h('span', { class: 'soon' }))));
    },
    pull(m, tile) {                 // make that face for a moment
      b.onpull?.(); clearTimeout(back); const on = tile.getAttribute('aria-pressed') === 'true'; for (const x of faces.querySelectorAll('button')) x.setAttribute('aria-pressed', String(x === tile && !on));
      actor?.setMood(on ? 'neutral' : m); if (!on) back = setTimeout(() => { tile.setAttribute('aria-pressed', 'false'); if (actor?.mood === m) actor.setMood('neutral'); }, 3200);
    },
    stop() { clearTimeout(back); live.delete(fig); },
  };
  return b;
}

// ---- the front page ----
async function home() {
  document.title = t('name'); document.body.className = '';
  me = await api('/me?lang=' + lang);
  const ready = can('aniwaffle', 'openai'), open = can('gemini', 'aniwaffle'), clip = new Clip(), jump = id => tap(() => document.getElementById(id)?.scrollIntoView());
  const file = h('input', { type: 'file', accept: 'image/png,image/jpeg,image/webp,image/avif,image/gif', hidden: true, onchange: () => chosen(file.files[0]) }), msg = h('p', { class: 'error', role: 'alert' });
  let url, picked, touched = calm.matches, since = 0;

  // The first few examples take turns on the poster until the visitor touches something.
  const stars = me.examples.slice(0, 5), b = board(() => clip.level(), greet), words = h('p', { class: 'quote' });
  b.onpull = () => { touched = true; };
  const dots = h('ul', { class: 'palette', 'aria-label': t('nav_people') }, stars.map((c, i) => h('li', {}, paint(c.tint, h('button', { class: 'tint', 'aria-label': c.name, onclick: () => { touched = true; feature(i); } })))));
  function feature(i, from) {
    star = i; since = performance.now(); clip.stop(); const c = stars[i]; paint(c.tint); b.clear(); b.call(c.name, c.letters); b.enter(c, from); b.know(c); b.moods(c); b.play.el.hidden = false;
    words.replaceChildren(h('b', {}, c.name), c.greeting);
    b.cap.replaceChildren(words, btn('main', t('talk', { n: c.name }), () => { unlock(); spot = scrollY; go('/c/' + c.id, { dial: true }); }));
    b.win.append(b.say ??= btn('script', 'say hi', () => b.cap.querySelector('.main').click(), { 'aria-hidden': 'true', tabindex: '-1' }));
    [...dots.children].forEach((d, n) => d.firstChild.setAttribute('aria-pressed', String(n === i)));
    if (stage) stars.forEach((c, n) => n === i || n === (i + 1) % stars.length ? stage.sync(c) : stage.drop(c));
    beat();
  }
  async function greet() {
    touched = true; const c = stars[star]; if (clip.playing) return clip.stop();
    unlock(); b.actor?.setMood(c.mood); try { await clip.play(`/media/${c.id}/${c.hello}`); } catch (e) { toast(problem(e.code ?? 'network')); } if (stars[star] === c) b.actor?.setMood('neutral'); beat();
  }
  function beat() {
    if (picked || !stars.length) return;
    const c = stars[star]; b.play.set({ label: t('greeting'), at: clip.at, of: c.secs, playing: clip.playing }); if (clip.playing) touched = true;
    const next = (star + 1) % stars.length;
    if (!touched && !document.hidden && scrollY < innerHeight / 2 && performance.now() - since > 7000 && (!stage || stage.ready(stars[next]))) feature(next);
  }
  const pulse = setInterval(beat, 150);

  function pitch() {
    if (picked && stars.length) { picked = null; feature(star); } picked = null; url && URL.revokeObjectURL(url); url = null;
    const [label, act, note] = !ready ? [t('set_keys'), () => go('/settings'), t('need_keys')] : !open ? [t('pick'), () => go('/settings'), t('need_gemini')] : [t('pick'), () => file.click(), t('formats')];
    b.copy.replaceChildren(h('h1', {}, t('title')), h('p', { class: 'lead' }, t('lead')), btn('main pick', label, act), msg, h('p', { class: 'small' }, note), dots);
  }
  function chosen(f) {
    msg.textContent = ''; file.value = '';
    if (!f) return;
    if (!open) return void (msg.textContent = t('need_gemini'));
    if (f.size > me.max_mb * 1048576) return void (msg.textContent = problem('too_big', { m: me.max_mb }));
    url && URL.revokeObjectURL(url); url = URL.createObjectURL(f); picked = f; touched = true; clip.stop();
    paint(); b.clear(); b.say?.remove(); b.call(t('who'), 'block'); b.picture(url); b.cap.replaceChildren(h('h2', {}, t('unknown')), h('p', { class: 'status' }, t('unknown_p')));
    b.win.firstChild.onerror = () => { b.win.firstChild.onerror = null; if (picked) { pitch(); msg.textContent = problem('bad_image'); } };
    const ok = h('input', { type: 'checkbox', id: 'rights' });
    const start = h('button', { class: 'main', onclick: async () => {
      if (!ok.checked) { msg.textContent = problem('rights'); return ok.focus(); }
      unlock(); start.disabled = true; msg.textContent = ''; start.textContent = t('uploading');
      const d = new FormData(); d.append('image', await shrink(picked)); d.append('lang', lang); d.append('rights', 'yes');
      try { const c = await api('/characters', d); go('/c/' + c.id, { fresh: true }); }
      catch (e) { start.disabled = false; start.textContent = t('go'); msg.textContent = problem(e.code, { m: me.max_mb }); }
    } }, t('go'));
    b.copy.replaceChildren(h('h1', {}, t('picked')), h('label', { class: 'check', for: 'rights' }, ok, h('span', {}, t('rights'))), msg, h('div', { class: 'row' }, start, btn('plain', t('again'), () => file.click())), h('p', { class: 'small' }, t('keep')));
    scrollTo(0, 0);
  }
  // A picture held over the page turns the whole page into the place to drop it.
  const target = open ? h('div', { class: 'drop', 'aria-hidden': 'true' }, giant(t('drop'), 'block'), h('p', { class: 'lead' }, t('formats'))) : null;
  const over = e => { e.preventDefault(); if (e.type === 'dragover') target?.classList.add('on'); else if (e.type === 'drop' || !e.relatedTarget) target?.classList.remove('on'); if (e.type === 'drop') chosen(e.dataTransfer.files[0]); };
  const paste = e => { const f = [...e.clipboardData?.files ?? []].find(f => f.type.startsWith('image/')); if (f) chosen(f); };
  for (const n of ['dragover', 'dragleave', 'drop']) addEventListener(n, over);
  addEventListener('paste', paste);

  // Only posters on the screen are alive; the others give their graphics memory back.
  const hung = new Map(), seen = new Set(), rest = p => { const v = p.querySelector('canvas'); live.delete(v); v.parentNode.classList.remove('on'); stage.drop(hung.get(p)); };
  const eye = new IntersectionObserver(list => { for (const { target: p, isIntersecting: on } of list) {
    const c = hung.get(p); if (on && !p.querySelector('svg')) p.prepend(giant(c.name ?? '?', c.letters, 3.3, 'xMidYMax'));
    if (!stage || !c.crop) continue; if (on) { show(p.querySelector('canvas'), c, { risen: seen.has(p) ? 1 : 0 }); seen.add(p); } else if (seen.has(p)) rest(p);
  } }, { rootMargin: '60px' });
  const wall = list => h('ul', { class: 'wall' }, list.map(c => {
    const a = paint(c.tint, h('a', { class: 'mini tint', href: '/c/' + c.id, onclick: tap(() => { unlock(); spot = scrollY; go('/c/' + c.id); }) }, slab(), h('div', { class: 'post' }, h('div', { class: 'win' }, h('img', { loading: 'lazy', src: media(c, true), alt: '' }), h('canvas', { class: 'fig', 'aria-hidden': 'true' })), h('div', { class: 'cap' }, h('strong', {}, c.name ?? '…'), h('span', {}, c.tagline ?? '')))));
    hung.set(a, { ...c, small: true, cells: c.cells?.blink ? { blink: c.cells.blink } : {} }); eye.observe(a); return h('li', {}, a);
  }));
  const [one, two, three] = [1, 0, 2].map(i => me.examples[i]), step = (n, cls, ...art) => paint(me.examples[[1, 0, 2, 3][n - 1]].tint, h('li', { class: 'tint' }, h('div', { class: 'scene ' + cls, 'aria-hidden': 'true' }, art), h('h3', {}, t('s' + n)), h('p', {}, t(`s${n}p`))));
  const steps = () => h('ul', { class: 'steps' }, step(1, '', h('div', { class: 'print' }, h('img', { src: media(one, true), alt: '', loading: 'lazy' }))),
    step(2, 'free', h('div', { class: 'player' }, face(two), h('b', {}, t('greeting')), h('span', { class: 'play' }, icon('play')), h('div', { class: 'track', style: '--k:.4' }, h('span', {}, '0:02'), h('span', {}, '0:05')))),
    step(3, 'free chat', h('p', { class: 'bubble me' }, t('b1')), h('p', { class: 'bubble' }, t('b2'))),
    step(4, 'free', h('div', { class: 'passed' }, [one, two, three].map(c => paint(c.tint, h('span', { class: 'ava tint' }, face(c, 'happy')))))));
  const link = (label, onclick) => h('li', {}, h('button', { class: 'link', onclick }, label)), away = (label, href) => h('li', {}, h('a', { href, target: '_blank', rel: 'noopener' }, label));
  leave = () => { for (const n of ['dragover', 'dragleave', 'drop']) removeEventListener(n, over); removeEventListener('paste', paste); clearInterval(pulse); url && URL.revokeObjectURL(url); clip.stop(); b.stop(); eye.disconnect(); target?.remove(); if (stage) { for (const p of seen) rest(p); for (const c of stars) if (!location.pathname.endsWith('/' + c.id)) stage.drop(c); } };

  const few = matchMedia('(max-width: 760px)').matches ? 8 : 12, shown = everyone ? me.examples : me.examples.slice(0, few);   // the rest unfolds, so the page stays one page
  const fold = me.examples.length > shown.length ? h('div', { class: 'all' }, btn('plain', t('all', { n: me.examples.length }), () => { everyone = true; const list = fold.previousElementSibling; list.append(...wall(me.examples.slice(few)).children); list.children[few].firstChild.focus({ preventScroll: true }); fold.remove(); })) : '';
  if (stars.length) feature(star % stars.length);
  pitch();
  $app.replaceChildren(
    top(h('nav', {}, me.mine.length ? h('button', { onclick: jump('yours') }, t('nav_mine')) : '', h('button', { onclick: jump('people') }, t('nav_people')), h('button', { onclick: jump('how') }, t('nav_how'))),
      h('button', { lang: t('other_lang'), onclick: () => speak(t('other_lang')) }, t('other')), gear()),
    h('main', { class: 'stage' }, b.el, file,
      me.mine.length ? h('section', { class: 'part', id: 'yours' }, h('header', {}, h('h2', {}, t('yours'))), wall(me.mine)) : '',
      h('section', { class: 'part', id: 'people' }, h('header', {}, h('h2', {}, t('people')), h('p', { class: 'lead' }, t('people_p'))), wall(shown), fold),
      h('section', { class: 'part', id: 'how' }, h('header', {}, h('h2', {}, t('how'))), three ? steps() : '')),
    h('footer', { class: 'bottom' }, h('p', { class: 'small' }, t('rules')), h('ul', {}, link(t('nav_people'), jump('people')), link(t('settings'), () => go('/settings')), away(t('voices_by'), 'https://aniwaffle.com/'), away(t(SITE ? 'run_it' : 'source'), 'https://github.com/NaryaAI/aniwaffle-mezame'))));
  if (target) document.body.append(target);
  scrollTo({ top: spot, behavior: 'instant' }); spot = 0;
}

// Phones take 10 MB pictures; send what the server would keep anyway. Falls back to the original file.
async function shrink(f) {
  try {
    const im = await createImageBitmap(f, { imageOrientation: 'from-image' }), k = Math.min(1, 1536 / Math.max(im.width, im.height));
    if (k === 1 && f.size < 2e6) return f;
    const c = h('canvas', { width: Math.round(im.width * k), height: Math.round(im.height * k) }), x = c.getContext('2d');
    x.fillStyle = '#f2eee6'; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, c.width, c.height);
    return await new Promise((ok, no) => c.toBlob(b => b ? ok(new File([b], 'picture.jpg', { type: 'image/jpeg' })) : no(), 'image/jpeg', .94));
  } catch { return f; }
}

// ---- one character ----
async function room(id) {
  let gone = false, c, call = null, state = 'idle', why = '', greeted = 0, saying = null, note = '', typing = false, muted = false, timer;
  const fresh = history.state?.fresh, clip = new Clip();
  let peak = 60;                    // the bars in the player grow with the character's voice
  const b = board(now => { const v = clip.level() ?? call?.level(now) ?? null; peak = Math.max(60, v ?? 0, peak * .995); b.play.loud(v == null ? 0 : v / peak); return v; }, () => { if (clip.playing) return clip.stop(); unlock(); hello(true); });
  const name = h('h1'), status = h('p', { class: 'status', role: 'status' }), line = h('p', { class: 'line', 'aria-live': 'polite' }), act = h('div', { class: 'row' }), more = h('div', { class: 'more' }), foot = h('p', { class: 'small' });
  const pulse = setInterval(beat, 150);
  leave = () => { gone = true; clearTimeout(timer); clearInterval(pulse); clip.stop(); b.stop(); call?.finish('hung_up'); };
  document.body.className = 'in'; b.cap.append(name, status); b.copy.append(line, act, more, foot); b.clear(); b.win.classList.add('wait');
  const table = (...kids) => $app.replaceChildren(top(h('button', { class: 'home', onclick: () => go('/') }, t('home'))), h('main', { class: 'stage room' }, ...kids));
  const alone = (text, label) => { leave(); paint(); document.title = t('name'); table(h('div', { class: 'alone' }, h('p', { class: 'line' }, text), btn('main', label, () => { spot = 0; go('/'); }))); };

  function hang() {                 // everything on the poster that depends on the picture
    if (c.status === 'rejected') return alone(problem(c.reason), t('again'));
    paint(c.tint); b.call(c.name ?? t('who'), c.name ? c.letters : 'block');
    if (c.status === 'choose') {
      if (b.whole) return; b.win.classList.remove('wait');
      b.win.replaceWith(b.whole = h('div', { class: 'whole' }, h('img', { src: media(c), alt: '' }), c.people.map(([x0, y0, x1, y1], i) => h('button', { class: 'who', 'aria-label': `${i + 1}`, style: `left:${x0 / c.w * 100}%;top:${y0 / c.h * 100}%;width:${(x1 - x0) / c.w * 100}%;height:${(y1 - y0) / c.h * 100}%`,
        onclick: async () => { unlock(); try { c = await api(`/characters/${id}/choose`, { index: i }); update(); poll(); } catch (e) { toast(problem(e.code)); } } }))));
      return;
    }
    if (b.whole) { b.whole.replaceWith(b.win); b.whole = null; }
    b.win.classList.toggle('wait', drawing());
    if (!b.actor) b.enter(c, { zoom: fresh ? 0 : 1, risen: stage && c.cut && stage.ready(c) ? 1 : 0 });
    b.know(c); b.moods(c, drawing() && !!c.hello); b.play.el.hidden = !c.hello || drawing();
  }
  function beat() {
    if (!c?.hello || drawing()) return;
    if (call && (state === 'live' || state === 'reconnecting') && !clip.playing) b.play.set({ label: t('talking'), at: call.seconds, live: true });
    else b.play.set({ label: state === 'connecting' ? t('connecting') : t('greeting'), at: clip.at, of: c.secs, playing: clip.playing, live: !!call });
  }
  function hello(force) {
    if (!c.hello || drawing() || !force && (greeted || !unlocked())) return null;
    greeted = performance.now(); why = note = ''; b.actor?.setMood(c.mood); say(c.greeting); render();
    const mine = saying = (async () => {
      try { await clip.play(`/media/${id}/${c.hello}`); } catch { greeted = 0; }
      greeted &&= performance.now(); if (saying === mine) saying = null; if (!gone) { if (!call?.speaking) b.actor?.setMood('neutral'); render(); }
    })();
    return mine;
  }
  function say(text, who = '') { line.className = `line ${who}${[...text].length > (lang === 'ja' ? 70 : 150) ? ' long' : ''}`; line.textContent = text; }

  async function dial(byText = false) {
    me ??= await api('/me?lang=' + lang);
    if (!can('aniwaffle', 'openai')) return go('/settings', { need: true });
    if (!byText && !can('deepgram')) { note = 'nodeepgram'; return render(); }
    unlock(); note = ''; why = ''; typing = byText; muted = false; state = 'connecting'; if (!saying) line.textContent = ''; render();
    if (!byText) {
      try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach(t => t.stop()); }
      catch { state = 'idle'; note = 'nomic'; return render(); }
    }
    if (gone) return;
    const hold = saying ?? (!greeted || performance.now() - greeted > 40_000 ? hello(true) : null);   // they say hello first, then the microphone opens
    const mine = call = new Call(c, (what, v, x) => {
      if (gone || call !== mine) return;
      if (what === 'state') { state = v === 'over' ? 'idle' : v; if (v === 'over') { why = x; call = null; } render(); }
      if (what === 'line' && !clip.playing) say(v.text, v.who);
      if (what === 'mood') b.actor?.setMood(v);
    });
    try { await mine.start({ typing: byText, hold }); poll(); }
    catch (e) { if (call === mine) call = null; clip.stop(); if (!gone) { state = 'idle'; why = e.code; render(); } }
  }

  const over = why => { const [, of] = why.split('service_'); return of ? t('over_service', { s: SERVICE[of] ?? '?' }) : T_OVER.includes(why) ? t('over_' + why) : problem(why); };
  // Nobody wants to talk to a still picture: the hello and the call wait until the whole face is drawn.
  const drawing = () => ['queued', 'looking', 'met', 'drawing'].includes(c.status);
  // Buttons and the text field are replaced only when others are due: this runs every second while pictures arrive, and a new field would lose the cursor.
  const swap = (el, due, make) => { if (el.dataset.of !== due) { el.dataset.of = due; el.replaceChildren(...make().filter(Boolean)); } };
  function render() {
    if (gone) return;
    const busy = drawing(), ok = !!c.hello && !busy && c.status !== 'failed', own = !c.example;
    name.textContent = c.name ?? t('unknown'); document.title = c.name ? `${c.name} · ${t('name')}` : t('name');
    status.textContent = c.name ? c.tagline ?? '' : t('unknown_p'); status.classList.toggle('tag', !!c.name);
    // Until the character can speak, and after a call, the big line belongs to us; otherwise it is theirs.
    let ours = '', now = '';
    if (state === 'connecting') now = t('connecting'); else if (state === 'reconnecting') now = t('reconnecting');
    else if (state === 'live') now = typing ? '' : t(muted ? 'muted' : saying ? 'hello_first' : 'listening');   // the microphone is closed until they have said hello
    else if (note) ours = t(note); else if (why) ours = over(why);
    else if (c.status === 'failed') ours = problem('failed');
    else if (c.status === 'choose') ours = t('choose'); else if (c.status === 'queued' && c.ahead) ours = t('queued');
    else if (busy) ours = c.total ? t('drawing', { a: Object.keys(c.cells ?? {}).length, b: c.total }) : t(c.name ? 'meeting' : 'looking');
    if (ours) say(ours, 'ours'); else if (line.classList.contains('ours')) line.textContent = '';
    const on = state === 'live' || state === 'reconnecting', due = [on || state, typing, muted, ok, busy, c.status === 'failed', note, why, c.name].join('|');
    swap(act, due, () => on ? [
      typing ? null : btn('plain', t(muted ? 'unmute' : 'mute'), () => { muted = !muted; call.mute(muted); render(); }, { 'aria-pressed': String(muted) }),
      btn('stop', t('hang'), () => { clip.stop(); call.finish('hung_up'); }),
    ] : state === 'connecting' ? [btn('stop', t('cancel'), () => { const x = call; clip.stop(); if (x) x.finish('hung_up'); else { state = 'idle'; render(); } })]
      : c.status === 'failed' ? [btn('main', t('retry'), async () => { unlock(); try { c = await api(`/characters/${id}/retry`, null, 'POST'); update(); poll(); } catch (e) { toast(problem(e.code)); } })]
      : ok ? [note === 'nodeepgram' ? btn('main', t('set_keys'), () => go('/settings', { need: true })) : btn('main', t(why ? 'again_call' : 'talk', { n: c.name }), () => dial()), note ? btn('plain', t('type_call'), () => dial(true)) : /^service_|^aniwaffle/.test(why) ? btn('plain', t('settings'), () => go('/settings')) : null]
      : busy && c.name ? [btn('main', t('talk', { n: c.name }), null, { disabled: true })] : []);
    if (!line.textContent && !clip.playing && !call && !why && ok && state === 'idle') say(c.greeting);
    swap(more, on ? 'type' : due, () => on ? [typeBox] : ok && state === 'idle' ? [note ? null : btn('link', t('type_call'), () => dial(true)), btn('link', t('voice'), () => voices()), own ? btn('link', t('del'), () => del()) : btn('link', t('make'), () => { spot = 0; go('/'); })] : (c.status === 'failed' || busy && c.name) && own ? [btn('link', t('del'), () => del())] : []);
    foot.textContent = [now, !stage ? t('nogl') : ''].filter(Boolean).join(' · ');
    foot.classList.toggle('strong', state !== 'idle'); beat();
  }
  const text = h('input', { type: 'text', maxlength: '500', placeholder: t('write'), 'aria-label': t('write'), enterkeyhint: 'send' });
  const typeBox = h('form', { class: 'type', onsubmit: async e => { e.preventDefault(); const v = text.value.trim(); if (!v || !call) return; text.value = ''; say(v, 'user'); try { await call.type(v); } catch { text.value ||= v; toast(problem('network')); } } }, text, h('button', { class: 'plain' }, t('send')));

  function update() { hang(); if (gone) return; render(); hello(false); }
  async function poll() {
    clearTimeout(timer); if (gone) return;
    try { const n = await api('/characters/' + id); if (gone) return; c = n; update(); }
    catch (e) { if (e.status === 404) return alone(problem('not_found'), t('to_people')); }
    if (!gone && drawing()) timer = setTimeout(poll, 1000); else if (!gone && !c.tint && c.hello) timer = setTimeout(poll, 1500);
  }

  // ---- sheets ----
  function sheet(title, ...body) {
    const d = h('dialog', { 'aria-label': title, onclose: () => { clip.stop(); d.remove(); render(); }, onclick: e => { if (e.target === d) d.close(); } }, h('div', { class: 'sheet' }, h('header', {}, h('h2', {}, title), btn('link', t('close'), () => d.close())), ...body));
    document.body.append(d); d.showModal(); return d;
  }
  function del() {
    const d = sheet(t('del_t', { n: c.name ?? '' }), h('p', {}, t('del_p')), h('div', { class: 'row' }, btn('stop', t('del_go'), async () => { try { await api('/characters/' + id, null, 'DELETE'); d.close(); live.clear(); stage?.drop(c); go('/'); } catch (e) { toast(problem(e.code)); } }), btn('plain', t('cancel'), () => d.close())));
  }
  async function voices() {
    me ??= await api('/me?lang=' + lang);
    if (!can('aniwaffle')) return go('/settings', { need: true });
    let all; try { all = await api('/voices'); } catch (e) { return toast(problem(e.code)); }
    const msg = h('p', { class: 'small', role: 'status' }), list = h('ul', { class: 'voices' }), made = h('ul', { class: 'voices' });
    const words = h('textarea', { rows: '3', maxlength: '300', placeholder: t('design_hint'), 'aria-label': t('design') }); words.value = c.voice_hint ?? '';
    const lock = (on, text = '') => { msg.textContent = text; for (const b of d.querySelectorAll('button, textarea')) if (b.closest('header') == null) b.disabled = on; };
    const change = async (path, body, text) => {
      clip.stop(); lock(true, text);
      try { const n = await api(`/characters/${id}${path}`, body, 'POST'); d.close(); if (n.id !== id) return go('/c/' + n.id); c = n; greeted = 0; hello(true); } catch (e) { lock(false, problem(e.code)); fill(); }
    };
    const item = (label, info, url, init, using, use) => {
      const p = btn('plain', t('play'), async () => {
        if (p.dataset.on) return clip.stop();
        unlock(); p.dataset.on = 1; p.textContent = '…'; p.setAttribute('aria-busy', 'true');
        const run = clip.play(url, init); const i = setInterval(() => { if (clip.playing) { p.textContent = t('stop'); clearInterval(i); } }, 60);
        await run.catch(e => msg.textContent = problem(e.code)); clearInterval(i); delete p.dataset.on; p.textContent = t('play'); p.removeAttribute('aria-busy');
      });
      return h('li', { class: using ? 'using' : '' }, h('div', {}, h('strong', {}, label), info ? h('span', {}, info) : null), p, using ? h('em', {}, t('using')) : btn('main', t('use'), use));
    };
    const row = v => item(v.name, v[lang], `/api/voices/${encodeURIComponent(v.id)}/sample?lang=${lang}`, undefined, c.voice.id === v.id, () => change('/voice', { voice: v.id }, t('saving_short')));
    const known = all.picks.some(v => v.id === c.voice.id), more = h('ul', { class: 'voices' }), rest = all.others.length ? h('details', {}, h('summary', {}, t('voices_all', { n: all.others.length })), more) : '';
    const fill = () => { list.replaceChildren(...(known ? [] : [item(c.voice.kind === 'designed' ? t('designed') : c.voice.name, '', `/media/${id}/${c.hello}`, undefined, true)]), ...all.picks.map(row)); more.replaceChildren(...all.others.filter(v => v.id !== c.voice.id).map(row)); };
    const d = sheet(t('voice'), msg, h('h3', {}, t('design')), words, btn('main', t('design_go'), async () => {
      clip.stop(); lock(true, t('designing'));
      try { const { drafts } = await api(`/characters/${id}/designs`, { text: words.value });
        made.replaceChildren(...drafts.map((x, i) => item(t('candidate', { n: i + 1 }), '', `/api/characters/${id}/designs/${x}/preview`, { method: 'POST' }, false, () => change(`/designs/${x}/use`, null, t('saving'))))); lock(false); }
      catch (e) { lock(false, problem(e.code)); }
    }), made, h('h3', {}, t('voices')), list, rest);
    fill();
  }

  try { c = await api('/characters/' + id); } catch (e) { return e.status === 404 ? alone(problem('not_found'), t('to_people')) : (clearInterval(pulse), alone(problem(e.code), t('to_people'))); }
  table(b.el); const ring = history.state?.dial; if (history.state) history.replaceState(null, ''); update(); poll(); if (ring && c.hello && !drawing()) dial();
}

// ---- the keys ----
const T_OVER = ['hung_up', 'idle', 'lost', 'mic', 'time'];
const KEYS = { aniwaffle: 'https://aniwaffle.com/app/keys', openai: 'https://platform.openai.com/api-keys', deepgram: 'https://console.deepgram.com/', gemini: 'https://aistudio.google.com/apikey' };
async function settings() {
  document.title = `${t('settings')} · ${t('name')}`; document.body.className = 'set'; paint([.62, .19, 300]);
  const back = history.state?.need; me = await api('/me?lang=' + lang);
  const field = {}, state = {}, msg = h('p', { class: 'small', role: 'status' });
  const card = s => { const f = field[s] = h('input', { type: 'password', id: 'k-' + s, autocomplete: 'off', spellcheck: false, 'aria-describedby': 's-' + s }), e = state[s] = h('p', { class: 'state', id: 's-' + s, role: 'status' });
    return h('li', {}, h('div', { class: 'who-for' }, h('label', { for: 'k-' + s }, SERVICE[s]), h('span', { class: 'tag' }, t('for_' + s))), h('p', {}, t('why_' + s)), f, h('div', { class: 'row' }, e, h('a', { class: 'link', href: KEYS[s], target: '_blank', rel: 'noopener' }, t('get_key')))); };
  const show = (tried = {}) => { for (const s in SERVICE) { const has = me.keys[s], r = tried[s]; state[s].className = 'state ' + (r && r !== 'ok' ? 'bad' : has ? 'good' : ''); state[s].textContent = r && r !== 'ok' ? t('key_' + r, { s: SERVICE[s] }) : has ? t('key_set', { e: has }) : t(s === 'gemini' ? 'key_later' : 'key_none'); field[s].placeholder = has ? t('key_change') : t('key_paste'); if (r === 'ok') field[s].value = ''; } };
  const save = h('button', { class: 'main' }, t('save'));
  const form = h('form', { class: 'keys', onsubmit: async e => {
    e.preventDefault(); const given = Object.fromEntries(Object.entries(field).map(([s, f]) => [s, f.value.trim()]).filter(([, v]) => v)); if (!Object.keys(given).length) { if (can('aniwaffle', 'openai')) return done(); msg.textContent = t('save_none'); return; }
    save.disabled = true; save.textContent = t('trying'); msg.textContent = '';
    try { const r = await api('/settings', given); me.keys = r.keys; show(r.tried); drop.hidden = !SITE || !Object.values(me.keys).some(Boolean); if (Object.values(r.tried).every(x => x === 'ok')) { msg.textContent = t('saved'); if (can('aniwaffle', 'openai')) next.hidden = false; } }
    catch (e) { msg.textContent = problem(e.code); }
    save.disabled = false; save.textContent = t('save');
  } }, h('ul', {}, Object.keys(SERVICE).map(card)));
  const done = () => back ? history.back() : go('/'), next = btn('plain', t('start_talking'), done, { type: 'button', hidden: !can('aniwaffle', 'openai') });
  // On the website: take the keys back, for example on a shared computer.
  const drop = btn('link', t('forget'), async () => { try { me.keys = (await api('/settings', null, 'DELETE')).keys; show(); drop.hidden = next.hidden = true; msg.textContent = t('forgotten'); } catch (e) { msg.textContent = problem(e.code); } }, { type: 'button', hidden: !SITE || !Object.values(me.keys).some(Boolean) });
  form.append(h('div', { class: 'row' }, save, next, drop), msg, h('p', { class: 'small' }, t('keys_stay')));
  $app.replaceChildren(top(h('button', { class: 'home', onclick: () => go('/') }, t('home')), h('button', { lang: t('other_lang'), onclick: () => speak(t('other_lang')) }, t('other'))),
    h('main', { class: 'stage settings' }, slab(), slab(), h('div', { class: 'giant' }, giant('KEYS', 'block')), h('div', { class: 'intro' }, h('h1', {}, t('keys_title')), h('p', { class: 'lead' }, t('keys_p'))), form));
  show();
}

// ---- routing ----
async function route() {
  leave(); leave = () => {}; document.querySelectorAll('dialog').forEach(d => d.close()); scrollTo({ top: 0, behavior: 'instant' });
  const id = location.pathname.match(/^\/c\/([\w-]+)$/)?.[1];
  try { await (id ? room(id) : location.pathname === '/settings' ? settings() : home()); } catch (e) { console.error(e); $app.replaceChildren(h('p', { class: 'line alone', role: 'alert' }, problem(e.code))); }
}
addEventListener('popstate', route);
route();
