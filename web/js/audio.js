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
    this._engine(); this._ambience(); this._traffic();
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
  // Modelled like a real 4-cylinder: a harmonic-rich firing waveform at rpm/30 Hz, combustion noise that pulses
  // with every firing, an uneven half-order rumble, an exhaust-pipe resonance (short feedback comb) and a
  // throttle-dependent tone (open throttle = brighter & louder, lift-off = muffled). Plus tyre roar & wind.
  _engine() {
    const c = this.ctx;
    this.engOut = c.createGain(); this.engOut.gain.value = 0;
    // tone shaping: low-pass that opens with rpm/throttle, a little low-end body, pipe resonance
    this.engLP = c.createBiquadFilter(); this.engLP.type = 'lowpass'; this.engLP.frequency.value = 500; this.engLP.Q.value = 0.9;
    const body = c.createBiquadFilter(); body.type = 'peaking'; body.frequency.value = 110; body.gain.value = 5; body.Q.value = 0.8;
    const pipeIn = c.createGain(), pipeDelay = c.createDelay(0.05), pipeFb = c.createGain(), pipeMix = c.createGain();
    pipeDelay.delayTime.value = 0.0042; pipeFb.gain.value = 0.42; pipeMix.gain.value = 0.55;
    pipeIn.connect(pipeDelay); pipeDelay.connect(pipeFb); pipeFb.connect(pipeDelay); pipeDelay.connect(pipeMix);
    const sum = c.createGain();
    sum.connect(this.engLP); this.engLP.connect(body); body.connect(pipeIn); body.connect(this.engOut); pipeMix.connect(this.engOut);
    this.engOut.connect(this.master);

    // 1) firing waveform: decaying harmonic series with uneven phases (real engines are not pure tones)
    const N = 40, re = new Float32Array(N + 1), im = new Float32Array(N + 1);
    for (let k = 1; k <= N; k++) {
      const amp = (k === 1 ? 1 : k === 2 ? 0.75 : 0.9 / Math.pow(k, 0.85)) * (k % 2 ? 1 : 0.8);
      const ph = Math.sin(k * 12.9898) * Math.PI;
      re[k] = amp * Math.cos(ph); im[k] = amp * Math.sin(ph);
    }
    this.fireOsc = c.createOscillator(); this.fireOsc.setPeriodicWave(c.createPeriodicWave(re, im));
    const fireG = c.createGain(); fireG.gain.value = 0.32;
    const shaper = c.createWaveShaper(); const curve = new Float32Array(2048);
    for (let i = 0; i < 2048; i++) { const x = i / 1024 - 1; curve[i] = Math.tanh(x * 1.8) / Math.tanh(1.8); }
    shaper.curve = curve;
    this.fireOsc.connect(fireG); fireG.connect(shaper); shaper.connect(sum);
    // 2) half-order rumble (cylinder-to-cylinder variation)
    this.subOsc = c.createOscillator(); this.subOsc.type = 'sine';
    const subG = c.createGain(); subG.gain.value = 0.22; this.subOsc.connect(subG); subG.connect(sum);
    // 3) combustion noise amplitude-modulated at the firing frequency
    const noise = this._noise(); const nbp = c.createBiquadFilter(); nbp.type = 'bandpass'; nbp.frequency.value = 900; nbp.Q.value = 0.7;
    this.combG = c.createGain(); this.combG.gain.value = 0;
    this.pulseOsc = c.createOscillator(); this.pulseOsc.type = 'sawtooth';
    const pulseDepth = c.createGain(); pulseDepth.gain.value = 0.5;
    this.pulseOsc.connect(pulseDepth); pulseDepth.connect(this.combG.gain);
    this.combLevel = c.createConstantSource(); this.combLevel.offset.value = 0.08; this.combLevel.connect(this.combG.gain);
    noise.connect(nbp); nbp.connect(this.combG); this.combG.connect(sum);
    // 4) slow random wobble on the revs (idle hunting / load variation)
    this.wob = c.createOscillator(); this.wob.frequency.value = 3.1; const wobG = c.createGain(); wobG.gain.value = 9;
    this.wob.connect(wobG); wobG.connect(this.fireOsc.detune); wobG.connect(this.subOsc.detune);
    for (const o of [this.fireOsc, this.subOsc, this.pulseOsc, this.wob]) o.start();
    this.combLevel.start(); noise.start();

    // tyre roar + wind (speed dependent, never skids)
    const road = this._noise(this.brown); const rlp = c.createBiquadFilter(); rlp.type = 'lowpass'; rlp.frequency.value = 420;
    this.roadG = c.createGain(); this.roadG.gain.value = 0; road.connect(rlp); rlp.connect(this.roadG); this.roadG.connect(this.master); road.start();
    const wind = this._noise(); const whp = c.createBiquadFilter(); whp.type = 'bandpass'; whp.frequency.value = 1400; whp.Q.value = 0.4;
    this.windG = c.createGain(); this.windG.gain.value = 0; wind.connect(whp); whp.connect(this.windG); this.windG.connect(this.master); wind.start();
    this.engOn = false;
  }
  setEngine(on, rpm, throttle, speed = 0) {
    if (!this.ctx) return;
    const t = this.ctx.currentTime;
    if (on && !this.engOn) this._starter();
    this.engOn = on;
    const f = rpm / 30;                       // 4-cylinder four-stroke: 2 firings per revolution
    this.fireOsc.frequency.setTargetAtTime(f, t, 0.06);
    this.subOsc.frequency.setTargetAtTime(f / 2, t, 0.06);
    this.pulseOsc.frequency.setTargetAtTime(f, t, 0.06);
    const load = Math.max(0, Math.min(1, throttle));
    this.engLP.frequency.setTargetAtTime(260 + rpm * 0.22 + load * 1400, t, 0.12);
    this.combLevel.offset.setTargetAtTime(0.05 + load * 0.25, t, 0.1);
    this.wob.frequency.setTargetAtTime(rpm < 1100 ? 3.1 : 0.7, t, 0.5);
    const cranking = t < (this.starterUntil || 0);
    const vol = on && !cranking ? 0.12 + load * 0.16 + Math.min(1, rpm / 6000) * 0.06 : 0;
    this.engOut.gain.setTargetAtTime(vol, t, on ? 0.12 : 0.35);
    const v = on ? Math.min(1, speed / 30) : 0;
    this.roadG.gain.setTargetAtTime(v * 0.5, t, 0.3);
    this.windG.gain.setTargetAtTime(v * v * 0.18, t, 0.4);
  }
  _starter() {   // key turn: starter motor whirr, then the engine catches
    const c = this.ctx, t = c.currentTime;
    const o = c.createOscillator(); o.type = 'sawtooth'; o.frequency.setValueAtTime(55, t); o.frequency.linearRampToValueAtTime(80, t + 0.55);
    const am = c.createOscillator(); am.frequency.value = 11; const amG = c.createGain(); amG.gain.value = 0.5; am.connect(amG);
    const g = c.createGain(); g.gain.setValueAtTime(0.0, t); g.gain.linearRampToValueAtTime(0.18, t + 0.05); g.gain.setValueAtTime(0.18, t + 0.5); g.gain.linearRampToValueAtTime(0, t + 0.62);
    amG.connect(g.gain);
    const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 900;
    o.connect(lp); lp.connect(g); g.connect(this.master); o.start(t); am.start(t); o.stop(t + 0.7); am.stop(t + 0.7);
    this.starterUntil = t + 0.5;
  }

  // tyre screech intentionally removed (kept as a no-op so older callers stay harmless)
  _screech() {}
  setScreech() {}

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
