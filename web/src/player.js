// One picture + face cells -> a character that blinks, changes expression and moves its mouth to audio.
// Stage is one shared WebGL canvas; every visible character is drawn there and copied to its own 2D canvas.
// Cells may arrive one by one: a character is alive (breathing, swaying) with none, and gains each state as it loads.
// With a cut-out, the character stands on a poster: the canvas is larger than its window (see ROOM), the head rises over
// the window's edge, the background takes the page's color and a dotted shadow falls behind them.

const VERT = `#version 300 es
in vec2 p;                       // picture position, 0..1
uniform vec4 view;               // visible part of the picture: x, y, w, h
uniform vec4 head;               // face centre x, y and half size x, y, in picture units
uniform vec4 pose;               // yaw, pitch, roll, breath
uniform float aspect;            // picture height / width
uniform int pass;                // 0 window with background, 1 dots, 2 character
out vec2 uv, at;                 // place in the picture, place on the canvas
void main() {
  if (pass == 1) { at = p; uv = view.xy + p * view.zw; gl_Position = vec4(p.x * 2. - 1., 1. - p.y * 2., 0., 1.); return; }
  vec2 d = (p - head.xy) / head.zw;
  float r = length(d * vec2(.8, .72));
  float near = 1. - smoothstep(.55, 2.3, r);                  // whole head moves, then fades out
  float dome = sqrt(max(0., 1. - min(r * r, 1.)));            // the middle of the face is closer to the viewer
  vec2 q = p;
  vec2 neck = head.xy + vec2(0., head.w * 1.5);
  vec2 v = (p - neck) * vec2(1., aspect);
  float a = pose.z * near;
  q += (mat2(cos(a), sin(a), -sin(a), cos(a)) * v - v) / vec2(1., aspect);
  q += vec2(pose.x, pose.y) * head.zw * (near * .55 + dome * .45);
  q.y -= pose.w * smoothstep(1., .25, p.y) * .5 * (1. - .4 * near);
  vec2 e = smoothstep(vec2(0.), vec2(.07), p) * smoothstep(vec2(0.), vec2(.07), 1. - p);
  q = mix(p, q, e.x * e.y);                                   // picture borders stay put
  uv = p;
  at = (q - view.xy) / view.zw;
  gl_Position = vec4(at.x * 2. - 1., 1. - at.y * 2., 0., 1.);
}`;

const FRAG = `#version 300 es
precision highp float; precision highp int;
in vec2 uv, at; out vec4 o;
uniform sampler2D base, atlas, mask;
uniform vec4 crop;               // face crop in picture units: x, y, w, h
uniform vec2 layer[5];           // cell index, weight
uniform int pass;
uniform vec2 size;               // canvas in pixels
uniform vec4 win;                // window in pixels: left, top, right, corner radius; it ends at the bottom
uniform vec3 pale, full;         // the page's color, light and strong
uniform float risen, dot_;       // how far the character has come out of the window, 0..1; dot distance in pixels
uniform vec2 shade;              // where the dotted shadow falls, in picture units
float inside(vec2 px) {          // rounded window
  vec2 half_ = vec2(win.z - win.x, size.y - win.y) * .5, q = abs(px - vec2(win.x + half_.x, win.y + half_.y)) - half_ + win.w;
  return clamp(.5 - (length(max(q, 0.)) + min(max(q.x, q.y), 0.) - win.w), 0., 1.);
}
float body(vec2 u) { return any(lessThan(u, vec2(0.))) || any(greaterThan(u, vec2(1.))) ? 0. : texture(mask, u).r; }
void main() {
  vec2 px = at * size;
  if (pass == 1) {
    vec2 cell = mod(px, dot_) - dot_ * .5;
    float m = smoothstep(.35, .65, body(uv + shade)) * risen * smoothstep(0., .03, uv.y + shade.y), r = dot_ * .29;
    o = vec4(full, 1.) * (m * clamp(r + .5 - length(cell), 0., 1.) * .92);
    return;
  }
  vec3 c = texture(base, uv).rgb;
  vec2 f = (uv - crop.xy) / crop.zw;
  if (all(greaterThan(f, vec2(.002))) && all(lessThan(f, vec2(.998)))) {
    for (int i = 0; i < 5; i++) {
      if (layer[i].y <= 0.) continue;
      vec2 cell = vec2(mod(layer[i].x, 4.), floor(layer[i].x / 4.));
      vec4 t = texture(atlas, (cell + f) / vec2(4., 2.));
      c = mix(c, t.rgb, t.a * layer[i].y);
    }
  }
  if (pass == 0) {
    float g = min(.46 + dot(c, vec3(.3, .59, .11)) * .72, 1.02);
    o = vec4(mix(c, pale * mix(1., g, .8), min(risen, 1.)), 1.) * inside(px);
  } else {
    // At the edge of the cut-out the picture still holds its old background; take the color from a little further inside.
    vec2 px1 = 1. / vec2(textureSize(mask, 0)), slope = vec2(body(uv + vec2(3., 0.) * px1) - body(uv - vec2(3., 0.) * px1), body(uv + vec2(0., 3.) * px1) - body(uv - vec2(0., 3.) * px1));
    float edge = 1. - smoothstep(.75, 1., body(uv)), steep = length(slope);
    if (edge > 0. && steep > .05) c = mix(c, texture(base, uv + slope / steep * 3.5 * px1).rgb, edge);
    float line = win.y * (1. - risen), a = smoothstep(.12, .96, texture(mask, uv).r) * smoothstep(0., .035, uv.y);
    a *= px.y < win.y + win.w ? smoothstep(line - 1., line + 1., px.y) : 1.;
    a *= smoothstep(win.x - .5, win.x + .5, px.x) * (1. - smoothstep(win.z - .5, win.z + .5, px.x));
    o = vec4(c, 1.) * a;
  }
}`;

// Room around the window for the head and the dots, as shares of the window's width. style.css places the canvas to match.
export const ROOM = { top: .36, side: .08 };

const CELL = 512, SMALL = 128, ORDER = ['blink', 'mouth-half', 'mouth-wide', 'mouth-rest', 'happy', 'shy', 'surprised', 'sad'];

const key = c => c.small ? c.id + '~' : c.id;     // the same character can hang on the wall and stand on the poster

export class Stage {
  constructor() {
    this.canvas = document.createElement('canvas');
    const gl = this.gl = this.canvas.getContext('webgl2', { antialias: true, preserveDrawingBuffer: true, alpha: true, premultipliedAlpha: true });
    if (!gl) throw new Error('WebGL2 is not available');
    this.sets = new Map();
    const prog = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(prog, s);
    }
    gl.linkProgram(prog); if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    gl.useProgram(prog);
    this.u = Object.fromEntries(['view', 'head', 'pose', 'aspect', 'base', 'atlas', 'mask', 'crop', 'layer', 'pass', 'size', 'win', 'pale', 'full', 'risen', 'dot_', 'shade'].map(n => [n, gl.getUniformLocation(prog, n)]));
    const N = 56, v = [], ix = [];
    for (let y = 0; y <= N; y++) for (let x = 0; x <= N; x++) v.push(x / N, y / N);
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const a = y * (N + 1) + x; ix.push(a, a + 1, a + N + 1, a + 1, a + N + 2, a + N + 1); }
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(ix), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.count = ix.length;
    gl.uniform1i(this.u.base, 0); gl.uniform1i(this.u.atlas, 1); gl.uniform1i(this.u.mask, 2);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.enable(gl.SCISSOR_TEST); gl.clearColor(0, 0, 0, 0);
  }

  texture() {
    const gl = this.gl, t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    return t;
  }

  async picture(url, width) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    return createImageBitmap(await r.blob(), { premultiplyAlpha: 'none', colorSpaceConversion: 'none', ...(width && { resizeWidth: width, resizeQuality: 'high' }) });
  }

  // Fetch whatever this character has that is not on the graphics card yet. Safe to call as often as you like.
  // A `small` character is one of many on a page: it gets a tenth of the graphics memory. drop() it before showing it large.
  sync(char) {
    let s = this.sets.get(key(char));
    if (!s) this.sets.set(key(char), s = { have: {}, cells: new Set(), busy: new Set() });
    const gl = this.gl, cell = char.small ? SMALL : CELL;
    const get = async (what, file, put) => {
      if (!file || s.have[what] === file || s.busy.has(file)) return;
      s.busy.add(file);
      try { const whole = what === 'base' || what === 'cut', img = await this.picture(`/media/${char.id}/${file}${char.small && whole ? '?small=1' : ''}`, char.small && !whole && cell); if (this.sets.get(key(char)) === s) { put(img); s.have[what] = file; } img.close(); }
      catch (e) { console.warn(e.message); await new Promise(r => setTimeout(r, 1500)); }   // the next sync tries again
      finally { s.busy.delete(file); }
    };
    const whole = (what, format) => img => {
      const t = this.texture(); gl.texImage2D(gl.TEXTURE_2D, 0, ...format, gl.UNSIGNED_BYTE, img);
      gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      if (s[what]) gl.deleteTexture(s[what]); s[what] = t;
    };
    get('base', char.base, whole('base', [gl.RGBA, gl.RGBA])); get('cut', char.cut, whole('cut', [gl.R8, gl.RED]));
    for (const [name, file] of Object.entries(char.cells ?? {})) get(name, file, img => {
      const i = ORDER.indexOf(name); if (i < 0) return;
      if (!s.atlas) { s.atlas = this.texture(); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, cell * 4, cell * 2, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); }
      gl.bindTexture(gl.TEXTURE_2D, s.atlas); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, (i % 4) * cell, (i >> 2) * cell, gl.RGBA, gl.UNSIGNED_BYTE, img); s.cells.add(name);
    });
    return s;
  }

  ready(char) { const s = this.sync(char); return !!s.base && (!char.cut || !!s.cut); }

  drop(char) { const s = this.sets.get(key(char)); if (!s) return; this.sets.delete(key(char)); for (const k of ['base', 'cut', 'atlas']) if (s[k]) this.gl.deleteTexture(s[k]); }

  // Draw one frame of an actor into a 2D canvas. Returns false while the picture is still loading.
  draw(actor, out) {
    const c = actor.char, s = this.sets.get(key(c)) ?? this.sync(c);
    if (!s.base || !c.crop) return false;
    const gl = this.gl, w = out.width, h = out.height, u = this.u;
    if (this.canvas.width < w || this.canvas.height < h) { this.canvas.width = Math.max(w, this.canvas.width); this.canvas.height = Math.max(h, this.canvas.height); }
    gl.viewport(0, this.canvas.height - h, w, h); gl.scissor(0, this.canvas.height - h, w, h); gl.clear(gl.COLOR_BUFFER_BIT);
    [s.base, s.atlas ?? s.base, s.cut ?? s.base].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); }); gl.activeTexture(gl.TEXTURE0);
    const W = w / (1 + 2 * ROOM.side), top = W * ROOM.top, side = W * ROOM.side, r = actor.risen, blend = (a, b, k) => a.map((n, i) => n + (b[i] - n) * k);
    const from = blend(place(c, W, h - top, 'whole'), place(c, W, h - top, 'framed'), actor.zoom), view = r ? blend(from, place(c, W, h - top, 'risen'), r) : from;
    gl.uniform4f(u.view, view[0] - side / W * view[2], view[1] - top / (h - top) * view[3], view[2] * w / W, view[3] * h / (h - top));
    const [x0, y0, x1, y1] = c.face, [cx, cy, cr] = c.crop, [L, C, H] = c.tint ?? [.4, 0, 0];
    gl.uniform4f(u.head, (x0 + x1) / 2 / c.w, (y0 + y1) / 2 / c.h, (x1 - x0) / 2 / c.w, (y1 - y0) / 2 / c.h);
    gl.uniform4fv(u.pose, actor.pose); gl.uniform1f(u.aspect, c.h / c.w);
    gl.uniform4f(u.crop, (cx - cr) / c.w, (cy - cr) / c.h, 2 * cr / c.w, 2 * cr / c.h);
    gl.uniform2fv(u.layer, actor.layers); gl.uniform2f(u.size, w, h); gl.uniform4f(u.win, side, top, w - side, W * .035);
    gl.uniform3fv(u.pale, rgb(.8 + L * .155, C * (.05 + L * .62), H)); gl.uniform3fv(u.full, rgb(L, C, H)); gl.uniform1f(u.risen, r);
    gl.uniform1f(u.dot_, Math.max(4, W / 78)); gl.uniform2f(u.shade, .062 * view[2], .03 * view[2] * c.w / c.h);
    for (const pass of s.cut && r ? [0, 1, 2] : [0]) { gl.uniform1i(u.pass, pass); gl.drawElements(gl.TRIANGLES, this.count, gl.UNSIGNED_SHORT, 0); }
    const to = out.getContext('2d'); to.clearRect(0, 0, w, h); to.drawImage(this.canvas, 0, 0, w, h, 0, 0, w, h);
    return true;
  }
}

// Which part of the picture the window (W x H pixels) shows, in picture units: the `whole` picture as far as it fits, the
// character `framed` with all of the head, or `risen`: the window's edge crosses the forehead and the rest stands above it.
export function place(c, W, H, how) {
  const [x0, y0, x1, y1] = c.face, fh = y1 - y0, top = c.rim?.top ?? Math.max(0, y0 - fh * .55), free = how === 'risen' && !c.rim?.cut;
  let k = Math.max(W / c.w, H / c.h, how === 'whole' ? 0 : .3 * H / fh), y = 0;
  for (let i = 0; i < 3; i++) {
    y = free ? Math.min(y0 + fh * .08, top + ROOM.top * .93 * W / k) : how === 'whole' ? (y0 + y1) / 2 - H / k * .4 : top - fh * .12;
    y = Math.max(0, y);
    if (free) k = Math.max(k, H / (c.h - y));
  }
  const w = W / k, h = H / k;
  return [Math.min(Math.max((x0 + x1 - w) / 2, 0), c.w - w) / c.w, Math.min(y, c.h - h) / c.h, w / c.w, h / c.h];
}

// OKLCH -> sRGB, 0..1, the same colors the style sheet uses.
export function rgb(L, C, H) {
  const a = C * Math.cos(H * Math.PI / 180), b = C * Math.sin(H * Math.PI / 180);
  const l = (L + .3963377774 * a + .2158037573 * b) ** 3, m = (L - .1055613458 * a - .0638541728 * b) ** 3, s = (L - .0894841775 * a - 1.291485548 * b) ** 3;
  return [4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s]
    .map(x => { x = Math.min(1, Math.max(0, x)); return x <= .0031308 ? x * 12.92 : 1.055 * x ** (1 / 2.4) - .055; });
}

const ease = (now, goal, dt, ms) => goal + (now - goal) * Math.exp(-dt / ms);

export class Actor {
  constructor(char, stage, { zoom = 1, risen = 0 } = {}) {
    const seed = this.seed = Math.random() * 1e3; this.char = char; this.stage = stage; this.zoom = zoom; this.risen = risen; this.out = risen === 1;
    this.mood = this.from = 'neutral'; this.moodAt = -1e9;
    this.mouth = this.mouthFrom = 'rest'; this.mouthAt = -1e9;
    this.nextBlink = 900 + (seed % 1) * 1800; this.blinkAt = -1e9; this.peak = 60;
    this.look = [0, 0]; this.pose = [0, 0, 0, 0]; this.layers = new Float32Array(10); this.t = 0; this.loud = 0;
  }
  setMood(m) { if (m !== this.mood) { this.from = this.mood; this.mood = m; this.moodAt = this.t; } }

  // `level` is loudness (RMS x 1000) of the voice right now, or null when nobody is speaking.
  update(t, level, still = false) {
    const dt = Math.min(100, Math.max(0, t - this.t)), have = this.stage.sets.get(key(this.char))?.cells; this.t = t;
    this.zoom = ease(this.zoom, 1, dt, 900);
    // Once the cut-out is there the character steps out of the frame: quick at first, slightly too far, then settles.
    if (this.stage.sets.get(key(this.char))?.cut && !this.out) { this.risenAt ??= t; const k = Math.min(1, (t - this.risenAt) / 750) - 1; this.out = still || k >= 0; this.risen = this.out ? 1 : 1 + 2.1 * k ** 3 + 1.1 * k * k; }
    // Mouth: loudness against the recent peak, so quiet and loud voices open the mouth alike.
    let want = 'rest';
    if (level != null) {
      this.peak = Math.max(level, this.peak * Math.exp(-dt / 4000), 60);
      const k = level / this.peak, open = this.mouth !== 'rest';
      want = k > (this.mouth === 'wide' ? .52 : .62) ? 'wide' : k > (open ? .13 : .2) ? 'half' : 'rest';
    }
    this.loud = ease(this.loud, level == null ? 0 : level / this.peak, dt, 90);
    if (want !== this.mouth && t - this.mouthAt >= 70) { this.mouthFrom = this.mouth; this.mouth = want; this.mouthAt = t; }
    // Blink every 2.5-6 s, sometimes twice.
    if (t > this.nextBlink) { this.blinkAt = t; const n = Math.abs(Math.sin(this.seed + t) * 1e4) % 1; this.nextBlink = t + (n < .2 ? 280 : 2500 + n * 3500); }
    const b = t - this.blinkAt, shut = b < 40 ? b / 40 : b < 130 ? 1 : b < 200 ? 1 - (b - 130) / 70 : 0;
    // Layers, bottom to top: old mood, new mood, old mouth, new mouth, eyelids.
    const L = this.layers.fill(0), put = (i, name, w) => { if (have?.has(name)) { L[i * 2] = ORDER.indexOf(name); L[i * 2 + 1] = w; } };
    const m = Math.min(1, (t - this.moodAt) / 160);
    if (m < 1) put(0, this.from, this.mood === 'neutral' ? 1 - m : 1);
    put(1, this.mood, m);
    const shape = s => {
      if (s === 'half') return have?.has('mouth-half') ? 'mouth-half' : 'mouth-wide';
      if (s === 'wide') return have?.has('mouth-wide') ? 'mouth-wide' : 'mouth-half';
      return level != null && (this.mood === 'surprised' || this.mood === 'neutral' && this.char.openMouth) ? 'mouth-rest' : null;
    };
    const a = shape(this.mouthFrom), z = shape(this.mouth), k = Math.min(1, (t - this.mouthAt) / 55);
    if (k < 1 && a) put(2, a, z ? 1 : 1 - k);
    if (z) put(3, z, k);
    put(4, 'blink', shut);
    if (still) { this.zoom = 1; this.pose = [0, 0, 0, 0]; return; }
    // Slow sway, breathing, a nod with the voice, and a slight turn toward the pointer.
    const s = t / 1000, o = this.seed;
    const yaw = Math.sin(s * .61 + o) * .035 + Math.sin(s * .23 + o * 2) * .03 + this.look[0] * .09;
    const pitch = Math.sin(s * .47 + o * 3) * .018 + this.look[1] * .06 - this.loud * .028;
    const roll = Math.sin(s * .37 + o * 1.7) * .016 + Math.sin(s * .9 + o) * .004 + this.look[0] * .012;
    this.pose = [ease(this.pose[0], yaw, dt, 140), ease(this.pose[1], pitch, dt, 90), ease(this.pose[2], roll, dt, 160), (Math.sin(s * 1.55 + o) + 1) * .0035];
  }
}
