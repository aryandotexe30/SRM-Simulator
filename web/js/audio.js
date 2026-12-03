// Game audio: everything synthesised with Web Audio (engine, tyres, crashes, footsteps, horn, city ambience)
// plus recorded TTS voice lines for angry drivers.  Positional sounds use HRTF panners.
const SHOUTS = ['shout_rishi_1', 'shout_rishi_2', 'shout_rishi_3', 'shout_aman_1', 'shout_aman_2', 'shout_aman_3',
  'shout_lekha_1', 'shout_lekha_2', 'shout_lekha_3'];

export class GameAudio {
  constructor() { this.ctx = null; this.buffers = {}; this.lastShout = 0; this.enabled = true; }

  async init() {
    if (this.ctx) { if (this.ctx.state !== 'running') this.ctx.resume(); return; }
    const ctx = this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -14; comp.ratio.value = 4;
    this.master = ctx.createGain(); this.master.gain.value = 0.9;
    this.master.connect(comp); comp.connect(ctx.destination);
    // shared noise buffers
    const mk = (secs, brown) => {
      const b = ctx.createBuffer(1, ctx.sampleRate * secs, ctx.sampleRate), d = b.getChannelData(0);
      let last = 0;
      for (let i = 0; i < d.length; i++) { const w = Math.random() * 2 - 1; if (brown) { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else d[i] = w; }
      return b;
    };
    this.white = mk(2, false); this.brown = mk(4, true);
    this._engine(); this._screech(); this._ambience(); this._traffic();
    await Promise.all(SHOUTS.map(async (n) => {
      for (let attempt = 0; attempt < 4 && !this.buffers[n]; attempt++) {
        try { const r = await fetch(`assets/audio/${n}.wav`); this.buffers[n] = await ctx.decodeAudioData(await r.arrayBuffer()); }
        catch (e) { await new Promise((res) => setTimeout(res, 300 * (attempt + 1))); if (attempt === 3) console.warn('audio load failed', n, e); }
      }
    }));
  }

  // ---------------------------------------------------------------- helpers
  _noise(buf = this.white, loop = true) { const s = this.ctx.createBufferSource(); s.buffer = buf; s.loop = loop; return s; }
  _panner(pos, ref = 4) {
    const p = this.ctx.createPanner();
    p.panningModel = 'HRTF'; p.distanceModel = 'inverse'; p.refDistance = ref; p.rolloffFactor = 1.2; p.maxDistance = 400;
    if (pos) { p.positionX.value = pos.x; p.positionY.value = pos.y ?? 1; p.positionZ.value = pos.z; }
    p.connect(this.master); return p;
  }
  listener(cam) {
    if (!this.ctx) return;
    const l = this.ctx.listener, t = this.ctx.currentTime, p = cam.position;
    const f = cam.getWorldDirection(this._v || (this._v = cam.position.clone()));
    if (l.positionX) {
      l.positionX.setTargetAtTime(p.x, t, 0.02); l.positionY.setTargetAtTime(p.y, t, 0.02); l.positionZ.setTargetAtTime(p.z, t, 0.02);
      l.forwardX.setTargetAtTime(f.x, t, 0.02); l.forwardY.setTargetAtTime(f.y, t, 0.02); l.forwardZ.setTargetAtTime(f.z, t, 0.02);
      l.upX.value = 0; l.upY.value = 1; l.upZ.value = 0;
    } else { l.setPosition(p.x, p.y, p.z); l.setOrientation(f.x, f.y, f.z, 0, 1, 0); }
  }

  // ---------------------------------------------------------------- engine (player car)
  _engine() {
    const c = this.ctx;
    const g = this.engGain = c.createGain(); g.gain.value = 0;
    const lp = this.engLP = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 600; lp.Q.value = 2.5;
    const shaper = c.createWaveShaper();
    const curve = new Float32Array(1024); for (let i = 0; i < 1024; i++) { const x = i / 512 - 1; curve[i] = Math.tanh(x * 2.5); }
    shaper.curve = curve;
    this.engOsc = [];
    for (const [type, mul, vol] of [['sawtooth', 1, 0.5], ['square', 0.5, 0.35], ['sawtooth', 2.01, 0.18], ['sine', 0.25, 0.6]]) {
      const o = c.createOscillator(); o.type = type; o.frequency.value = 40 * mul;
      const og = c.createGain(); og.gain.value = vol; o.connect(og); og.connect(shaper); o.start(); this.engOsc.push([o, mul]);
    }
    const n = this._noise(); const bp = c.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 900; bp.Q.value = 0.8;
    const ng = this.engNoise = c.createGain(); ng.gain.value = 0.05; n.connect(bp); bp.connect(ng); ng.connect(lp); n.start();
    shaper.connect(lp); lp.connect(g); g.connect(this.master);
  }
  setEngine(on, rpm, throttle) {
    if (!this.ctx) return;
    const t = this.ctx.currentTime, f = rpm / 60 * 1.5; // 3-4 cylinder firing frequency
    for (const [o, mul] of this.engOsc) o.frequency.setTargetAtTime(f * mul, t, 0.05);
    this.engLP.frequency.setTargetAtTime(350 + throttle * 1600 + rpm * 0.15, t, 0.08);
    this.engNoise.gain.setTargetAtTime(0.03 + throttle * 0.12, t, 0.08);
    this.engGain.gain.setTargetAtTime(on ? 0.16 + throttle * 0.14 : 0, t, on ? 0.15 : 0.3);
  }

  // ---------------------------------------------------------------- tyre screech
  _screech() {
    const c = this.ctx;
    const n = this._noise();
    const b1 = c.createBiquadFilter(); b1.type = 'bandpass'; b1.frequency.value = 2100; b1.Q.value = 14;
    const b2 = c.createBiquadFilter(); b2.type = 'bandpass'; b2.frequency.value = 3200; b2.Q.value = 18;
    const lfo = c.createOscillator(); lfo.frequency.value = 7; const lg = c.createGain(); lg.gain.value = 180; lfo.connect(lg); lg.connect(b1.frequency); lfo.start();
    const g = this.scrGain = c.createGain(); g.gain.value = 0;
    const boost = c.createGain(); boost.gain.value = 9;
    n.connect(b1); n.connect(b2); b1.connect(boost); b2.connect(boost); boost.connect(g); g.connect(this.master); n.start();
  }
  setScreech(level) {
    if (!this.ctx) return;
    this.scrGain.gain.setTargetAtTime(Math.min(1, level) * 0.32, this.ctx.currentTime, level > 0.05 ? 0.04 : 0.12);
  }

  // ---------------------------------------------------------------- ambience & nearest traffic engine
  _ambience() {
    const c = this.ctx, n = this._noise(this.brown);
    const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 500;
    const g = this.ambGain = c.createGain(); g.gain.value = 0.05;
    n.connect(lp); lp.connect(g); g.connect(this.master); n.start();
  }
  _traffic() {
    const c = this.ctx;
    this.trPan = this._panner({ x: 0, y: 0.5, z: 0 }, 6);
    const g = this.trGain = c.createGain(); g.gain.value = 0;
    const o = this.trOsc = c.createOscillator(); o.type = 'sawtooth'; o.frequency.value = 55;
    const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 380;
    const n = this._noise(this.brown); const ng = c.createGain(); ng.gain.value = 0.6;
    o.connect(lp); n.connect(ng); ng.connect(lp); lp.connect(g); g.connect(this.trPan); o.start(); n.start();
  }
  setTraffic(pos, speed) {
    if (!this.ctx) return;
    const t = this.ctx.currentTime;
    if (!pos) { this.trGain.gain.setTargetAtTime(0, t, 0.3); return; }
    this.trPan.positionX.setTargetAtTime(pos.x, t, 0.05); this.trPan.positionZ.setTargetAtTime(pos.z, t, 0.05);
    this.trOsc.frequency.setTargetAtTime(38 + speed * 4.5, t, 0.2);
    this.trGain.gain.setTargetAtTime(0.25 + speed * 0.02, t, 0.2);
  }
  setNight(k) { if (this.ctx) this.ambGain.gain.setTargetAtTime(0.05 * (1 - 0.6 * k), this.ctx.currentTime, 1); }

  // ---------------------------------------------------------------- one-shots
  crash(intensity, pos) {
    if (!this.ctx) return;
    const c = this.ctx, t = c.currentTime, k = Math.min(1, Math.max(0.15, intensity));
    const out = pos ? this._panner(pos, 6) : this.master;
    // body thump
    const o = c.createOscillator(); o.type = 'sine'; o.frequency.setValueAtTime(95, t); o.frequency.exponentialRampToValueAtTime(38, t + 0.35);
    const og = c.createGain(); og.gain.setValueAtTime(1.2 * k, t); og.gain.exponentialRampToValueAtTime(0.001, t + 0.45);
    o.connect(og); og.connect(out); o.start(t); o.stop(t + 0.5);
    // crunch
    const n = this._noise(this.white, false); const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 1400 + 2200 * k;
    const ng = c.createGain(); ng.gain.setValueAtTime(1.1 * k, t); ng.gain.exponentialRampToValueAtTime(0.001, t + 0.35 + 0.3 * k);
    n.connect(lp); lp.connect(ng); ng.connect(out); n.start(t); n.stop(t + 0.8);
    // metal ring + glass tinkles
    const m = this._noise(this.white, false); const bp = c.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 2600 + Math.random() * 1500; bp.Q.value = 25;
    const mg = c.createGain(); mg.gain.setValueAtTime(2.5 * k, t); mg.gain.exponentialRampToValueAtTime(0.001, t + 0.6);
    m.connect(bp); bp.connect(mg); mg.connect(out); m.start(t); m.stop(t + 0.7);
    if (k > 0.45) for (let i = 0; i < 7; i++) {
      const d = t + 0.05 + Math.random() * 0.4, s = this._noise(this.white, false), hp = c.createBiquadFilter();
      hp.type = 'bandpass'; hp.frequency.value = 5000 + Math.random() * 4000; hp.Q.value = 30;
      const sg = c.createGain(); sg.gain.setValueAtTime(0.9 * k, d); sg.gain.exponentialRampToValueAtTime(0.001, d + 0.08);
      s.connect(hp); hp.connect(sg); sg.connect(out); s.start(d); s.stop(d + 0.1);
    }
  }
  footstep(surface, loud = 1) {
    if (!this.ctx) return;
    const c = this.ctx, t = c.currentTime;
    const n = this._noise(this.white, false); const f = c.createBiquadFilter();
    const grass = surface === 'grass';
    f.type = grass ? 'highpass' : 'bandpass'; f.frequency.value = grass ? 1800 + Math.random() * 800 : 420 + Math.random() * 260; f.Q.value = grass ? 0.5 : 1.4;
    const g = c.createGain(); const v = (grass ? 0.16 : 0.32) * loud * (0.8 + Math.random() * 0.4);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(v, t + 0.006); g.gain.exponentialRampToValueAtTime(0.0001, t + (grass ? 0.12 : 0.07));
    n.connect(f); f.connect(g); g.connect(this.master); n.start(t, Math.random() * 1.5); n.stop(t + 0.15);
    if (!grass) { // heel click
      const o = c.createOscillator(); o.frequency.value = 140 + Math.random() * 40; const og = c.createGain();
      og.gain.setValueAtTime(0.12 * loud, t); og.gain.exponentialRampToValueAtTime(0.0001, t + 0.05); o.connect(og); og.connect(this.master); o.start(t); o.stop(t + 0.06);
    }
  }
  horn(pos, dur = 0.8) {
    if (!this.ctx) return;
    const c = this.ctx, t = c.currentTime, out = this._panner(pos, 8);
    const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 2400;
    const g = c.createGain(); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.35, t + 0.02);
    g.gain.setValueAtTime(0.35, t + dur); g.gain.linearRampToValueAtTime(0, t + dur + 0.05);
    for (const f of [392, 494]) { const o = c.createOscillator(); o.type = 'square'; o.frequency.value = f; o.connect(lp); o.start(t); o.stop(t + dur + 0.1); }
    lp.connect(g); g.connect(out);
  }
  shout(pos) {
    if (!this.ctx) return false;
    const now = performance.now(); if (now - this.lastShout < 3200) return false; this.lastShout = now;
    const names = SHOUTS.filter((n) => this.buffers[n]); if (!names.length) return false;
    const c = this.ctx, t = c.currentTime + 0.25;
    const pick = () => this.buffers[names[Math.floor(Math.random() * names.length)]];
    // angry delivery: faster, higher, overdriven; often two insults back to back
    const shaper = c.createWaveShaper(); const curve = new Float32Array(1024);
    for (let i = 0; i < 1024; i++) { const x = i / 512 - 1; curve[i] = Math.tanh(x * 3.2); } shaper.curve = curve;
    const pre = c.createGain(); pre.gain.value = 1.8; const post = c.createGain(); post.gain.value = 1.6;
    const out = this._panner(pos, 5);
    pre.connect(shaper); shaper.connect(post); post.connect(out);
    let at = t;
    for (let k = 0; k < (Math.random() < 0.55 ? 2 : 1); k++) {
      const s = c.createBufferSource(); s.buffer = pick(); s.playbackRate.value = 0.97 + Math.random() * 0.05; s.detune.value = 60 + Math.random() * 80;   // natural pace, slightly raised (angry) pitch
      s.connect(pre); s.start(at); at += s.buffer.duration / s.playbackRate.value + 0.35;   // breath between insults
    }
    return true;
  }
}
