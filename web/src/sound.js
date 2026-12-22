// One AudioContext for the page. It can only start inside a tap, so every button that leads to sound calls unlock().
let ctx;
export const audio = () => (ctx ??= new AudioContext());
export const unlock = () => audio().resume().catch(() => {});
export const unlocked = () => ctx?.state === 'running';

const buf = new Float32Array(1024);
export function rms(an) { an.getFloatTimeDomainData(buf); let e = 0; for (const x of buf) e += x * x; return Math.sqrt(e / buf.length) * 1000; }

// Plays one recorded clip at a time and reports how loud it is right now, or null when it is silent.
export class Clip {
  async play(url, init) {
    this.stop(); const mine = this.now = Symbol();
    const r = await fetch(url, init); if (!r.ok) throw Object.assign(new Error('clip'), { code: (await r.json().catch(() => ({}))).code });
    const data = await audio().decodeAudioData(await r.arrayBuffer());
    if (this.now !== mine) return false;
    await audio().resume();
    const src = this.src = audio().createBufferSource(), an = this.an = audio().createAnalyser(); an.fftSize = 1024;
    src.buffer = data; src.connect(an).connect(audio().destination); src.start(); this.from = audio().currentTime;
    await new Promise(done => { this.done = done; src.onended = done; });
    if (this.src === src) this.src = null;
    return this.now === mine;
  }
  stop() { this.now = null; const s = this.src; this.src = null; if (s) { s.onended = null; try { s.stop(); } catch {} this.done?.(); } }
  get playing() { return !!this.src; }
  get at() { return this.src ? Math.min(this.src.buffer.duration, audio().currentTime - this.from) : 0; }
  level() { return this.src ? rms(this.an) : null; }
}
