// Multiplayer client for SRM Simulator.
// Talks to the WebSocket relay at /api/mp (Vercel Function). Everyone in the same room code sees each other.
// Messages are tiny JSON objects: state snapshots (~8/s), horn events and goodbyes.
import * as THREE from 'three';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';

const SEND_HZ = 8;
const INTERP_DELAY = 0.16;     // seconds of buffering for smooth motion
const TIMEOUT = 6;             // seconds without updates -> player removed
export const JACKET_COLORS = [0x3d4a3a, 0x7a1f1f, 0x1f3f7a, 0x6b5a2a, 0x2a2a2e, 0x5a2a6b, 0x1f6b5a, 0x8a5a1f];

export class Multiplayer {
  constructor(ctx) {
    this.ctx = ctx;              // { scene, getLocal(), carModels, makeCarObject(md, color), charScene, clips, sfx, toast, mapId }
    this.id = Math.random().toString(36).slice(2, 10);
    this.name = '';
    this.room = '';
    this.ws = null;
    this.status = 'offline';
    this.remotes = new Map();    // id -> remote
    this.sendT = 0;
    this.retry = 0;
    this.wanted = false;
    this.color = Math.floor(Math.random() * JACKET_COLORS.length);
  }

  // ------------------------------------------------------------------ connection
  serverUrl() {
    const q = new URLSearchParams(location.search).get('mpserver');
    if (q) return q.replace(/\/$/, '');
    return (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host;
  }
  join(room, name) {
    this.room = room.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 12);
    this.name = (name || 'Player').slice(0, 16);
    if (this.room.length < 3) { this.ctx.toast('Room code must be at least 3 letters/numbers'); return; }
    this.wanted = true;
    this.retry = 0;
    try { localStorage.setItem('srm.mp.name', this.name); } catch (e) { /* ignore */ }
    this.open();
  }
  leave() {
    this.wanted = false;
    if (this.ws) { try { this.send({ t: 'bye' }); this.ws.close(); } catch (e) { /* ignore */ } }
    this.ws = null;
    for (const id of [...this.remotes.keys()]) this.removeRemote(id);
    this.setStatus('offline');
  }
  open() {
    if (!this.wanted) return;
    const url = `${this.serverUrl()}/api/mp?room=${encodeURIComponent(this.room)}`;
    this.setStatus('connecting');
    let ws;
    try { ws = new WebSocket(url); } catch (e) { this.setStatus('error'); return; }
    this.ws = ws;
    ws.onopen = () => { this.retry = 0; this.setStatus('online'); this.sendState(true); };
    ws.onmessage = (e) => { try { this.onMessage(JSON.parse(e.data)); } catch (err) { /* ignore bad packets */ } };
    ws.onclose = (e) => {
      if (this.ws !== ws) return;
      this.ws = null;
      if (!this.wanted) return;
      if (e.code === 1013) { this.ctx.toast('That room is full'); this.wanted = false; this.setStatus('offline'); return; }
      // Vercel closes long-lived function connections (max duration) — reconnect quickly, then back off
      this.setStatus(this.retry > 3 ? 'error' : this.retry > 1 ? 'reconnecting' : 'connecting');
      const delay = Math.min(15000, this.retry === 0 ? 250 : 1000 * 2 ** (this.retry - 1));
      this.retry++;
      setTimeout(() => this.open(), delay);
    };
    ws.onerror = () => { /* onclose handles retry */ };
  }
  setStatus(s) { this.status = s; this.ctx.onStatus && this.ctx.onStatus(this); }
  send(obj) {
    if (!this.ws || this.ws.readyState !== 1) return;
    obj.id = this.id;
    this.ws.send(JSON.stringify(obj));
  }

  // ------------------------------------------------------------------ outgoing state
  sendState(force = false) {
    const L = this.ctx.getLocal();
    const r = (v) => Math.round(v * 100) / 100;
    this.send({
      t: 's', n: this.name, c: this.color, m: this.ctx.mapId(), x: r(L.x), y: r(L.y), z: r(L.z), h: r(L.h),
      a: L.anim, ts: r(L.timeScale), d: L.drive ? [L.drive.model, L.drive.color, r(L.drive.roll), L.drive.parked] : 0, f: force ? 1 : 0,
      p: L.ride || 0,
    });
  }
  horn() {
    const L = this.ctx.getLocal();
    this.send({ t: 'horn', x: L.x, z: L.z });
  }

  // ------------------------------------------------------------------ incoming
  onMessage(msg) {
    if (msg.t === 'welcome') { this.ctx.toast(`Joined room ${msg.room} · ${msg.players} player${msg.players === 1 ? '' : 's'} connected here`); return; }
    if (!msg.id || msg.id === this.id) return;
    if (msg.t === 'bye') { this.removeRemote(msg.id); return; }
    if (msg.t === 'horn') { const r = this.remotes.get(msg.id); if (r && r.mapOk) this.ctx.sfx.horn({ x: msg.x, y: 1, z: msg.z }, 0.6); return; }
    if (msg.t !== 's') return;
    let r = this.remotes.get(msg.id);
    if (!r) {
      r = this.addRemote(msg);
      this.ctx.toast(`${msg.n || 'A player'} joined`);
      this.sendState(true);   // let the newcomer see us immediately
    }
    r.name = msg.n || 'Player';
    r.mapOk = msg.m === this.ctx.mapId();
    r.last = performance.now() / 1000;
    if (msg.p === this.id && r.ridingMe !== true) this.ctx.toast(`${r.name} jumped in your car`);
    r.ridingMe = msg.p === this.id;
    r.ride = msg.p || null;
    r.snaps.push({ t: r.last, x: msg.x, y: msg.y, z: msg.z, h: msg.h, a: msg.a, ts: msg.ts, d: msg.d });
    if (r.snaps.length > 12) r.snaps.shift();
    if (r.color !== msg.c) this.paint(r, msg.c);
  }

  // ------------------------------------------------------------------ remote avatars
  addRemote(msg) {
    const root = SkeletonUtils.clone(this.ctx.charScene);
    root.traverse((o) => {
      if (!o.isMesh) return;
      o.frustumCulled = false; o.castShadow = true;
      if (o.material && o.material.name === 'outfit') { o.material = o.material.clone(); o.userData.outfit = true; }
    });
    const group = new THREE.Group();
    group.add(root);
    const mixer = new THREE.AnimationMixer(root);
    const actions = {};
    for (const clip of this.ctx.clips) actions[clip.name] = mixer.clipAction(clip);
    const tag = makeNameTag(msg.n || 'Player');
    tag.position.set(0, 2.15, 0);
    group.add(tag);
    this.ctx.scene.add(group);
    const r = { id: msg.id, group, root, mixer, actions, current: null, tag, tagName: msg.n, snaps: [], car: null, carKey: '', color: -1, name: msg.n, mapOk: true, last: 0, x: msg.x, z: msg.z, h: msg.h };
    this.paint(r, msg.c);
    this.remotes.set(msg.id, r);
    return r;
  }
  paint(r, c) {
    r.color = c;
    const col = new THREE.Color(JACKET_COLORS[((c % JACKET_COLORS.length) + JACKET_COLORS.length) % JACKET_COLORS.length]);
    r.root.traverse((o) => { if (o.isMesh && o.userData.outfit) o.material.color.copy(col).multiplyScalar(2.2); });
  }
  removeRemote(id) {
    const r = this.remotes.get(id);
    if (!r) return;
    this.ctx.scene.remove(r.group);
    if (r.car) this.ctx.scene.remove(r.car);
    r.mixer.stopAllAction();
    this.remotes.delete(id);
    this.ctx.toast(`${r.name || 'A player'} left`);
    this.ctx.onStatus && this.ctx.onStatus(this);
  }
  play(r, name, ts) {
    const a = r.actions[name];
    if (!a) return;
    if (r.current !== a) {
      a.reset().fadeIn(0.25).play();
      if (r.current) r.current.fadeOut(0.25);
      r.current = a;
    }
    a.timeScale = ts || 1;
  }

  // ------------------------------------------------------------------ per-frame
  update(dt) {
    if (this.ws && this.ws.readyState === 1) {
      this.sendT -= dt;
      if (this.sendT <= 0) { this.sendT = 1 / SEND_HZ; this.sendState(); }
    }
    const now = performance.now() / 1000;
    for (const r of [...this.remotes.values()]) {
      if (now - r.last > TIMEOUT) { this.removeRemote(r.id); continue; }
      const visible = r.mapOk;
      const s = sample(r.snaps, now - INTERP_DELAY);
      if (!s) continue;
      r.x = s.x; r.z = s.z; r.h = s.h;
      const driving = Array.isArray(s.d);
      r.group.visible = visible && !driving;
      if (driving) {
        const key = `${s.d[0]}|${s.d[1]}`;
        if (r.carKey !== key) {
          if (r.car) this.ctx.scene.remove(r.car);
          const md = this.ctx.carModels[s.d[0]] || this.ctx.carModels[0];
          r.car = this.ctx.makeCarObject(md, new THREE.Color(md.colors[s.d[1]] || md.colors[0]));
          r.car.userData.dims = md.dims;
          if (s.d[3] >= 0 && this.ctx.onTakeParked) this.ctx.onTakeParked(s.d[3]);
          this.ctx.scene.add(r.car);
          r.carKey = key;
        }
        r.car.visible = visible;
        r.car.position.set(s.x, s.y, s.z);
        r.car.rotation.set(0, s.h, s.d[2] || 0);
        r.tag.position.set(0, 2.15, 0);
        r.group.position.set(s.x, s.y + 0.2, s.z);    // keep the tag above the car
        r.group.visible = visible;
        r.root.visible = false;
      } else if (r.ride) {
        // passenger: sits inside somebody's car — only the name tag shows, a bit higher
        if (r.car) { this.ctx.scene.remove(r.car); r.car = null; r.carKey = ''; }
        r.root.visible = false;
        r.group.visible = visible;
        r.group.position.set(s.x, s.y + 0.55, s.z);
      } else {
        if (r.car) { this.ctx.scene.remove(r.car); r.car = null; r.carKey = ''; }
        r.root.visible = true;
        r.group.position.set(s.x, s.y, s.z);
        r.group.rotation.y = s.h;
        r.tag.rotation.y = 0;
        this.play(r, s.a, s.ts);
        r.mixer.update(dt);
      }
    }
  }

  // obstacles for local collision tests
  obstacles() {
    const out = [];
    for (const r of this.remotes.values()) {
      if (!r.mapOk) continue;
      if (r.car) out.push({ kind: 'car', id: r.id, x: r.x, z: r.z, h: r.h, dims: r.car.userData.dims, name: r.name });
      else if (!r.ride) out.push({ kind: 'person', x: r.x, z: r.z, name: r.name });
    }
    return out;
  }
  count() { return this.remotes.size; }
  list() { return [...this.remotes.values()].map((r) => ({ name: r.name, mapOk: r.mapOk, driving: !!r.car })); }
}

function sample(snaps, t) {
  if (!snaps.length) return null;
  if (snaps.length === 1 || t <= snaps[0].t) return snaps[0];
  for (let i = snaps.length - 1; i > 0; i--) {
    const a = snaps[i - 1], b = snaps[i];
    if (t >= a.t) {
      if (t >= b.t) {     // short extrapolation past the newest snapshot (≤ 0.3 s)
        const k = Math.min(0.3, t - b.t) / Math.max(0.05, b.t - a.t);
        return { ...b, x: b.x + (b.x - a.x) * k, z: b.z + (b.z - a.z) * k };
      }
      const u = (t - a.t) / Math.max(1e-3, b.t - a.t);
      let dh = b.h - a.h; dh = Math.atan2(Math.sin(dh), Math.cos(dh));
      return { ...b, x: a.x + (b.x - a.x) * u, y: a.y + (b.y - a.y) * u, z: a.z + (b.z - a.z) * u, h: a.h + dh * u };
    }
  }
  return snaps[snaps.length - 1];
}

function makeNameTag(text) {
  const c = document.createElement('canvas'); c.width = 256; c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = 'rgba(12,14,18,.7)';
  g.beginPath(); g.roundRect(8, 8, 240, 48, 14); g.fill();
  g.fillStyle = '#ffcf5a'; g.font = '600 28px -apple-system, Helvetica, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.fillText(text.slice(0, 16), 128, 33);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthWrite: false, transparent: true }));
  s.scale.set(1.6, 0.4, 1);
  s.renderOrder = 10;
  return s;
}
