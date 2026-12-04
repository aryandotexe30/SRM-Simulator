// Multiplayer relay for SRM Simulator (Vercel Function, Node.js + Fluid Compute WebSockets).
//
// Clients connect to  wss://<host>/api/mp?room=ABCDE  and send small JSON state messages (~8/s).
// Every message is re-broadcast to the other sockets in the same room. A room is just a code.
//
// Scaling: Vercel may run several function instances, and each WebSocket stays pinned to the
// instance it landed on. If REDIS_URL / KV_URL is configured (e.g. Upstash Redis from the Vercel
// Marketplace) instances relay to each other via Redis pub/sub — but only for rooms that actually span
// more than one instance (tracked in a short-lived Redis set), to keep the Redis command count low.
// Without Redis it still works for everyone who lands on the same instance.
import http from 'http';
import { WebSocketServer } from 'ws';

const server = http.createServer((req, res) => {
  res.writeHead(426, { 'content-type': 'text/plain' });
  res.end('SRM Simulator multiplayer endpoint — connect with a WebSocket.');
});
const wss = new WebSocketServer({ server, maxPayload: 4096 });

const INSTANCE = Math.random().toString(36).slice(2, 10);
const rooms = new Map();            // room -> { sockets:Set, remote:boolean, timer }
const MAX_PER_ROOM = 24;

let pub = null, sub = null;
const REDIS_URL = process.env.REDIS_URL || process.env.KV_URL || process.env.UPSTASH_REDIS_URL;
if (REDIS_URL) {
  const { default: Redis } = await import('ioredis');
  const opts = { maxRetriesPerRequest: 2, enableReadyCheck: false, lazyConnect: false };
  pub = new Redis(REDIS_URL, opts);
  sub = new Redis(REDIS_URL, opts);
  pub.on('error', () => {}); sub.on('error', () => {});
  sub.on('message', (channel, msg) => {
    const room = channel.slice(3);
    const sep = msg.indexOf('|');
    if (msg.slice(0, sep) === INSTANCE) return;
    deliver(room, msg.slice(sep + 1), null);
  });
}

function deliver(room, data, except) {
  const r = rooms.get(room);
  if (!r) return;
  for (const c of r.sockets) if (c !== except && c.readyState === 1) c.send(data);
}

async function refreshPresence(room) {
  const r = rooms.get(room);
  if (!r || !pub) return;
  try {
    const key = 'mp:inst:' + room;
    const res = await pub.multi().sadd(key, INSTANCE).expire(key, 12).smembers(key).exec();
    const members = res[2][1] || [];
    r.remote = members.some((m) => m !== INSTANCE);
  } catch { r.remote = true; }   // be safe: relay if unsure
}

function joinRoom(room, ws) {
  let r = rooms.get(room);
  if (!r) {
    r = { sockets: new Set(), remote: false, timer: null };
    rooms.set(room, r);
    if (sub) {
      sub.subscribe('mp:' + room).catch(() => {});
      refreshPresence(room);
      r.timer = setInterval(() => refreshPresence(room), 4000);
    }
  }
  r.sockets.add(ws);
  return r;
}

function leaveRoom(room, ws) {
  const r = rooms.get(room);
  if (!r) return;
  r.sockets.delete(ws);
  if (!r.sockets.size) {
    clearInterval(r.timer);
    rooms.delete(room);
    if (sub) { sub.unsubscribe('mp:' + room).catch(() => {}); pub.srem('mp:inst:' + room, INSTANCE).catch(() => {}); }
  }
}

wss.on('connection', (ws, req) => {
  const url = new URL(req.url, 'http://local');
  const room = (url.searchParams.get('room') || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 12);
  if (room.length < 3) { ws.close(1008, 'room code required'); return; }
  const existing = rooms.get(room);
  if (existing && existing.sockets.size >= MAX_PER_ROOM) { ws.close(1013, 'room full'); return; }
  const r = joinRoom(room, ws);
  let budget = 30, last = Date.now();                       // simple flood protection: ~20 msgs/s sustained
  ws.on('message', (data) => {
    const now = Date.now();
    budget = Math.min(30, budget + (now - last) / 50); last = now;
    if (budget < 1) return;
    budget -= 1;
    const s = data.toString();
    if (s.length > 2048 || s[0] !== '{') return;
    deliver(room, s, ws);
    if (pub && r.remote) pub.publish('mp:' + room, INSTANCE + '|' + s).catch(() => {});
  });
  ws.on('close', () => leaveRoom(room, ws));
  ws.on('error', () => leaveRoom(room, ws));
  ws.send(JSON.stringify({ t: 'welcome', room, players: r.sockets.size }));
});

export default server;
