// The parts every poster is made of: the giant name, the character's color, expression tiles and the small player.
export function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== 'list' && typeof v !== 'string') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat().filter(k => k != null && k !== false && k !== ''));
  return e;
}

// ---- color ----
const root = document.documentElement;
let hue = 270;
export function paint(tint, el = root) {        // on the page the hue turns the short way round
  const [L, C, H] = tint ?? [.34, 0, 270], bright = L > .7;
  if (el === root) hue += ((H - hue) % 360 + 540) % 360 - 180;
  for (const [k, v] of Object.entries({ '--L': L, '--C': C, '--H': el === root ? hue : H, '--B': bright ? L : Math.min(L, .57), '--on': bright ? '#1d2028' : '#fff' })) el.style.setProperty(k, v);
  return el;
}

// ---- giant names ----
const FONT = { serif: ['700', 'Kaisei Decol'], block: ['400', 'Dela Gothic One'], pop: ['400', 'Cherry Bomb One'] }, pen = document.createElement('canvas').getContext('2d');
const japanese = s => /[\u3040-\u30ff\u3400-\u9fff]/.test(s);
let sheet;                                      // the Japanese fonts come in 120 slices each; only their list is large
export const nippon = () => sheet ??= new Promise(done => document.head.append(h('link', { rel: 'stylesheet', href: root.dataset.ja, onload: done, onerror: done })));

// The name as a picture at least `ratio` times as wide as high. Long names shrink to fit, short ones spread out, so that
// they show on both sides of whoever stands in front.
export function giant(name, letters = 'serif', ratio = 4.6, rest = 'xMidYMin') {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); svg.setAttribute('aria-hidden', 'true'); svg.setAttribute('preserveAspectRatio', rest + ' meet');
  let word = [...name].length > 10 ? name.split(/[\s·・]+/)[0] : name; if (letters !== 'pop') word = word.toUpperCase();
  const [weight, latin] = FONT[letters] ?? FONT.serif, font = `${weight} 100px "${letters === 'pop' && japanese(word) ? 'Mochiy Pop One' : latin}", "Hiragino Mincho ProN", sans-serif`;
  (async () => {
    if (japanese(word)) await nippon();
    await document.fonts.load(font, word).catch(() => {});
    pen.font = font; const all = [...word], box = pen.measureText(word), up = box.actualBoundingBoxAscent, high = up + box.actualBoundingBoxDescent;
    const need = high * ratio, gap = all.length > 1 ? Math.min(high * 2.1, Math.max(0, (need - box.width) / (all.length - 1))) : 0, wide = Math.max(need, box.width + gap * (all.length - 1));
    const from = all.length > 1 ? (wide - box.width - gap * (all.length - 1)) / 2 : wide * .2;
    svg.setAttribute('viewBox', `0 ${-up} ${wide} ${high}`);
    svg.append(...all.map((letter, i) => { const e = document.createElementNS(svg.namespaceURI, 'text'); e.textContent = letter; e.setAttribute('style', `font: ${font}; --i: ${i}`); e.setAttribute('x', from + pen.measureText(all.slice(0, i + 1).join('')).width - pen.measureText(letter).width + gap * i); return e; }));
  })();
  return svg;
}

// ---- faces ----
export const MOODS = ['happy', 'surprised', 'shy', 'sad'];
export function face(c, mood) {                 // the character's face, with one of the drawn expressions on top
  if (!c.crop || !c.base) return h('span', { class: 'face' });
  const [x, y, r] = c.crop, cell = c.cells?.[mood];
  return h('span', { class: 'face', style: `background-image:url(/media/${c.id}/${c.base}?small=1);background-size:${c.w / r * 50}% ${c.h / r * 50}%;background-position:${(x - r) / Math.max(1, c.w - 2 * r) * 100}% ${(y - r) / Math.max(1, c.h - 2 * r) * 100}%` }, cell && h('img', { src: `/media/${c.id}/${cell}`, alt: '' }));
}

// ---- icons and the player ----
const ICON = { play: 'M7 4.5v15l13-7.5z', pause: 'M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z' };
export const icon = name => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'icon'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', ICON[name]); s.append(p); return s; };
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

// Plays the greeting; during a call it shows how much of the call is used and how loud the character speaks.
export function player(onplay, words) {
  const pic = h('span'), title = h('b'), now = h('span'), all = h('span'), track = h('div', { class: 'track' }, now, all), button = h('button', { onclick: onplay }), waves = h('div', { class: 'waves', 'aria-hidden': 'true' }, [1, 2, 3, 4, 5].map(() => h('i')));
  const el = h('div', { class: 'player' }, pic, title, button, track); let was;
  return {
    el, face(c) { el.replaceChild(face(c), el.firstChild); },
    set({ label, at = 0, of = 0, playing = false, live = false }) {
      const is = `${label} ${playing} ${live}`;
      if (is !== was) { was = is; title.textContent = label; button.replaceChildren(icon(playing ? 'pause' : 'play')); button.setAttribute('aria-label', words[playing ? 1 : 0]); const third = el.children[2]; if (live !== (third === waves)) third.replaceWith(live ? waves : button); }
      now.textContent = clock(at); all.textContent = of ? clock(of) : ''; track.style.setProperty('--k', of ? Math.min(1, at / of).toFixed(3) : 0);
    },
    loud(v) { waves.style.setProperty('--loud', v.toFixed(2)); },
  };
}
