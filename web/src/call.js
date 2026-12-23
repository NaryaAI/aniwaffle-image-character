// One live conversation over LiveKit: brings the visitor and the character into a room and turns what comes back
// into loudness for the mouth, a mood for the face and lines for the captions.
import { Room, RoomEvent } from 'livekit-client';
import { SITE } from './i18n.js';
import { audio, rms } from './sound.js';

// app/agent.py asks the character to mark feelings in the text. The tags arrive together with the voice.
const MOOD = { happy: 'happy', laughing: 'happy', chuckling: 'happy', surprised: 'surprised', embarrassed: 'shy', sad: 'sad', sighing: 'sad' };
const TAG = /[<[](\/?)([^<>[\]]{1,30})[>\]]/g, OPEN = /[<[][^<>[\]]{0,30}$/;       // whole tags, and one that is still arriving
const IDLE = 120_000;
const fault = code => Object.assign(new Error('call'), { code });

export class Call {
  // on(event, value): state 'live' | 'reconnecting' | 'over' (with a reason), line { who, text }, mood
  constructor(char, on) { this.char = char; this.on = on; this.speaking = false; this.heard = performance.now(); }

  async start({ typing = false, hold = null } = {}) {
    // The character is there within a second. If nobody comes, the worker is just starting again: try a new room once.
    try { await this.join(typing, SITE ? 15_000 : 7_000); }
    catch (e) {
      if (e.code === 'alone' && !this.over) e = await this.join(typing, 15_000).then(() => null, e => e);
      if (e) { this.finish('lost', true); throw e.code === 'alone' ? fault('connect') : e; }
    }
    if (this.over) return;
    this.live = true; this.from = this.heard = performance.now(); this.watch = setInterval(() => this.tick(), 500); this.on('state', 'live');
    // The recorded greeting may still be playing; the microphone opens when it is done, so the character does not hear itself.
    if (!typing) { await hold; this.greeted = true; if (!this.over && !this.muted) await this.room.localParticipant.setMicrophoneEnabled(true).catch(() => this.finish('mic')); }
  }

  async join(typing, patience) {
    const r = await fetch(`/api/characters/${this.char.id}/call`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ typing, instead: this.pass ?? '' }) }).catch(() => { throw fault('network'); });
    const s = await r.json().catch(() => ({}));
    if (!r.ok) throw fault(s.code ?? 'network');
    if (this.over) return;
    this.pass = s.pass;
    this.room?.disconnect().catch(() => {});
    const room = this.room = new Room({ audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    const mine = f => (...a) => this.room === room && f(...a), gone = mine(() => this.live && this.finish('lost'));
    const here = new Promise((ok, no) => { this.ok = ok; this.no = no; }); here.catch(() => {});
    room.on(RoomEvent.TrackSubscribed, mine(track => { if (track.kind === 'audio') { track.attach(); this.listen(track.mediaStreamTrack); } }))
      .on(RoomEvent.TrackUnsubscribed, track => track.detach())
      .on(RoomEvent.ParticipantConnected, mine(who => this.news(who.attributes)))
      .on(RoomEvent.ParticipantAttributesChanged, mine((_, who) => who.isLocal || this.news(who.attributes)))
      .on(RoomEvent.ParticipantDisconnected, gone).on(RoomEvent.Disconnected, gone)
      .on(RoomEvent.Reconnecting, mine(() => this.live && this.on('state', 'reconnecting'))).on(RoomEvent.Reconnected, mine(() => this.live && this.on('state', 'live')));
    room.registerTextStreamHandler('lk.transcription', (reader, from) => (from.identity === room.localParticipant.identity ? this.theyHeard(reader) : this.theySay(reader)).catch(() => {}));   // cut off by hanging up
    const late = setTimeout(() => this.no(fault('alone')), patience);
    try { await room.connect(s.url, s.token); room.startAudio().catch(() => {}); for (const p of room.remoteParticipants.values()) this.news(p.attributes); await here; }
    catch (e) { throw typeof e.code === 'string' ? e : fault('connect'); }
    finally { clearTimeout(late); }
  }

  // The worker reports how the character is doing, and which service refused when something is wrong.
  news(a) {
    if (a.problem) { const why = a.problem === 'time' ? 'time' : 'service_' + a.problem; this.no(fault(why)); if (this.live) this.finish(why); return; }
    const state = a['lk.agent.state']; if (!state) return;
    if (state !== 'initializing') this.ok();
    this.setSpeaking(state === 'speaking');
  }

  // The visitor's own words, as understood so far. Every update is a new stream with the whole sentence.
  async theyHeard(reader) {
    const text = (await reader.readAll()).trim(); if (!text || this.over) return;
    this.heard = performance.now(); this.spoke(); if (!this.speaking) this.on('line', { who: 'user', text });
  }

  // The character's words, arriving at the speed of the voice.
  async theySay(reader) {
    let all = '', done = 0;
    for await (const piece of reader) {
      if (this.over) return; all += piece;
      for (const m of all.matchAll(TAG)) { if (m.index < done) continue; done = m.index + 1; const mood = !m[1] && MOOD[m[2]]; if (mood) { this.setSpeaking(true); this.on('mood', mood); } }
      const text = all.replace(TAG, '').replace(OPEN, '').trim(); if (text) this.on('line', { who: 'agent', text });
    }
  }

  // The visitor has said something: from here on the server draws every expression.
  spoke() { if (!this.met) { this.met = true; fetch(`/api/characters/${this.char.id}/spoke`, { method: 'POST' }).catch(() => {}); } }

  get seconds() { return this.from ? (performance.now() - this.from) / 1000 : 0; }
  tick() { const now = performance.now(); if (this.speaking) this.heard = now; else if (now - this.heard > IDLE) this.finish('idle'); }

  listen(track) {
    this.src?.disconnect(); this.src = this.an = null;
    if (!track) return;
    this.an = audio().createAnalyser(); this.an.fftSize = 1024;
    this.src = audio().createMediaStreamSource(new MediaStream([track])); this.src.connect(this.an);
  }

  // Loudness of the character right now. If the browser gives us no samples from the call, a plain talking rhythm stands in.
  level(t) {
    if (!this.an || !this.live) return null;
    const v = rms(this.an);
    if (v > 6) { this.sound = t; return !this.speaking && v < 15 ? null : v; }
    if (!this.speaking) return null;
    return !this.sound && t - this.spokeAt > 1500 ? 60 + 60 * Math.sin(t / 70) * Math.sin(t / 190) : v;
  }

  setSpeaking(on) {
    if (on === this.speaking) return;
    this.speaking = on; clearTimeout(this.rest);
    if (on) this.spokeAt = performance.now(); else this.rest = setTimeout(() => this.on('mood', 'neutral'), 1300);
  }

  mute(on) { this.muted = on; if (this.greeted) return this.room?.localParticipant.setMicrophoneEnabled(!on); }
  type(text) { this.heard = performance.now(); this.spoke(); return this.room.localParticipant.sendText(text, { topic: 'lk.chat' }); }

  finish(why, silent) {
    if (this.over) return;
    this.over = true; this.live = false; clearInterval(this.watch); clearTimeout(this.rest); this.listen(null); this.no?.(fault('connect')); this.room?.disconnect().catch(() => {});
    if (!silent) { this.on('mood', 'neutral'); this.on('state', 'over', why); }
  }
}
