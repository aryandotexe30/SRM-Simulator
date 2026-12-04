// Open City — open-world explorer for the Blender-generated city.
// Coordinates: Blender (x, y, z-up)  ->  three.js (x, z = -y, y-up).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { Sky } from 'three/addons/objects/Sky.js';
import Stats from 'three/addons/libs/stats.module.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { GameAudio } from './audio.js';
import { Multiplayer } from './mp.js';
const sfx = new GameAudio();

const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (e0, e1, x) => { const t = clamp((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t); };
const wrapAngle = (a) => Math.atan2(Math.sin(a), Math.cos(a));

// ------------------------------------------------------------------------------------------ renderer
const canvas = $('game');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.9;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const MAX_ANISO = Math.min(8, renderer.capabilities.getMaxAnisotropy());

const QUALITY = [
  { name: 'Low', pr: 0.75, shadow: 1024, props: 260, far: 1800 },
  { name: 'Medium', pr: 1.0, shadow: 2048, props: 420, far: 2600 },
  { name: 'High', pr: 1.5, shadow: 4096, props: 600, far: 3500 },
];
let qi = 1;
try { const s = localStorage.getItem('opencity.quality'); if (s !== null) qi = clamp(+s, 0, 2); } catch (e) { /* storage unavailable */ }

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(62, innerWidth / innerHeight, 0.25, 3500);
const stats = new Stats();
stats.dom.id = 'stats';
stats.dom.style.top = 'auto'; stats.dom.style.bottom = '0px';
document.body.appendChild(stats.dom);

function applyQuality() {
  const q = QUALITY[qi];
  renderer.setPixelRatio(Math.min(devicePixelRatio, q.pr));
  renderer.setSize(innerWidth, innerHeight, false);
  camera.far = q.far;
  camera.updateProjectionMatrix();
  if (sun.shadow.mapSize.x !== q.shadow) {
    sun.shadow.mapSize.set(q.shadow, q.shadow);
    if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; }
  }
  $('quality').textContent = `${q.name} quality`;
  try { localStorage.setItem('opencity.quality', String(qi)); } catch (e) { /* ignore */ }
}
addEventListener('resize', () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight, false); });

// ------------------------------------------------------------------------------------------ sky, lights, fog
const sky = new Sky();
sky.scale.setScalar(20000);
const su = sky.material.uniforms;
su.turbidity.value = 3.8; su.rayleigh.value = 2.1; su.mieCoefficient.value = 0.004; su.mieDirectionalG.value = 0.82;
scene.add(sky);

const envScene = new THREE.Scene();
const envSky = new Sky();
envSky.scale.setScalar(1000);
envScene.add(envSky);
const pmrem = new THREE.PMREMGenerator(renderer);
let envRT = null;

const sun = new THREE.DirectionalLight(0xffffff, 3);
sun.castShadow = true;
sun.shadow.camera.left = -75; sun.shadow.camera.right = 75; sun.shadow.camera.top = 75; sun.shadow.camera.bottom = -75;
sun.shadow.camera.near = 10; sun.shadow.camera.far = 900;
sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.04;
scene.add(sun, sun.target);
const hemi = new THREE.HemisphereLight(0xcfe3ff, 0x4a4238, 0.8);
scene.add(hemi);
scene.fog = new THREE.FogExp2(0xbfd1e5, 0.00042);

// stars
{
  const n = 2500, pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const u = Math.random() * 2 - 1, t = Math.random() * Math.PI * 2, r = 9000;
    const s = Math.sqrt(1 - u * u);
    pos.set([Math.cos(t) * s * r, Math.abs(u) * r, Math.sin(t) * s * r], i * 3);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  var stars = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false }));
  scene.add(stars);
}

// ------------------------------------------------------------------------------------------ textures & materials
const texLoader = new THREE.TextureLoader();
const texCache = new Map();
function tex(file, srgb, repeat = true) {
  if (texCache.has(file)) return texCache.get(file);
  const t = texLoader.load(`assets/tex/${file}`);
  t.flipY = false;                      // glTF UV convention
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = MAX_ANISO;
  texCache.set(file, t);
  return t;
}

let MANIFEST = {};
const emissiveMats = [];   // facade windows: brighten at night
const glowMats = [];       // lamps / headlights
const cityMatCache = new Map();
function cityMaterial(name) {
  if (cityMatCache.has(name)) return cityMatCache.get(name);
  let m;
  const meta = MANIFEST[name];
  if (name === 'kalasam') {
    m = new THREE.MeshStandardMaterial({ color: 0xd9a531, roughness: 0.25, metalness: 0.9 });
  } else if (name === 'tank_black') {
    m = new THREE.MeshStandardMaterial({ color: 0x141414, roughness: 0.55, metalness: 0.0 });
  } else if (name === 'water' || name.startsWith('water')) {
    m = new THREE.MeshStandardMaterial({ color: 0x0d2b33, roughness: 0.06, metalness: 0.15, normalMap: waterNormal(), normalScale: new THREE.Vector2(0.35, 0.35), envMapIntensity: 1.2 });
    m.userData.water = true;
  } else if (meta) {
    m = new THREE.MeshStandardMaterial({
      map: tex(`${name}_albedo.jpg`, true),
      normalMap: tex(`${name}_normal.jpg`, false),
      normalScale: new THREE.Vector2(0.9, -0.9),
      roughnessMap: tex(`${name}_rm.jpg`, false),
      metalnessMap: tex(`${name}_rm.jpg`, false),
      roughness: 1, metalness: 1,
    });
    if (meta.emissive) {
      m.emissiveMap = tex(`${name}_emit.jpg`, true);
      m.emissive = new THREE.Color(0xffffff);
      m.emissiveIntensity = 0;
      emissiveMats.push(m);
    }
    if (name.startsWith('fac_glass')) m.envMapIntensity = 1.4;
    if (name === 'plaza' || name === 'concrete') { m.polygonOffset = true; m.polygonOffsetFactor = -1; m.polygonOffsetUnits = -2; }
  } else {
    m = new THREE.MeshStandardMaterial({ color: 0x888888, roughness: 0.8 });
  }
  m.name = name;
  cityMatCache.set(name, m);
  return m;
}

function waterNormal() {
  const S = 256, c = document.createElement('canvas'); c.width = c.height = S;
  const g = c.getContext('2d'), img = g.createImageData(S, S);
  const h = new Float32Array(S * S);
  const waves = Array.from({ length: 14 }, () => [Math.random() * 6.28, (1 + Math.floor(Math.random() * 6)) * (Math.random() < .5 ? -1 : 1), 1 + Math.floor(Math.random() * 6), Math.random()]);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    let v = 0; for (const [p, fx, fy, a] of waves) v += a * Math.sin((fx * x + fy * y) / S * 6.283 + p); h[y * S + x] = v;
  }
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const dx = h[y * S + (x + 1) % S] - h[y * S + (x - 1 + S) % S], dy = h[((y + 1) % S) * S + x] - h[((y - 1 + S) % S) * S + x];
    let nx = -dx * 2, ny = -dy * 2, nz = 1; const l = Math.hypot(nx, ny, nz);
    const i = (y * S + x) * 4; img.data[i] = (nx / l * .5 + .5) * 255; img.data[i + 1] = (ny / l * .5 + .5) * 255; img.data[i + 2] = (nz / l * .5 + .5) * 255; img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(4, 4);
  return t;
}

// ------------------------------------------------------------------------------------------ loading
const manager = new THREE.LoadingManager();
const gltf = new GLTFLoader(manager);
gltf.setDRACOLoader(new DRACOLoader().setDecoderPath('./lib/three/examples/jsm/libs/draco/gltf/'));
const progress = { city: 0, char: 0, props: 0 };
function setProgress(k, v) {
  progress[k] = v;
  const p = progress.city * 0.7 + progress.char * 0.25 + progress.props * 0.05;
  $('bar').style.width = `${Math.round(p * 100)}%`;
}
const loadGLB = (url, key) => new Promise((res, rej) => gltf.load(url, res, (e) => e.total && setProgress(key, e.loaded / e.total), rej));

let DATA, L, W, HALF;
const world = { colliders: [], grid: new Map(), CELL: 40 };
let player, mixer, actions = {}, current = null, charRoot, charClips = [], mp = null;
const props = {};

let MAPID = 'srm';
const OSM = () => DATA && DATA.kind === 'osm';
async function boot(map) {
  MAPID = map;
  const dataUrl = map === 'srm' ? 'assets/srm/world_data.json' : 'assets/city_data.json';
  const glbUrl = map === 'srm' ? 'assets/srm/world.glb' : 'assets/city.glb';
  $('status').textContent = 'Loading map data…';
  [DATA, MANIFEST] = await Promise.all([
    fetch(dataUrl).then((r) => r.json()),
    fetch('assets/tex/manifest.json').then((r) => r.json()),
  ]);
  L = DATA.lines; W = DATA.widths; HALF = DATA.half;
  if (OSM()) { prepareGraph(); buildRoadIndex(); $('attrib').style.display = 'block'; }
  $('status').textContent = map === 'srm' ? 'Building SRM Kattankulathur from OpenStreetMap…' : 'Loading city geometry (5 × 5 km)…';
  const [city, chr, prp, cars] = await Promise.all([
    loadGLB(glbUrl, 'city'),
    loadGLB('assets/character.glb', 'char'),
    loadGLB('assets/props.glb', 'props'),
    loadGLB('assets/cars.glb', 'props'),
  ]);
  $('status').textContent = 'Building the world…';
  await new Promise((r) => setTimeout(r, 30));
  setupCity(city.scene);
  if (OSM()) await loadLandmarks();
  setupCars(cars.scene);
  setupProps(prp.scene);
  setupNearPool();
  setupCharacter(chr);
  buildColliders();
  setupTraffic();
  spawnShowcaseAlto();
  setupMultiplayer();
  buildMaps();
  applyQuality();
  updateTime(0, true);
  // warm up: compile shaders before the player sees the first frame
  renderer.compile(scene, camera);
  $('status').textContent = `${DATA.buildings.length.toLocaleString()} buildings · ${DATA.trees.length.toLocaleString()} trees · ${DATA.cars.length.toLocaleString()} parked cars`;
  $('bar').style.width = '100%';
  const btn = $('play'); btn.disabled = false; btn.textContent = 'Click to play';
  btn.onclick = () => {
    $('overlay').style.display = 'none'; canvas.requestPointerLock(); started = true; sfx.init();
    const room = $('mproom').value.trim(), name = $('mpname').value.trim();
    if (room) mp.join(room, name || 'Player');
  };
  const qs = new URLSearchParams(location.search);
  if (qs.has('autostart')) {           // test / screenshot mode
    $('overlay').style.display = 'none'; started = true;
    if (qs.has('t')) { timeOfDay = +qs.get('t'); updateTime(0, true); }
    if (qs.has('x')) { state.pos.x = +qs.get('x'); state.pos.z = +qs.get('z'); state.pos.y = groundAt(state.pos.x, state.pos.z); }
    if (qs.has('yaw')) cam.yaw = +qs.get('yaw');
    if (qs.has('pitch')) cam.pitch = +qs.get('pitch');
    if (qs.has('dist')) cam.dist = cam.smoothDist = +qs.get('dist');
    if (qs.has('walk')) keys.add('KeyW');
  }
  requestAnimationFrame(loop);
}

// ------------------------------------------------------------------------------------------ hand-built landmarks (SRM map)
const landmarkColliders = [];
async function loadLandmarks() {
  let ids = [];
  try { ids = await fetch('assets/srm/landmarks/index.json').then((r) => (r.ok ? r.json() : [])); } catch (e) { ids = []; }
  await Promise.all(ids.map(async (id) => {
    try {
      const [meta, g] = await Promise.all([fetch(`assets/srm/landmarks/${id}.json`).then((r) => r.json()), loadGLB(`assets/srm/landmarks/${id}.glb`, 'props')]);
      const [ax, ay, rot] = meta.anchor;
      const root = g.scene;
      root.position.set(ax, 0.02, -ay);
      root.rotation.y = rot;
      root.traverse((o) => {
        if (!o.isMesh) return;
        o.castShadow = true; o.receiveShadow = true;
        const ms = Array.isArray(o.material) ? o.material : [o.material];
        for (const m of ms) {
          if (m.emissiveMap && !emissiveMats.includes(m)) { m.emissive = new THREE.Color(0xffffff); m.emissiveIntensity = 0; emissiveMats.push(m); }
          if (m.map) m.map.anisotropy = MAX_ANISO;
          if (m.transparent && m.opacity > 0.95) m.transparent = false;
        }
      });
      root.updateMatrixWorld(true);
      scene.add(root);
      for (const [cx, cy, crot, hl, hw, h] of meta.colliders) {
        const wx = ax + cx * Math.cos(rot) - cy * Math.sin(rot), wy = ay + cx * Math.sin(rot) + cy * Math.cos(rot);
        landmarkColliders.push([wx, -wy, rot + crot, hl, hw, h, meta.name]);
      }
      DATA.labels.push([meta.name, ax, -ay, 'building']);
    } catch (e) { console.warn('landmark failed', id, e); }
  }));
}

// ------------------------------------------------------------------------------------------ city
let waterMats = [];
function setupCity(root) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    const name = (o.material && o.material.name) || '';
    const mat = cityMaterial(name);
    o.material = mat;
    if (mat.userData.water) waterMats.push(mat);
    const ground = /^(road|crosswalk|asphalt|sidewalk|grass|plaza|water|dirt|ground|farmland|railway)/.test(name) || o.name === 'terrain';
    o.castShadow = !ground;
    o.receiveShadow = true;
    o.matrixAutoUpdate = false;
    o.updateMatrix();
  });
  const terrain = root.getObjectByName('terrain');
  if (terrain) { terrain.position.y = -0.45; terrain.updateMatrix(); terrain.material = terrain.material.clone(); terrain.material.polygonOffset = false; }
  root.updateMatrixWorld(true);
  scene.add(root);
}

// ------------------------------------------------------------------------------------------ props (instanced, chunked)
const PCHUNK = 250;
const propChunks = new Map(); // key -> {cx, cz, groups: [InstancedMesh], kind}
function protoParts(obj) {
  const parts = [];
  obj.updateMatrixWorld(true);
  obj.traverse((o) => { if (o.isMesh) parts.push({ geo: o.geometry, mat: o.material, m: o.matrixWorld.clone() }); });
  return parts;
}
function fixPropMaterial(m) {
  if (m.userData.fixed) return m;
  m.userData.fixed = true;
  const n = m.name;
  if (n.startsWith('leaves')) {
    m.map = tex(`${n}_albedo.png`, true, false); m.normalMap = tex(`${n}_normal.jpg`, false, false);
    m.normalScale = new THREE.Vector2(0.6, -0.6);
    m.alphaTest = 0.45; m.transparent = false; m.opacity = 1; m.depthWrite = true; m.blending = THREE.NormalBlending; m.side = THREE.DoubleSide; m.color.set(0xffffff); m.roughness = 0.85; m.metalness = 0;
    m.alphaToCoverage = true;
  } else if (/^billboard_\d$/.test(n)) {
    m.map = tex(`${n}_albedo.jpg`, true, false); m.color.set(0xffffff); m.emissiveMap = m.map; m.emissive = new THREE.Color(0xffffff);
    m.emissiveIntensity = 0; m.userData.glow = 'billboard'; glowMats.push(m);
  } else if (n === 'palm_trunk') {
    m.map = tex('bark_albedo.jpg', true); m.normalMap = tex('bark_normal.jpg', false); m.color.set(0xb8a68e); m.roughness = 0.95; m.metalness = 0;
  } else if (n === 'coconut') { m.color.set(0x5a6a1e); m.roughness = 0.7; m.metalness = 0;
  } else if (n === 'bark') {
    m.map = tex('bark_albedo.jpg', true); m.normalMap = tex('bark_normal.jpg', false); m.color.set(0xffffff); m.roughness = 0.95; m.metalness = 0;
  } else if (n === 'car_paint') {
    const p = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.32, metalness: 0.45, clearcoat: 1, clearcoatRoughness: 0.08, name: n });
    p.userData.fixed = true; return p;
  } else if (n === 'car_glass') {
    m.color.set(0x0c1216); m.roughness = 0.02; m.metalness = 0.15; m.envMapIntensity = 1.8;
    m.transparent = true; m.opacity = 0.62; m.depthWrite = false;
  } else if (n === 'car_interior') { m.roughness = 0.9; m.metalness = 0; }
  else if (n === 'car_hubcap') { m.roughness = 0.3; m.metalness = 0.7; }
  else if (n === 'lamp_glow' || n === 'headlight' || n === 'taillight' || n === 'indicator') {
    m.emissive = m.emissive || new THREE.Color(); m.emissive.copy(m.color); m.userData.glow = n; glowMats.push(m);
  } else if (/^signal_(red|yellow|green)$/.test(n)) {
    const b = new THREE.MeshBasicMaterial({ color: 0xffffff, name: n, toneMapped: false }); b.userData.fixed = true; b.userData.signal = n; return b;
  }
  return m;
}
// ------------------------------------------------------------------------------------------ car models (cars.glb)
const CAR_MODELS = []; // {id, label, hi, lo, colors, colorNames, weights, dims:[L,W,H]}
function setupCars(root) {
  for (const o of root.children) {
    const m = /^car_([a-z0-9]+)$/.exec(o.name);
    if (!m) continue;
    const lod = root.getObjectByName(o.name + '_lod1') || o;
    const ex = o.userData || {};
    const fix = (p) => ({ ...p, mat: fixPropMaterial(p.mat) });
    CAR_MODELS.push({
      id: m[1], label: ex.label || m[1], hi: protoParts(o).map(fix), lo: protoParts(lod).map(fix),
      colors: (ex.colors || ['#cccccc']).map((c) => new THREE.Color(c)), colorNames: ex.color_names || [],
      weights: ex.color_weights || [1], dims: ex.dims || [4, 1.7, 1.5],
      driver: ex.driver ? new THREE.Vector3(ex.driver[0], ex.driver[2], -ex.driver[1]) : null,
    });
    CAR_MODELS[CAR_MODELS.length - 1].lod = lodParts(CAR_MODELS[CAR_MODELS.length - 1].lo);
  }
  if (!CAR_MODELS.length) throw new Error('no car models found in cars.glb');
  console.log('car models:', CAR_MODELS.map((c) => c.label).join(', '));
}
// Car mix: the Alto is India's most common car, so ~30% of cars are Altos; the parked cars nearest the
// spawn point are always Altos so you meet one straight away. Deterministic, so every player sees the same cars.
const ALTO_SHARE = 0.3;
let spawnAltos = new Set();
function modelFor(i) {
  const n = CAR_MODELS.length;
  if (n === 1 || spawnAltos.has(i)) return 0;
  const x = Math.sin(i * 78.233 + 1.7) * 43758.5453, r = x - Math.floor(x);
  return r < ALTO_SHARE ? 0 : 1 + (i % (n - 1));
}
function pickSpawnAltos() {
  const [sx, sy] = DATA.spawn;
  spawnAltos = new Set(DATA.cars.map((c, i) => [Math.hypot(c[0] - sx, c[1] - sy), i]).sort((a, b) => a[0] - b[0]).slice(0, 3).map((e) => e[1]));
}
// Distant parked cars: every part merged into ONE geometry with per-vertex colours (alpha = paint mask),
// so a whole chunk of one model is a single draw call while instance colours still only tint the paint.
const lodMaterial = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.42, metalness: 0.25, name: 'car_paint' });
lodMaterial.onBeforeCompile = (sh) => {
  sh.vertexShader = sh.vertexShader.replace('#include <color_vertex>', `
    vColor = vec4(1.0);
    vColor *= color;
    #ifdef USE_INSTANCING_COLOR
      vColor.xyz = mix(vColor.xyz, vColor.xyz * instanceColor.xyz, color.a);
    #endif
    vColor.a = 1.0;`);
};
function lodParts(parts) {
  const geos = parts.map((p) => {
    let g = p.geo.clone(); g.applyMatrix4(p.m);
    if (g.index) g = g.toNonIndexed();
    for (const k of Object.keys(g.attributes)) if (k !== 'position' && k !== 'normal') g.deleteAttribute(k);
    const paint = p.mat.name === 'car_paint', c = p.mat.color || new THREE.Color(1, 1, 1);
    const n = g.attributes.position.count, col = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) col.set(paint ? [1, 1, 1, 1] : [c.r, c.g, c.b, 0], i * 4);
    g.setAttribute('color', new THREE.BufferAttribute(col, 4));
    return g;
  });
  return [{ geo: mergeGeometries(geos), mat: lodMaterial, m: new THREE.Matrix4() }];
}
function pickColor(md, seed) {
  // deterministic weighted pick (so a parked car keeps its colour)
  const x = Math.sin(seed * 12.9898 + 4.1414) * 43758.5453; let r = x - Math.floor(x);
  const tot = md.weights.reduce((a, b) => a + b, 0);
  for (let k = 0; k < md.weights.length; k++) { r -= md.weights[k] / tot; if (r <= 0) return k; }
  return 0;
}
function setupProps(root) {
  pickSpawnAltos();
  CAR_MODELS.forEach((md, mi) => { props[`car:${mi}`] = md.lod; });
  for (const name of ['tree_oak', 'tree_maple', 'tree_pine', 'tree_palm', 'streetlamp', 'traffic_light', 'bench', 'epole', 'scooter_red', 'scooter_grey', 'billboard_a', 'billboard_b']) {
    const obj = root.getObjectByName(name);
    if (!obj) { console.warn('missing prop', name); continue; }
    props[name] = protoParts(obj).map((p) => ({ ...p, mat: fixPropMaterial(p.mat) }));
  }
  const DUMMY = new THREE.Object3D();
  const buckets = new Map();
  const add = (kind, bx, by, rotZ, scale = 1, colorIdx = -1, extra = null) => {
    const x = bx, z = -by;
    const cx = Math.floor((x + HALF) / PCHUNK), cz = Math.floor((z + HALF) / PCHUNK);
    const key = `${kind}|${cx}|${cz}`;
    let b = buckets.get(key); if (!b) { b = { kind, cx, cz, items: [] }; buckets.set(key, b); }
    b.items.push({ x, z, rot: rotZ, scale, colorIdx, extra });
  };
  const TREE = ['tree_oak', 'tree_maple', 'tree_pine', 'tree_palm'];
  for (const [x, y, k, s, r] of DATA.trees) add(TREE[k], x, y, r, s);
  for (const [x, y, r] of DATA.lamps) add('streetlamp', x, y, r);
  for (const [x, y, r] of DATA.tlights) add('traffic_light', x, y, r);
  for (const [x, y, r] of DATA.benches) add('bench', x, y, r);
  for (const [x, y, r] of DATA.poles || []) add('epole', x, y, r);
  for (const [x, y, r, k] of DATA.scooters || []) add(k ? 'scooter_grey' : 'scooter_red', x, y, r);
  for (const [x, y, r, k] of DATA.billboards || []) add(k ? 'billboard_b' : 'billboard_a', x, y, r);
  DATA.cars.forEach(([x, y, r], i) => { const mi = modelFor(i); add(`car:${mi}`, x, y, r, 1, pickColor(CAR_MODELS[mi], i), i); });
  const m4 = new THREE.Matrix4();
  for (const b of buckets.values()) {
    const parts = props[b.kind];
    if (!parts) continue;
    const isCar = b.kind.startsWith('car:');
    const meshes = parts.map((p) => {
      const im = new THREE.InstancedMesh(p.geo, p.mat, b.items.length);
      im.userData.m = p.m;
      b.items.forEach((it, i) => {
        DUMMY.position.set(it.x, isCar || OSM() ? (OSM() ? 0.03 : 0) : 0.15, it.z);
        DUMMY.rotation.set(0, it.rot, 0);
        DUMMY.scale.setScalar(it.scale);
        DUMMY.updateMatrix();
        m4.multiplyMatrices(DUMMY.matrix, p.m);
        im.setMatrixAt(i, m4);
        if (isCar && p.mat.name === 'car_paint') im.setColorAt(i, CAR_MODELS[+b.kind.slice(4)].colors[it.colorIdx]);
        if (b.kind === 'traffic_light' && p.mat.userData.signal) im.setColorAt(i, new THREE.Color(0x222222));
      });
      im.castShadow = b.kind !== 'bench' && !isCar;
      im.receiveShadow = true;
      im.computeBoundingSphere();
      im.visible = false;
      scene.add(im);
      return im;
    });
    b.meshes = meshes;
    b.center = new THREE.Vector3((b.cx + 0.5) * PCHUNK - HALF, 0, (b.cz + 0.5) * PCHUNK - HALF);
    b.range = b.kind.startsWith('tree') ? 1.0 : b.kind === 'bench' ? 0.4 : isCar ? 0.55 : 0.8;
    // index lookups for parked cars & signals
    if (isCar) b.items.forEach((it, i) => { parkedIndex.set(it.extra, { bucket: b, i }); });
    if (b.kind === 'traffic_light') signalBuckets.push(b);
    propChunks.set(`${b.kind}|${b.cx}|${b.cz}`, b);
  }
}
const parkedIndex = new Map();
const signalBuckets = [];

// Parked cars close to the player are drawn with the detailed model; the rest use LOD1.
const NEAR_N = 60, NEAR_R = 48;
const nearPools = [];
let nearSet = new Set(), nearTimer = 0;
const _D = new THREE.Object3D(), _M = new THREE.Matrix4(), ZERO = new THREE.Matrix4().makeScale(0, 0, 0);
function parkedMatrix(i, partM, out) {
  const [x, y, r] = DATA.cars[i];
  _D.position.set(x, 0, -y); _D.rotation.set(0, r, 0); _D.scale.setScalar(1); _D.updateMatrix();
  return out.multiplyMatrices(_D.matrix, partM);
}
function setupNearPool() {
  CAR_MODELS.forEach((md) => {
    const meshes = md.hi.map((p) => {
      const im = new THREE.InstancedMesh(p.geo, p.mat, NEAR_N);
      im.count = 0; im.castShadow = true; im.receiveShadow = true; im.frustumCulled = false; im.userData.m = p.m;
      scene.add(im); return im;
    });
    nearPools.push(meshes);
  });
}
function setLod(i, visible) {
  const ref = parkedIndex.get(i); if (!ref) return;
  for (const m of ref.bucket.meshes) { m.setMatrixAt(ref.i, visible ? parkedMatrix(i, m.userData.m, _M) : ZERO); m.instanceMatrix.needsUpdate = true; }
}
const nearList = [];
function updateNearCars(dt) {
  nearTimer -= dt; if (nearTimer > 0) return; nearTimer = 0.3;
  const p = state.pos, want = [];
  for (const c of nearby(p.x, p.z, NEAR_R, nearList)) {
    if (!c.tag || c.tag.car === undefined || c.off) continue;
    const d = Math.hypot((c.x0 + c.x1) / 2 - p.x, (c.z0 + c.z1) / 2 - p.z);
    if (d < NEAR_R) want.push([d, c.tag.car]);
  }
  want.sort((a, b) => a[0] - b[0]);
  const counts = CAR_MODELS.map(() => 0), next = new Set();
  for (const [, i] of want) { const mi = modelFor(i); if (counts[mi] < NEAR_N) { counts[mi]++; next.add(i); } }
  for (const i of nearSet) if (!next.has(i) && !parkedColliders.get(i).off) setLod(i, true);
  for (const i of next) if (!nearSet.has(i)) setLod(i, false);
  nearSet = next;
  const k = CAR_MODELS.map(() => 0);
  for (const i of next) {
    const mi = modelFor(i), slot = k[mi]++;
    const ref = parkedIndex.get(i), col = CAR_MODELS[mi].colors[ref.bucket.items[ref.i].colorIdx];
    for (const im of nearPools[mi]) { im.setMatrixAt(slot, parkedMatrix(i, im.userData.m, _M)); if (im.material.name === 'car_paint') im.setColorAt(slot, col); }
  }
  nearPools.forEach((meshes, mi) => meshes.forEach((im) => { im.count = k[mi]; im.visible = k[mi] > 0; im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true; }));
}

function updatePropVisibility() {
  const base = QUALITY[qi].props;
  const p = camera.position;
  for (const b of propChunks.values()) {
    const d = Math.hypot(p.x - b.center.x, p.z - b.center.z) - PCHUNK * 0.71;
    const vis = d < base * b.range;
    if (b.meshes[0].visible !== vis) for (const m of b.meshes) m.visible = vis;
  }
}

// ------------------------------------------------------------------------------------------ colliders & ground
function addOBB(cx, cz, h, hl, hw, top, tag = null) {
  const ch = Math.abs(Math.cos(h)), sh = Math.abs(Math.sin(h));
  const ex = ch * hl + sh * hw, ez = sh * hl + ch * hw;
  const c = addCollider(cx - ex, cz - ez, cx + ex, cz + ez, top, tag);
  Object.assign(c, { cx, cz, h, hl, hw });
  return c;
}
function addCollider(x0, z0, x1, z1, top, tag = null) {
  const c = { x0, z0, x1, z1, top, tag, off: false, cx: (x0 + x1) / 2, cz: (z0 + z1) / 2, h: 0, hl: (x1 - x0) / 2, hw: (z1 - z0) / 2 };
  world.colliders.push(c);
  const C = world.CELL;
  for (let i = Math.floor(x0 / C); i <= Math.floor(x1 / C); i++)
    for (let j = Math.floor(z0 / C); j <= Math.floor(z1 / C); j++) {
      const k = i * 100000 + j; let a = world.grid.get(k); if (!a) world.grid.set(k, a = []); a.push(c);
    }
  return c;
}
const parkedColliders = new Map();
function buildColliders() {
  if (OSM()) for (const [cx, cz, a, hl, hw, top, name] of DATA.buildings) addOBB(cx, cz, a, hl, hw, top, name ? { name } : null);
  else for (const [x0, y0, x1, y1, top] of DATA.buildings) addCollider(x0, -y1, x1, -y0, top);
  for (const [cx, cz, a, hl, hw, top, name] of landmarkColliders) addOBB(cx, cz, a, hl, hw, top, { name });
  for (const [x, y, k, s] of DATA.trees) { const r = 0.28 * s; addCollider(x - r, -y - r, x + r, -y + r, 6); }
  for (const [x, y] of DATA.lamps) addCollider(x - 0.14, -y - 0.14, x + 0.14, -y + 0.14, 8);
  for (const [x, y] of DATA.tlights) addCollider(x - 0.14, -y - 0.14, x + 0.14, -y + 0.14, 6);
  for (const [x, y] of DATA.poles || []) addCollider(x - 0.13, -y - 0.13, x + 0.13, -y + 0.13, 9);
  for (const [x, y, r] of DATA.scooters || []) addOBB(x, -y, r, 0.9, 0.35, 1.1);
  for (const [x, y, r] of DATA.billboards || []) for (const s of [-2.2, 2.2]) addCollider(x - Math.sin(r) * s - 0.15, -(y + Math.cos(r) * s) - 0.15, x - Math.sin(r) * s + 0.15, -(y + Math.cos(r) * s) + 0.15, 9);
  if (DATA.wires) buildWires();
  for (const [x, y, r] of DATA.benches) { const ax = Math.abs(Math.cos(r)) > 0.5; const hx = ax ? 0.95 : 0.35, hz = ax ? 0.35 : 0.95; addCollider(x - hx, -y - hz, x + hx, -y + hz, 0.9); }
  if (!OSM()) for (const [x0, y0, x1, y1] of DATA.water) addCollider(x0 - 1.2, -y1 - 1.2, x1 + 1.2, -y0 + 1.2, 0.5);
  DATA.cars.forEach(([x, y, r], i) => {
    const [cl, cw] = CAR_MODELS[modelFor(i)].dims;
    parkedColliders.set(i, addOBB(x, -y, r, cl / 2 + 0.05, cw / 2 + 0.05, 1.5, { car: i }));
  });
}
// overhead power lines: three sagging conductors between consecutive poles
function buildWires() {
  const pos = [];
  const attach = (pi, oy, oz) => {
    const [x, y, r] = DATA.poles[pi];
    return [x - Math.sin(r) * oy, 0.03 + oz, -(y + Math.cos(r) * oy)];
  };
  for (const run of DATA.wires) {
    for (let k = 0; k < run.length - 1; k++) {
      for (const [oy, oz] of [[-0.7, 8.46], [0.7, 8.46], [0, 9.07]]) {
        const a = attach(run[k], oy, oz), b = attach(run[k + 1], oy, oz);
        const span = Math.hypot(b[0] - a[0], b[2] - a[2]), sag = Math.min(0.9, span * 0.012 + 0.15);
        let prev = a;
        for (let j = 1; j <= 8; j++) {
          const t = j / 8, p = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - sag * 4 * t * (1 - t), a[2] + (b[2] - a[2]) * t];
          pos.push(...prev, ...p); prev = p;
        }
      }
    }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  const lines = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x1c1c1c }));
  lines.matrixAutoUpdate = false;
  scene.add(lines);
}
function nearby(x, z, r, out) {
  out.length = 0;
  const C = world.CELL;
  const stamp = ++nearby.stamp;
  for (let i = Math.floor((x - r) / C); i <= Math.floor((x + r) / C); i++)
    for (let j = Math.floor((z - r) / C); j <= Math.floor((z + r) / C); j++) {
      const a = world.grid.get(i * 100000 + j); if (!a) continue;
      for (const c of a) if (c._s !== stamp && !c.off) { c._s = stamp; out.push(c); }
    }
  return out;
}
nearby.stamp = 0;
const tmpList = [];

function blockIndex(v) {
  // v is a Blender-space coordinate on either axis; returns block index or -1 when on a road.
  const i = Math.floor((v + HALF) / 125);
  if (i < 0 || i >= 40) return -1;
  const a = L[i] + W[i] / 2, b = L[i + 1] - W[i + 1] / 2;
  return v > a && v < b ? i : -1;
}
// ---- real-map helpers (OSM): road index for names, snapping and footstep surfaces
const roadIdx = new Map();
function buildRoadIndex() {
  for (const [pts, w, cls, name] of DATA.roads) {
    if (cls === 'water') continue;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1], seg = { a, b, w, cls, name };
      const x0 = Math.floor((Math.min(a[0], b[0]) - w) / 50), x1 = Math.floor((Math.max(a[0], b[0]) + w) / 50);
      const z0 = Math.floor((Math.min(a[1], b[1]) - w) / 50), z1 = Math.floor((Math.max(a[1], b[1]) + w) / 50);
      for (let ix = x0; ix <= x1; ix++) for (let iz = z0; iz <= z1; iz++) { const k = ix * 10000 + iz; let l = roadIdx.get(k); if (!l) roadIdx.set(k, l = []); l.push(seg); }
    }
  }
}
function nearestRoad(x, z, maxR = 60, filter = null) {
  let best = null, bd = maxR;
  for (let ix = Math.floor((x - maxR) / 50); ix <= Math.floor((x + maxR) / 50); ix++)
    for (let iz = Math.floor((z - maxR) / 50); iz <= Math.floor((z + maxR) / 50); iz++) {
      for (const sg of roadIdx.get(ix * 10000 + iz) || []) {
        if (filter && !filter(sg)) continue;
        const ax = sg.b[0] - sg.a[0], az = sg.b[1] - sg.a[1], l2 = ax * ax + az * az || 1;
        const t = clamp(((x - sg.a[0]) * ax + (z - sg.a[1]) * az) / l2, 0, 1);
        const px = sg.a[0] + ax * t, pz = sg.a[1] + az * t, d = Math.hypot(x - px, z - pz);
        if (d < bd) { bd = d; best = { seg: sg, d, px, pz, dir: Math.atan2(-az, ax) }; }
      }
    }
  return best;
}
const ROAD_NAMES = { trunk: 'Highway', primary: 'Main road', secondary: 'Main road', tertiary: 'Road', residential: 'Residential lane',
  living_street: 'Lane', unclassified: 'Road', service: 'Service road', track: 'Dirt track', path: 'Path', footway: 'Footpath' };
function pointInPoly(x, z, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, zi] = poly[i], [xj, zj] = poly[j];
    if ((zi > z) !== (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi + 1e-12) + xi) inside = !inside;
  }
  return inside;
}
function osmPlace(x, z) {
  for (const c of nearby(x, z, 2, tmpList)) {
    if (!c.tag || !c.tag.name) continue;
    const fx = Math.cos(c.h), fz = -Math.sin(c.h), dx = x - c.cx, dz = z - c.cz;
    if (Math.abs(dx * fx + dz * fz) < c.hl + 3 && Math.abs(dx * Math.sin(c.h) + dz * Math.cos(c.h)) < c.hw + 3) return c.tag.name;
  }
  for (const [name, poly] of DATA.areas) if (pointInPoly(x, z, poly)) return name;
  let best = null, bd = 1e9;
  for (const [name, lx, lz, type] of DATA.labels) if (type === 'place') { const d = Math.hypot(lx - x, lz - z); if (d < bd) { bd = d; best = name; } }
  return best ? (bd < 700 ? best : `Near ${best}`) : '';
}
function groundAt(x, z) {
  if (OSM()) return 0.04;
  const i = blockIndex(x), j = blockIndex(-z);
  return i >= 0 && j >= 0 ? 0.15 : 0.0;
}
function surfaceAt(x, z) {
  if (OSM()) { const r = nearestRoad(x, z, 8); return r && r.d < r.seg.w / 2 + 0.3 ? 'paving' : 'grass'; }
  const i = blockIndex(x), j = blockIndex(-z);
  if (i < 0 || j < 0) return 'asphalt';
  const d = DATA.districts[i * 40 + j];
  const edge = Math.min(x - d[0], d[2] - x, -z - d[1], d[3] + z);
  return (d[4] === 'park' || d[4] === 'residential') && edge > 5.2 ? 'grass' : 'paving';
}
function districtAt(x, z) {
  if (OSM()) return null;
  const i = blockIndex(x), j = blockIndex(-z);
  if (i < 0 || j < 0) return null;
  return DATA.districts[i * 40 + j];
}
const ordinal = (n) => { const s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };
function streetName(x, z) {
  if (OSM()) {
    const named = nearestRoad(x, z, 45, (sg) => !!sg.name);
    if (named) return named.seg.name;
    const any = nearestRoad(x, z, 45);
    return any ? (ROAD_NAMES[any.seg.cls] || 'Road') : '';
  }
  // nearest avenue (Blender x-lines) and street (Blender y-lines)
  const ai = clamp(Math.round((x + HALF) / 125), 0, 40), si = clamp(Math.round((-z + HALF) / 125), 0, 40);
  const ave = `${ordinal(ai + 1)} Avenue`, st = `${ordinal(si + 1)} Street`;
  const da = Math.abs(x - L[ai]), ds = Math.abs(-z - L[si]);
  return da < ds ? `${ave} · near ${st}` : `${st} · near ${ave}`;
}

// Separating-axis test between two oriented rectangles (centre, heading h, half-length along h, half-width).
// Forward of heading h is (cos h, -sin h); returns the push {nx, nz, depth} that moves A out of B, or null.
function satRect(ax, az, ah, ahl, ahw, bx, bz, bh, bhl, bhw) {
  const ac = Math.cos(ah), as = Math.sin(ah), bc = Math.cos(bh), bs = Math.sin(bh);
  const A = [ac, -as, as, ac], B = [bc, -bs, bs, bc];
  const dx = bx - ax, dz = bz - az;
  let best = 1e9, nx = 0, nz = 0;
  for (const [x, z] of [[A[0], A[1]], [A[2], A[3]], [B[0], B[1]], [B[2], B[3]]]) {
    const ra = ahl * Math.abs(A[0] * x + A[1] * z) + ahw * Math.abs(A[2] * x + A[3] * z);
    const rb = bhl * Math.abs(B[0] * x + B[1] * z) + bhw * Math.abs(B[2] * x + B[3] * z);
    const d = dx * x + dz * z, o = ra + rb - Math.abs(d);
    if (o <= 0) return null;
    if (o < best) { best = o; const sg = d > 0 ? -1 : 1; nx = x * sg; nz = z * sg; }
  }
  return { nx, nz, depth: best };
}
const trafficDims = (t) => CAR_MODELS[t.model].dims;
// push a walking player (circle) out of moving traffic cars
function resolveTrafficFoot(pos, r) {
  for (const t of traffic) {
    if (!t.active || Math.abs(t.x - pos.x) > 6 || Math.abs(t.z - pos.z) > 6) continue;
    const [cl, cw] = trafficDims(t), hl = cl / 2, hw = cw / 2;
    const fx = Math.cos(t.h), fz = -Math.sin(t.h), sx = Math.sin(t.h), sz = Math.cos(t.h);   // forward / side axes
    const dx = pos.x - t.x, dz = pos.z - t.z;
    const lx = dx * fx + dz * fz, lz = dx * sx + dz * sz;                                    // player in car space
    const cx = clamp(lx, -hl, hl), cz = clamp(lz, -hw, hw);
    let ex = lx - cx, ez = lz - cz;
    const d = Math.hypot(ex, ez);
    if (d >= r) continue;
    let push;
    if (d < 1e-6) {               // centre inside the body: leave through the closest side
      if (hl - Math.abs(lx) < hw - Math.abs(lz)) { ex = lx >= 0 ? 1 : -1; ez = 0; push = hl - Math.abs(lx) + r; }
      else { ex = 0; ez = lz >= 0 ? 1 : -1; push = hw - Math.abs(lz) + r; }
    } else { ex /= d; ez /= d; push = r - d; }
    pos.x += (ex * fx + ez * sx) * push;
    pos.z += (ex * fz + ez * sz) * push;
  }
}
function resolveCircle(pos, r, list, skip) {
  let hit = false;
  for (const c of list) {
    if (c === skip) continue;
    if (c.h) {   // oriented box
      const fx = Math.cos(c.h), fz = -Math.sin(c.h), sx = Math.sin(c.h), sz = Math.cos(c.h);
      const dx = pos.x - c.cx, dz = pos.z - c.cz, lx = dx * fx + dz * fz, lz = dx * sx + dz * sz;
      let ex = lx - clamp(lx, -c.hl, c.hl), ez = lz - clamp(lz, -c.hw, c.hw);
      const d = Math.hypot(ex, ez);
      if (d >= r) continue;
      hit = true;
      let push;
      if (d < 1e-6) {
        if (c.hl - Math.abs(lx) < c.hw - Math.abs(lz)) { ex = lx >= 0 ? 1 : -1; ez = 0; push = c.hl - Math.abs(lx) + r; }
        else { ex = 0; ez = lz >= 0 ? 1 : -1; push = c.hw - Math.abs(lz) + r; }
      } else { ex /= d; ez /= d; push = r - d; }
      pos.x += (ex * fx + ez * sx) * push; pos.z += (ex * fz + ez * sz) * push;
      continue;
    }
    const cx = clamp(pos.x, c.x0, c.x1), cz = clamp(pos.z, c.z0, c.z1);
    let dx = pos.x - cx, dz = pos.z - cz;
    const d2 = dx * dx + dz * dz;
    if (d2 >= r * r) continue;
    hit = true;
    if (d2 > 1e-10) { const d = Math.sqrt(d2), push = r - d; pos.x += dx / d * push; pos.z += dz / d * push; }
    else {
      const l = pos.x - c.x0, rr = c.x1 - pos.x, t = pos.z - c.z0, b = c.z1 - pos.z, m = Math.min(l, rr, t, b);
      if (m === l) pos.x = c.x0 - r; else if (m === rr) pos.x = c.x1 + r; else if (m === t) pos.z = c.z0 - r; else pos.z = c.z1 + r;
    }
  }
  pos.x = clamp(pos.x, -HALF + 1, HALF - 1); pos.z = clamp(pos.z, -HALF + 1, HALF - 1);
  return hit;
}
function rayBoxes(o, d, maxT, list) {
  // returns nearest hit distance (3D ray vs AABB boxes 0..top)
  let best = maxT;
  for (const c of list) {
    if (c.top < 1.2) continue;
    let t0 = 0, t1 = best;
    let slabs;
    if (c.h) {
      const fx = Math.cos(c.h), fz = -Math.sin(c.h), sx = Math.sin(c.h), sz = Math.cos(c.h);
      const ox = o.x - c.cx, oz = o.z - c.cz;
      slabs = [[ox * fx + oz * fz, d.x * fx + d.z * fz, -c.hl, c.hl], [o.y, d.y, 0, c.top], [ox * sx + oz * sz, d.x * sx + d.z * sz, -c.hw, c.hw]];
    } else slabs = [[o.x, d.x, c.x0, c.x1], [o.y, d.y, 0, c.top], [o.z, d.z, c.z0, c.z1]];
    for (const [oo, dd, lo, hi] of slabs) {
      if (Math.abs(dd) < 1e-9) { if (oo < lo || oo > hi) { t0 = 1; t1 = 0; break; } continue; }
      let a = (lo - oo) / dd, b = (hi - oo) / dd; if (a > b) [a, b] = [b, a];
      t0 = Math.max(t0, a); t1 = Math.min(t1, b); if (t0 > t1) break;
    }
    if (t0 <= t1 && t0 < best) best = t0;
  }
  return best;
}

// ------------------------------------------------------------------------------------------ character
function setupCharacter(g) {
  charRoot = g.scene;
  charRoot.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false;
    const m = o.material; const n = m.name;
    if (['hair', 'eyebrows', 'eyelashes'].includes(n)) { m.alphaTest = 0.4; m.transparent = false; m.opacity = 1; m.side = THREE.DoubleSide; m.alphaToCoverage = true; m.depthWrite = true; }
    if (n === 'eyelashes' || n === 'eyebrows') o.castShadow = false;
    if (n === 'skin') { m.roughness = 0.52; m.envMapIntensity = 0.7; }
    if (n === 'eyes') { m.roughness = 0.08; }
    if (n === 'outfit') { m.roughness = 0.9; }
  });
  player = new THREE.Group();
  player.add(charRoot);
  scene.add(player);
  charClips = g.animations;
  mixer = new THREE.AnimationMixer(charRoot);
  for (const clip of g.animations) actions[clip.name] = mixer.clipAction(clip);
  for (const k of ['idle', 'walk', 'run', 'jump']) if (!actions[k]) console.warn('missing animation', k, Object.keys(actions));
  const [sx, sy] = DATA.spawn;
  state.pos.set(sx, 0.15, -sy);
  play('idle', 0);
}
function play(name, fade = 0.25) {
  const a = actions[name]; if (!a || current === a) return;
  a.reset().setEffectiveWeight(1).fadeIn(fade).play();
  if (current) current.fadeOut(fade);
  current = a;
}

// ------------------------------------------------------------------------------------------ input
const keys = new Set();
let started = false, locked = false, mapOpen = false;
addEventListener('keydown', (e) => {
  if (!started) return;
  if (e.target && e.target.tagName === 'INPUT') return;
  keys.add(e.code);
  sfx.init();
  if (e.code === 'KeyM') toggleMap();
  if (e.code === 'KeyN') { timeOfDay = isNight() ? 10.5 : 21.5; updateTime(0, true); toast(isNight() ? 'Night' : 'Day'); }
  if (e.code === 'KeyQ') { qi = (qi + 1) % 3; applyQuality(); toast(`${QUALITY[qi].name} graphics`); }
  if (e.code === 'KeyE') interact();
  if (e.code === 'KeyP') toggleMpPanel();
  if (e.code === 'KeyH') {
    const p = state.mode === 'drive' ? drive.obj.position : player.position;
    sfx.horn({ x: p.x, y: 1, z: p.z }, 0.6); if (mp) mp.horn();
  }
  if (e.code === 'Space') e.preventDefault();
});
addEventListener('keyup', (e) => keys.delete(e.code));
addEventListener('blur', () => keys.clear());
canvas.addEventListener('click', () => { if (started && !locked && !mapOpen) canvas.requestPointerLock(); });
document.addEventListener('pointerlockchange', () => { locked = document.pointerLockElement === canvas; });
addEventListener('mousemove', (e) => {
  if (!locked) return;
  cam.yaw -= e.movementX * 0.0022;
  cam.pitch = clamp(cam.pitch + e.movementY * 0.0022, -0.35, 1.25);
  cam.lastMouse = performance.now();
});
addEventListener('wheel', (e) => { if (started) cam.dist = clamp(cam.dist * (1 + Math.sign(e.deltaY) * 0.1), 1.6, 14); }, { passive: true });
let toastT = 0;
function toast(msg) { const t = $('toast'); t.textContent = msg; t.style.opacity = 1; toastT = performance.now() + 1800; }

// ------------------------------------------------------------------------------------------ player state
const state = { pos: new THREE.Vector3(), vel: new THREE.Vector3(), vy: 0, grounded: true, heading: Math.PI, mode: 'foot', speed: 0, visY: 0.15 };
const cam = { yaw: 0, pitch: 0.28, dist: 4.6, lastMouse: 0, smoothDist: 4.6 };
const tmpV = new THREE.Vector3();

function updateFoot(dt) {
  const f = (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0);
  const s = (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0) - (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0);
  const run = keys.has('ShiftLeft') || keys.has('ShiftRight');
  const fwd = new THREE.Vector3(-Math.sin(cam.yaw), 0, -Math.cos(cam.yaw));
  const right = new THREE.Vector3(Math.cos(cam.yaw), 0, -Math.sin(cam.yaw));
  const dir = fwd.multiplyScalar(f).add(right.multiplyScalar(s));
  const moving = dir.lengthSq() > 0.01;
  const target = moving ? (run ? 5.4 : 1.55) : 0;
  if (moving) dir.normalize();
  const accel = state.grounded ? 10 : 2.5;
  state.vel.x = lerp(state.vel.x, dir.x * target, clamp(accel * dt, 0, 1));
  state.vel.z = lerp(state.vel.z, dir.z * target, clamp(accel * dt, 0, 1));
  if (keys.has('Space') && state.grounded) { state.vy = 5.0; state.grounded = false; play('jump', 0.12); }
  state.vy -= 15 * dt;
  state.pos.x += state.vel.x * dt; state.pos.z += state.vel.z * dt; state.pos.y += state.vy * dt;
  resolveCircle(state.pos, 0.35, nearby(state.pos.x, state.pos.z, 3, tmpList));
  resolveTrafficFoot(state.pos, 0.35);
  if (mp) for (const ob of mp.obstacles()) {
    if (ob.kind === 'car') {
      const [cl, cw] = ob.dims, fx = Math.cos(ob.h), fz = -Math.sin(ob.h), sx = Math.sin(ob.h), sz = Math.cos(ob.h);
      const dx = state.pos.x - ob.x, dz = state.pos.z - ob.z, lx = dx * fx + dz * fz, lz = dx * sx + dz * sz;
      let ex = lx - clamp(lx, -cl / 2, cl / 2), ez = lz - clamp(lz, -cw / 2, cw / 2); const d = Math.hypot(ex, ez);
      if (d < 0.35 && d > 1e-6) { ex /= d; ez /= d; state.pos.x += (ex * fx + ez * sx) * (0.35 - d); state.pos.z += (ex * fz + ez * sz) * (0.35 - d); }
    } else {
      const dx = state.pos.x - ob.x, dz = state.pos.z - ob.z, d = Math.hypot(dx, dz);
      if (d < 0.7 && d > 1e-6) { state.pos.x += dx / d * (0.7 - d); state.pos.z += dz / d * (0.7 - d); }
    }
  }
  const gy = groundAt(state.pos.x, state.pos.z);
  const wasAir = !state.grounded;
  if (state.pos.y <= gy) { state.pos.y = gy; state.vy = 0; state.grounded = true; if (wasAir) sfx.footstep(surfaceAt(state.pos.x, state.pos.z), 1.6); }
  state.speed = Math.hypot(state.vel.x, state.vel.z);
  if (state.grounded && state.speed > 0.3) {
    state.stepAcc = (state.stepAcc || 0) + state.speed * dt;
    const stride = state.speed > 3 ? 1.55 : 0.72;
    if (state.stepAcc > stride) { state.stepAcc -= stride; sfx.footstep(surfaceAt(state.pos.x, state.pos.z), state.speed > 3 ? 1.25 : 0.9); }
  } else state.stepAcc = 0.5;
  if (moving) state.heading = state.heading + wrapAngle(Math.atan2(dir.x, dir.z) - state.heading) * clamp(10 * dt, 0, 1);
  // animation
  if (!state.grounded) play('jump', 0.15);
  else if (state.speed > 3.0) { play('run', 0.25); actions.run && (actions.run.timeScale = state.speed / 4.6); }
  else if (state.speed > 0.25) { play('walk', 0.25); actions.walk && (actions.walk.timeScale = Math.max(0.6, state.speed / 1.45)); }
  else play('idle', 0.35);
  state.visY = lerp(state.visY, state.pos.y, state.grounded ? clamp(18 * dt, 0, 1) : 1);
  player.position.set(state.pos.x, state.visY, state.pos.z);
  player.rotation.y = state.heading;
}

// ------------------------------------------------------------------------------------------ driving
let carProto = null;
const drive = { obj: null, v: 0, h: 0, steer: 0, collider: null, from: null };
const freeCars = []; // cars the player has left somewhere: {obj, collider, h}
function makeCarObject(md, color) {
  const g = new THREE.Group();
  for (const p of md.hi) {
    const mat = p.mat.name === 'car_paint' ? p.mat.clone() : p.mat;
    if (p.mat.name === 'car_paint') mat.color.copy(color);
    const m = new THREE.Mesh(p.geo, mat); m.applyMatrix4(p.m); m.castShadow = true; m.receiveShadow = true; g.add(m);
  }
  return g;
}
function nearestTrafficCar(maxD) {
  let best = null, bd = maxD;
  for (const t of traffic) {
    if (!t.active) continue;
    const [cl, cw] = CAR_MODELS[t.model].dims, fx = Math.cos(t.h), fz = -Math.sin(t.h);
    const dx = state.pos.x - t.x, dz = state.pos.z - t.z;
    const lx = dx * fx + dz * fz, lz = dx * Math.sin(t.h) + dz * Math.cos(t.h);
    const d = Math.hypot(Math.max(0, Math.abs(lx) - cl / 2), Math.max(0, Math.abs(lz) - cw / 2));
    if (d < bd) { bd = d; best = t; }
  }
  return best;
}
// a drivable white Alto parked on the road right next to where you start
function spawnShowcaseAlto() {
  const md = CAR_MODELS[0];
  let x, z, h;
  if (OSM()) {
    const r = nearestRoad(state.pos.x, state.pos.z, 200, (sg) => ['residential', 'service', 'tertiary', 'unclassified', 'living_street'].includes(sg.cls));
    if (!r) return;
    const off = r.seg.w / 2 - 1.0;
    x = r.px + Math.sin(r.dir) * off; z = r.pz + Math.cos(r.dir) * off; h = r.dir;
  } else { x = state.pos.x - 5.5; z = state.pos.z + 2; h = Math.PI / 2; }
  const ci = 0;
  const obj = makeCarObject(md, md.colors[ci]);
  obj.position.set(x, groundAt(x, z), z); obj.rotation.y = h; scene.add(obj);
  const fc = { obj, h, model: md, colorIdx: ci };
  fc.collider = addOBB(x, z, h, md.dims[0] / 2 + 0.05, md.dims[1] / 2 + 0.05, 1.5, { free: fc });
  freeCars.push(fc);
}
function stealCar(t) {
  // carjack: the driver is pulled out (and is not pleased), you take the wheel
  const md = CAR_MODELS[t.model];
  let ci = md.colors.findIndex((c) => c.equals(t.color)); if (ci < 0) ci = 0;
  const pos = { x: t.x, y: 1.2, z: t.z };
  t.active = false;
  drive.obj = makeCarObject(md, md.colors[ci]); drive.obj.position.set(t.x, 0, t.z);
  drive.h = t.h; drive.model = md; drive.colorIdx = ci; drive.collider = null; drive.parkedIdx = -1; scene.add(drive.obj);
  drive.v = 0; drive.steer = 0;
  state.mode = 'drive'; player.visible = false;
  $('speedo').style.display = 'block';
  cam.dist = 7.5; cam.pitch = 0.22;
  sfx.horn(pos, 0.4);
  setTimeout(() => sfx.shout(pos), 350);
  toast(`You stole a ${md.label}! E to get out`);
}
const ride = { id: null };
function enterAsPassenger(ob) {
  ride.id = ob.id; state.mode = 'passenger'; player.visible = false;
  cam.dist = 7.5; cam.pitch = 0.22;
  toast(`Riding with ${ob.name} — E to get out`);
}
function exitPassenger() {
  const r = mp && mp.remotes.get(ride.id);
  const x = r ? r.x : state.pos.x, z = r ? r.z : state.pos.z, h = r ? r.h : 0;
  const off = 2.0, rx = Math.sin(h), rz = Math.cos(h);
  state.pos.set(x + rx * off, groundAt(x + rx * off, z + rz * off), z + rz * off);
  resolveCircle(state.pos, 0.35, nearby(state.pos.x, state.pos.z, 5, tmpList));
  state.vel.set(0, 0, 0); state.heading = h;
  ride.id = null; state.mode = 'foot'; player.visible = true;
  cam.dist = 4.6; cam.pitch = 0.28;
}
function updatePassenger(dt) {
  const r = mp && mp.remotes.get(ride.id);
  if (!r || !r.car) { toast('The driver got out'); exitPassenger(); return; }
  state.pos.set(r.x, groundAt(r.x, r.z), r.z);
  player.position.copy(state.pos);
  state.speed = 0;
}
function interact() {
  if (state.mode === 'drive') return exitCar();
  if (state.mode === 'passenger') return exitPassenger();
  // a friend's car in multiplayer: hop in as a passenger
  if (mp) for (const ob of mp.obstacles()) {
    if (ob.kind !== 'car') continue;
    if (Math.hypot(ob.x - state.pos.x, ob.z - state.pos.z) < ob.dims[0] / 2 + 2.2) { enterAsPassenger(ob); return; }
  }
  // nearest parked / free car within 3.2 m
  let best = null, bd = 3.2;
  for (const c of nearby(state.pos.x, state.pos.z, 5, tmpList)) {
    if (!c.tag || c.tag.car === undefined && !c.tag.free) continue;
    const cx = (c.x0 + c.x1) / 2, cz = (c.z0 + c.z1) / 2;
    const d = Math.hypot(state.pos.x - cx, state.pos.z - cz) - 1.2;
    if (d < bd) { bd = d; best = c; }
  }
  if (!best) {
    const t = nearestTrafficCar(2.2);
    if (t) stealCar(t);
    return;
  }
  if (best.tag.free) {
    const fc = best.tag.free;
    drive.obj = fc.obj; drive.h = fc.h; drive.model = fc.model; drive.colorIdx = fc.colorIdx || 0; drive.collider = best; best.off = true;
    freeCars.splice(freeCars.indexOf(fc), 1);
  } else {
    const i = best.tag.car; const [x, y, r] = DATA.cars[i];
    const ref = parkedIndex.get(i), md = CAR_MODELS[modelFor(i)];
    best.off = true; setLod(i, false); nearTimer = 0;   // hides both LOD and near-pool copies
    const ci = ref.bucket.items[ref.i].colorIdx;
    drive.obj = makeCarObject(md, md.colors[ci]); drive.obj.position.set(x, 0, -y); drive.h = r; drive.model = md; drive.colorIdx = ci; drive.parkedIdx = i; scene.add(drive.obj);
    drive.collider = null;
    toast(`${md.label} · ${md.colorNames[ci] || ''}`);
  }
  drive.v = 0; drive.steer = 0;
  state.mode = 'drive'; player.visible = false;
  $('speedo').style.display = 'block';
  cam.dist = 7.5; cam.pitch = 0.22;
  if (best.tag.free) toast('Driving — E to get out');
}
function exitCar() {
  if (Math.abs(drive.v) > 4) { toast('Slow down to get out'); return; }
  const o = drive.obj;
  const fx = Math.cos(drive.h), fz = -Math.sin(drive.h);
  const rx = -fz, rz = fx; // right of car
  const [cl, cw] = drive.model.dims, off = cw / 2 + 0.6;
  state.pos.set(o.position.x - rx * off, groundAt(o.position.x - rx * off, o.position.z - rz * off), o.position.z - rz * off);
  resolveCircle(state.pos, 0.35, nearby(state.pos.x, state.pos.z, 4, tmpList));
  state.vel.set(0, 0, 0); state.heading = drive.h + Math.PI / 2;
  const fc = { obj: o, h: drive.h, model: drive.model, colorIdx: drive.colorIdx };
  fc.collider = addOBB(o.position.x, o.position.z, drive.h, cl / 2 + 0.05, cw / 2 + 0.05, 1.5, { free: fc });
  freeCars.push(fc);
  drive.obj = null; state.mode = 'foot'; player.visible = true;
  sfx.setEngine(false, 800, 0);
  $('speedo').style.display = 'none';
  cam.dist = 4.6; cam.pitch = 0.28;
}
function carCrash(t, closing) {
  const now = performance.now();
  if (now - (t.lastShout || 0) < 4000) return;
  t.lastShout = now;
  window.__crashCount = (window.__crashCount || 0) + 1;
  const pos = { x: t.x, y: 1.2, z: t.z };
  sfx.crash(closing / 14, pos);
  setTimeout(() => sfx.horn(pos, 0.5 + Math.random() * 0.6), 250);
  setTimeout(() => { if (sfx.shout(pos) && (window.__shoutCount = (window.__shoutCount || 0) + 1)) toast('🤬 The other driver is not happy'); }, 700);
}
function updateDrive(dt) {
  const thr = (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0);
  const st = (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0) - (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0);
  const boost = keys.has('ShiftLeft') || keys.has('ShiftRight');
  const vmax = boost ? 46 : 28;
  let v = drive.v;
  if (thr > 0) v += (v < 0 ? 14 : (boost ? 11 : 7) * (1 - Math.max(0, v) / vmax)) * dt;
  else if (thr < 0) v -= (v > 0 ? 14 : 4 * (1 - Math.max(0, -v) / 9)) * dt;
  else v -= Math.sign(v) * Math.min(Math.abs(v), (1.5 + Math.abs(v) * 0.05) * dt);
  if (keys.has('Space')) v -= Math.sign(v) * Math.min(Math.abs(v), 22 * dt);
  drive.v = v;
  const maxSteer = 0.55 / (1 + Math.abs(v) / 18);
  drive.steer = lerp(drive.steer, st * maxSteer, clamp(6 * dt, 0, 1));
  drive.h += (v / (drive.model.dims[0] * 0.69)) * Math.tan(drive.steer) * dt;   // wheelbase ~ 69% of length
  const o = drive.obj;
  const fx = Math.cos(drive.h), fz = -Math.sin(drive.h);
  o.position.x += fx * v * dt; o.position.z += fz * v * dt;
  // collision: three circles along the body
  // exact body-rectangle collisions (no invisible bubble around cars)
  const [cl, cw] = drive.model.dims, hl = cl / 2, hw = cw / 2;
  const vx = fx * v, vz = fz * v;
  let impact = 0, impactPos = null;
  for (let it = 0; it < 3; it++) {
    let any = false;
    for (const c of nearby(o.position.x, o.position.z, cl, tmpList)) {
      if (c === drive.collider || c.top < 0.3) continue;
      const r = satRect(o.position.x, o.position.z, drive.h, hl, hw, c.cx, c.cz, c.h, c.hl, c.hw);
      if (!r) continue;
      o.position.x += r.nx * r.depth; o.position.z += r.nz * r.depth; any = true;
      const vn = vx * r.nx + vz * r.nz;
      if (-vn > impact) { impact = -vn; impactPos = { x: o.position.x - r.nx * hw, y: 0.8, z: o.position.z - r.nz * hw }; }
    }
    if (!any) break;
  }
  for (const t of traffic) {
    if (!t.active || Math.abs(t.x - o.position.x) > 8 || Math.abs(t.z - o.position.z) > 8) continue;
    const [tl, tw] = trafficDims(t);
    const r = satRect(o.position.x, o.position.z, drive.h, hl, hw, t.x, t.z, t.h, tl / 2, tw / 2);
    if (!r) continue;
    o.position.x += r.nx * r.depth; o.position.z += r.nz * r.depth;
    const tvx = Math.cos(t.h) * t.speed, tvz = -Math.sin(t.h) * t.speed;
    const closing = -((vx - tvx) * r.nx + (vz - tvz) * r.nz);
    if (closing > 0.5) { t.speed = 0; t.stunned = 3.0; }
    if (closing > 1.8) carCrash(t, closing);
    if (closing > impact) impact = closing;
  }
  if (mp) for (const ob of mp.obstacles()) {
    if (Math.abs(ob.x - o.position.x) > 8 || Math.abs(ob.z - o.position.z) > 8) continue;
    const r = ob.kind === 'car' ? satRect(o.position.x, o.position.z, drive.h, hl, hw, ob.x, ob.z, ob.h, ob.dims[0] / 2, ob.dims[1] / 2)
                                : satRect(o.position.x, o.position.z, drive.h, hl, hw, ob.x, ob.z, 0, 0.3, 0.3);
    if (!r) continue;
    o.position.x += r.nx * r.depth; o.position.z += r.nz * r.depth;
    const closing = -(vx * r.nx + vz * r.nz);
    if (closing > impact) { impact = closing; impactPos = { x: ob.x, y: 0.9, z: ob.z }; }
  }
  if (impact > 0.3) {
    drive.v *= impact > 8 ? 0.25 : impact > 3 ? 0.5 : 0.8;
    if (impact > 3 && impactPos && performance.now() - (drive.lastCrash || 0) > 350) { drive.lastCrash = performance.now(); sfx.crash(impact / 16, impactPos); }
  }
  // engine: simple 5-speed box
  const gears = [0, 7, 13, 20, 28, 50], av = Math.abs(v);
  let gi = 0; while (gi < 4 && av > gears[gi + 1]) gi++;
  // revs follow road speed through the gearbox; on throttle they lead a little, on lift-off they sag
  const target = 820 + clamp((av - gears[gi]) / (gears[gi + 1] - gears[gi]), 0, 1) * 4300 * (gi === 0 ? 0.9 : 0.75) + (thr > 0 ? 350 : 0);
  drive.rpm = lerp(drive.rpm || 820, target, clamp(dt * (target > (drive.rpm || 0) ? 4 : 2.5), 0, 1));
  drive.load = lerp(drive.load || 0, thr !== 0 ? 1 : 0.05, clamp(dt * 6, 0, 1));
  sfx.setEngine(true, drive.rpm, drive.load, av);
  o.position.y = lerp(o.position.y, groundAt(o.position.x, o.position.z), clamp(12 * dt, 0, 1));
  o.rotation.set(0, drive.h, 0);
  // body roll / pitch for weight transfer
  o.rotation.z = clamp(-drive.v * drive.steer * 0.012, -0.06, 0.06);
  state.pos.set(o.position.x, 0, o.position.z);
  state.speed = Math.abs(drive.v);
  $('kmh').textContent = Math.round(Math.abs(drive.v) * 3.6);
}

// ------------------------------------------------------------------------------------------ traffic
const traffic = [];
let trafficMeshes = [];
const N_TRAFFIC = 110;
const LANE = (cw) => (cw > 20 ? [3.9, 10.6] : [2.6]);
function setupTraffic() {
  // one instanced set per car model; car i always uses model i % n
  const trafficModel = (i) => modelFor(100000 + i);
  const per = CAR_MODELS.map((_, mi) => Array.from({ length: N_TRAFFIC }, (_, i) => trafficModel(i)).filter((m) => m === mi).length || 1);
  trafficMeshes = CAR_MODELS.map((md, mi) => md.hi.map((p) => {
    const im = new THREE.InstancedMesh(p.geo, p.mat, per[mi]);
    im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    im.castShadow = true; im.receiveShadow = true; im.frustumCulled = false;
    scene.add(im); im.userData.m = p.m; return im;
  }));
  for (let i = 0; i < N_TRAFFIC; i++) {
    const mi = trafficModel(i), md = CAR_MODELS[mi];
    traffic.push({ active: false, x: 0, z: 0, h: 0, model: mi, color: md.colors[pickColor(md, 100000 + i)] });
  }
  trafficLod = CAR_MODELS.map((md, mi) => {
    const im = new THREE.InstancedMesh(md.lod[0].geo, lodMaterial, per[mi]);
    im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); im.frustumCulled = false; im.castShadow = false; im.receiveShadow = true;
    im.setColorAt(0, new THREE.Color()); scene.add(im); return im;
  });
  for (const set of trafficMeshes) for (const im of set) if (im.material.name === 'car_paint') im.setColorAt(0, new THREE.Color());
  // drivers (head + torso) so every moving car visibly has someone at the (right-hand) wheel
  const head = new THREE.SphereGeometry(0.105, 12, 10), torso = new THREE.BoxGeometry(0.26, 0.42, 0.42);
  drivers = [
    new THREE.InstancedMesh(head, new THREE.MeshStandardMaterial({ color: 0x8a5a3c, roughness: 0.6 }), N_TRAFFIC),
    new THREE.InstancedMesh(torso, new THREE.MeshStandardMaterial({ color: 0x3a4a5e, roughness: 0.9 }), N_TRAFFIC),
  ];
  for (const d of drivers) { d.instanceMatrix.setUsage(THREE.DynamicDrawUsage); d.frustumCulled = false; scene.add(d); }
}
let drivers = [], trafficLod = [];
const TRAFFIC_HI_R = 70;
function signalState(axis, t) {
  // 44 s cycle: x-axis green 0-18, yellow 18-21, all-red 21-22; z-axis green 22-40, yellow 40-43, all-red 43-44
  const c = t % 44;
  if (axis === 'x') return c < 18 ? 'g' : c < 21 ? 'y' : 'r';
  return c >= 22 && c < 40 ? 'g' : c >= 40 && c < 43 ? 'y' : 'r';
}
const signalized = (k, cw) => W[k] > 20 || cw > 20;
function spawnCar(t, near) {
  for (let tries = 0; tries < 20; tries++) {
    const axis = Math.random() < 0.5 ? 'x' : 'z';
    const ang = Math.random() * Math.PI * 2, rad = near ? 60 + Math.random() * 240 : 200 + Math.random() * 220;
    const px = state.pos.x + Math.cos(ang) * rad, pz = state.pos.z + Math.sin(ang) * rad;
    // lateral coordinate snaps to nearest road line (in three coords, lines are the same array for both axes)
    const lat = axis === 'x' ? pz : px;
    const li = clamp(Math.round((lat + HALF) / 125), 0, 40);
    const c = L[li], cw = W[li];
    const dir = Math.random() < 0.5 ? 1 : -1;
    let pos = axis === 'x' ? px : pz;
    pos = clamp(pos, -HALF + 20, HALF - 20);
    // avoid starting inside an intersection
    const k = clamp(Math.round((pos + HALF) / 125), 0, 40);
    if (Math.abs(pos - L[k]) < W[k] / 2 + 8) pos = L[k] + (W[k] / 2 + 10) * (Math.random() < 0.5 ? 1 : -1);
    const lanes = LANE(cw);
    const lane = lanes[Math.floor(Math.random() * lanes.length)];
    Object.assign(t, { active: true, axis, c, cw, dir, pos, lane, speed: 0, vmax: (cw > 20 ? 13 : 9) + Math.random() * 3, mode: 'drive', turn: null, decided: -1 });
    placeCar(t);
    if (traffic.some((o) => o !== t && o.active && Math.hypot(o.x - t.x, o.z - t.z) < 9)) { t.active = false; continue; }
    return;
  }
}
function lanePoint(axis, c, dir, lane, pos) {
  // right-hand traffic: right = (-dz, dx) for travel dir d
  const dx = axis === 'x' ? dir : 0, dz = axis === 'z' ? dir : 0;
  const rx = -dz, rz = dx;
  const bx = axis === 'x' ? pos : c, bz = axis === 'z' ? pos : c;
  return [bx + rx * lane, bz + rz * lane];
}
function placeCar(t) {
  if (t.mode === 'drive') {
    [t.x, t.z] = lanePoint(t.axis, t.c, t.dir, t.lane, t.pos);
    const dx = t.axis === 'x' ? t.dir : 0, dz = t.axis === 'z' ? t.dir : 0;
    t.h = Math.atan2(-dz, dx); // car forward is +x local; rotation.y = h gives forward (cos h, -sin h)
  }
}
function nextCrossing(t) {
  // index of next road line ahead along the travel axis
  if (t.dir > 0) { for (let k = 0; k <= 40; k++) if (L[k] > t.pos + 0.01) return k; }
  else { for (let k = 40; k >= 0; k--) if (L[k] < t.pos - 0.01) return k; }
  return -1;
}
// ---- real road network
const G = { nodes: [], edges: [], out: [], deg: [] };
function prepareGraph() {
  G.nodes = DATA.graph.nodes; G.out = G.nodes.map(() => []); G.deg = G.nodes.map(() => 0);
  G.edges = DATA.graph.edges.map((e, i) => {
    const cum = [0];
    for (let k = 1; k < e.pts.length; k++) cum.push(cum[k - 1] + Math.hypot(e.pts[k][0] - e.pts[k - 1][0], e.pts[k][1] - e.pts[k - 1][1]));
    const E = { ...e, cum, len: cum[cum.length - 1], mid: e.pts[Math.floor(e.pts.length / 2)] };
    G.out[e.a].push({ e: i, dir: 1 }); G.deg[e.a]++; G.deg[e.b]++;
    if (!e.oneway) G.out[e.b].push({ e: i, dir: -1 });
    return E;
  });
}
function edgePoint(ei, dir, s, lane) {
  const E = G.edges[ei], d = clamp(dir > 0 ? s : E.len - s, 0, E.len);
  let i = 0; while (i < E.cum.length - 2 && E.cum[i + 1] < d) i++;
  const a = E.pts[i], b = E.pts[i + 1], seg = (E.cum[i + 1] - E.cum[i]) || 1e-6, u = (d - E.cum[i]) / seg;
  let tx = (b[0] - a[0]) / seg, tz = (b[1] - a[1]) / seg; if (dir < 0) { tx = -tx; tz = -tz; }
  const off = E.oneway ? E.w / 2 - (lane + 0.5) * E.w / Math.max(1, E.lanes) : E.w / 4;   // keep LEFT (India)
  return [a[0] + (b[0] - a[0]) * u + tz * off, a[1] + (b[1] - a[1]) * u - tx * off, tx, tz];
}
function placeGraphCar(t) { const [x, z, tx, tz] = edgePoint(t.e, t.dir, t.s, t.lane); t.x = x; t.z = z; t.h = Math.atan2(-tz, tx); }
function spawnGraphCar(t, near) {
  const P = state.pos, lo = near ? 40 : 220, hi = near ? 330 : 430;
  for (let tries = 0; tries < 40; tries++) {
    const ei = Math.floor(Math.random() * G.edges.length), E = G.edges[ei];
    if (E.len < 18 || !E.speed) continue;
    const d = Math.hypot(E.mid[0] - P.x, E.mid[1] - P.z);
    if (d < lo || d > hi) continue;
    const dir = E.oneway ? 1 : (Math.random() < 0.5 ? 1 : -1);
    Object.assign(t, { active: true, mode: 'drive', e: ei, dir, s: 4 + Math.random() * (E.len - 8), lane: E.oneway ? (Math.random() < 0.6 ? 0 : Math.floor(Math.random() * E.lanes)) : 0,
      speed: 0, vmax: E.speed * (0.8 + Math.random() * 0.3), turn: null });
    placeGraphCar(t);
    if (traffic.some((o) => o !== t && o.active && Math.hypot(o.x - t.x, o.z - t.z) < 9)) { t.active = false; continue; }
    return;
  }
}
function followTarget(t, target, P) {
  const fx = Math.cos(t.h), fz = -Math.sin(t.h);
  for (const o of traffic) {
    if (o === t || !o.active) continue;
    const dx = o.x - t.x, dz = o.z - t.z, ahead = dx * fx + dz * fz, side = Math.abs(-dx * fz + dz * fx);
    if (ahead > 0 && ahead < 30 && side < 1.8) target = Math.min(target, Math.max(0, (ahead - 7) * 0.9));
  }
  const dx = P.x - t.x, dz = P.z - t.z, ahead = dx * fx + dz * fz, side = Math.abs(-dx * fz + dz * fx);
  if (ahead > 0 && ahead < 16 && side < 2.2) target = Math.min(target, Math.max(0, (ahead - 5) * 0.8));
  return target;
}
function updateGraphCar(t, dt, P) {
  const E = G.edges[t.e];
  const endNode = t.dir > 0 ? E.b : E.a;
  let target = t.vmax;
  if (E.len - t.s < 18 && G.deg[endNode] >= 3) target = Math.min(target, 6);
  target = followTarget(t, target, P);
  t.speed += clamp(target - t.speed, -9 * dt, 2.6 * dt); t.speed = Math.max(0, t.speed);
  t.s += t.speed * dt;
  const turnLen = Math.min(6, E.len * 0.3);
  if (t.s < E.len - turnLen) { placeGraphCar(t); return; }
  // choose the next road at the junction (avoid U-turns unless it's a dead end)
  let opts = G.out[endNode].filter((o) => !(o.e === t.e && o.dir === -t.dir) && G.edges[o.e].speed);
  if (!opts.length) opts = G.out[endNode].filter((o) => G.edges[o.e].speed);
  if (!opts.length) { t.active = false; return; }
  const wsum = opts.reduce((a, o) => a + G.edges[o.e].speed, 0);
  let r = Math.random() * wsum, pick = opts[0];
  for (const o of opts) { r -= G.edges[o.e].speed; if (r <= 0) { pick = o; break; } }
  const NE = G.edges[pick.e], lane = NE.oneway ? (Math.random() < 0.6 ? 0 : Math.floor(Math.random() * NE.lanes)) : 0;
  const s1 = Math.min(6, NE.len * 0.3);
  const p0 = edgePoint(t.e, t.dir, t.s, t.lane), p2 = edgePoint(pick.e, pick.dir, s1, lane), node = G.nodes[endNode];
  const p1 = [(node[0] * 2 + p0[0] + p2[0]) / 4, (node[1] * 2 + p0[1] + p2[1]) / 4];
  const len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + Math.hypot(p2[0] - p1[0], p2[1] - p1[1]);
  t.mode = 'turn';
  t.turn = { p0, p1, p2, t: 0, len: Math.max(len * 0.9, 1), next: { e: pick.e, dir: pick.dir, s: s1, lane, vmax: NE.speed * (0.8 + Math.random() * 0.3) } };
}
function updateTraffic(dt, now) {
  const P = state.pos;
  for (const t of traffic) {
    if (!t.active) { if (Math.random() < 0.08) (OSM() ? spawnGraphCar : spawnCar)(t, !trafficStarted); continue; }
    if (Math.hypot(t.x - P.x, t.z - P.z) > 480) { t.active = false; continue; }
    if (t.stunned > 0) { t.stunned -= dt; t.speed = 0; continue; }   // just got hit: stays put, driver shouting
    if (t.mode === 'turn') {
      const tr = t.turn;
      if (OSM()) t.speed = followTarget(t, t.speed, P);
      tr.t += (t.speed * dt) / tr.len;
      t.speed = lerp(t.speed, Math.min(t.vmax, 7), clamp(dt, 0, 1));
      if (tr.t >= 1) {
        if (tr.next) { Object.assign(t, tr.next, { mode: 'drive', turn: null }); placeGraphCar(t); }
        else { Object.assign(t, { mode: 'drive', axis: tr.axis, c: tr.c, cw: tr.cw, dir: tr.dir, lane: tr.lane, pos: tr.pos, turn: null, decided: -1 }); placeCar(t); }
      } else {
        const u = tr.t, a = (1 - u) * (1 - u), b = 2 * (1 - u) * u, c = u * u;
        t.x = a * tr.p0[0] + b * tr.p1[0] + c * tr.p2[0];
        t.z = a * tr.p0[1] + b * tr.p1[1] + c * tr.p2[1];
        const tx = 2 * (1 - u) * (tr.p1[0] - tr.p0[0]) + 2 * u * (tr.p2[0] - tr.p1[0]);
        const tz = 2 * (1 - u) * (tr.p1[1] - tr.p0[1]) + 2 * u * (tr.p2[1] - tr.p1[1]);
        t.h = Math.atan2(-tz, tx);
      }
      continue;
    }
    if (OSM()) { updateGraphCar(t, dt, P); continue; }
    const k = nextCrossing(t);
    let target = t.vmax;
    if (k >= 0) {
      const entry = L[k] - t.dir * (W[k] / 2 + 0.5);
      const distEntry = (entry - t.pos) * t.dir;
      // decide what to do at this intersection
      if (t.decided !== k) {
        t.decided = k;
        const opts = [];
        const edge = k === 0 || k === 40;
        if (!edge) opts.push('s', 's', 's');
        // turning onto the crossing road: new axis, travel direction along new axis must stay in bounds
        const other = t.axis === 'x' ? 'z' : 'x';
        for (const nd of [1, -1]) {
          if ((t.c >= HALF - 1 && nd > 0) || (t.c <= -HALF + 1 && nd < 0)) continue;
          // right turn if new dir is to the right of current
          const dx = t.axis === 'x' ? t.dir : 0, dz = t.axis === 'z' ? t.dir : 0;
          const nx = other === 'x' ? nd : 0, nz = other === 'z' ? nd : 0;
          const cross = dx * nz - dz * nx; // >0 => right turn in this handedness
          opts.push({ nd, right: cross > 0 });
        }
        t.plan = opts.length ? opts[Math.floor(Math.random() * opts.length)] : 's';
      }
      // traffic signal
      const stopAt = entry - t.dir * 4.5; // before the crosswalk
      const dStop = (stopAt - t.pos) * t.dir;
      if (signalized(k, t.cw)) {
        const sstate = signalState(t.axis, now);
        if (sstate !== 'g' && dStop > -0.5 && !(sstate === 'y' && dStop < 8)) target = Math.min(target, Math.max(0, Math.sqrt(Math.max(0, 2 * 4 * (dStop - 0.5)))));
      }
      if (t.plan !== 's' && distEntry < 18) target = Math.min(target, 7);
      if (distEntry <= 0 && t.plan !== 's') {
        // start the turn arc
        const p = t.plan, other = t.axis === 'x' ? 'z' : 'x';
        const lanes = LANE(W[k]);
        const nlane = p.right ? lanes[lanes.length - 1] : lanes[0];
        const p0 = lanePoint(t.axis, t.c, t.dir, t.lane, t.pos);
        const exitPos = t.c + p.nd * (t.cw / 2 + 0.5);
        const p2 = lanePoint(other, L[k], p.nd, nlane, exitPos);
        // corner: intersection of the two lane lines
        const p1 = t.axis === 'x' ? [p2[0], p0[1]] : [p0[0], p2[1]];
        const len = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + Math.hypot(p2[0] - p1[0], p2[1] - p1[1]);
        t.mode = 'turn';
        t.turn = { p0, p1, p2, t: 0, len: Math.max(len * 0.85, 2), axis: other, c: L[k], cw: W[k], dir: p.nd, lane: nlane, pos: exitPos };
        continue;
      }
    }
    // car ahead in same lane
    for (const o of traffic) {
      if (o === t || !o.active) continue;
      const dx = o.x - t.x, dz = o.z - t.z;
      const fx = Math.cos(t.h), fz = -Math.sin(t.h);
      const ahead = dx * fx + dz * fz, side = Math.abs(-dx * fz + dz * fx);
      if (ahead > 0 && ahead < 30 && side < 1.8) target = Math.min(target, Math.max(0, (ahead - 7) * 0.9));
    }
    // player / player car ahead
    {
      const dx = P.x - t.x, dz = P.z - t.z, fx = Math.cos(t.h), fz = -Math.sin(t.h);
      const ahead = dx * fx + dz * fz, side = Math.abs(-dx * fz + dz * fx);
      if (ahead > 0 && ahead < 16 && side < 2.2) target = Math.min(target, Math.max(0, (ahead - 5) * 0.8));
    }
    t.speed += clamp(target - t.speed, -9 * dt, 2.8 * dt);
    t.speed = Math.max(0, t.speed);
    t.pos += t.dir * t.speed * dt;
    if (Math.abs(t.pos) > HALF - 2) { t.active = false; continue; }
    placeCar(t);
  }
  trafficStarted = true;
  // write instance matrices
  const m4 = new THREE.Matrix4(), D = new THREE.Object3D(), dv = new THREE.Vector3();
  let nearest = null, nd = 1e9;
  const hiN = CAR_MODELS.map(() => 0), loN = CAR_MODELS.map(() => 0), cam = camera.position;
  for (let i = 0; i < traffic.length; i++) {
    const t = traffic[i];
    if (t.active) { D.position.set(t.x, 0, t.z); D.rotation.set(0, t.h, 0); D.scale.setScalar(1); }
    else D.scale.setScalar(0);
    D.updateMatrix();
    const close = t.active && Math.hypot(t.x - cam.x, t.z - cam.z) < TRAFFIC_HI_R;
    if (close) {
      const k = hiN[t.model]++;
      for (const im of trafficMeshes[t.model]) { m4.multiplyMatrices(D.matrix, im.userData.m); im.setMatrixAt(k, m4); if (im.instanceColor) im.setColorAt(k, t.color); }
    } else if (t.active) {
      const k = loN[t.model]++, im = trafficLod[t.model];
      im.setMatrixAt(k, D.matrix); im.setColorAt(k, t.color);
    }
    const drv = CAR_MODELS[t.model].driver;
    if (drv && close) {
      dv.copy(drv).applyMatrix4(D.matrix);
      m4.makeTranslation(dv.x, dv.y + 0.48, dv.z); drivers[0].setMatrixAt(i, m4);
      m4.makeRotationY(t.h).setPosition(dv.x, dv.y + 0.12, dv.z); drivers[1].setMatrixAt(i, m4);
    } else { drivers[0].setMatrixAt(i, ZERO); drivers[1].setMatrixAt(i, ZERO); }
    if (t.active) { const d = Math.hypot(t.x - P.x, t.z - P.z); if (d < nd) { nd = d; nearest = t; } }
  }
  trafficMeshes.forEach((set, mi) => { for (const im of set) { im.count = hiN[mi]; im.visible = hiN[mi] > 0; im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true; } });
  trafficLod.forEach((im, mi) => { im.count = loN[mi]; im.visible = loN[mi] > 0; im.instanceMatrix.needsUpdate = true; im.instanceColor.needsUpdate = true; });
  for (const d of drivers) d.instanceMatrix.needsUpdate = true;
  sfx.setTraffic(nearest && nd < 60 ? { x: nearest.x, z: nearest.z } : null, nearest ? nearest.speed : 0);
}
let trafficStarted = false;

let lastSignal = '';
function updateSignals(now) {
  const sx = signalState('x', now), sz = signalState('z', now);
  const key = sx + sz;
  if (key === lastSignal) return;
  lastSignal = key;
  const on = { signal_red: new THREE.Color(4, 0.25, 0.15), signal_yellow: new THREE.Color(4, 2.4, 0.2), signal_green: new THREE.Color(0.2, 4, 1.6) };
  const off = new THREE.Color(0.07, 0.07, 0.07);
  const map = { r: 'signal_red', y: 'signal_yellow', g: 'signal_green' };
  for (const b of signalBuckets) for (const m of b.meshes) {
    const n = m.material.userData.signal; if (!n) continue;
    b.items.forEach((it, i) => {
      // model faces local -X; controls traffic travelling opposite to its facing
      const axis = Math.abs(Math.cos(it.rot)) > 0.5 ? 'x' : 'z';
      const st = axis === 'x' ? sx : sz;
      m.setColorAt(i, map[st] === n ? on[n] : off);
    });
    m.instanceColor.needsUpdate = true;
  }
}

// ------------------------------------------------------------------------------------------ time of day
let timeOfDay = 16.2; // hours
const isNight = () => timeOfDay < 6.3 || timeOfDay > 19.2;
let lastEnvTime = -99;
const sunDir = new THREE.Vector3();
let nightK = 0;
function updateTime(dt, force = false) {
  if (keys.has('BracketRight')) timeOfDay += dt * 2.5;
  if (keys.has('BracketLeft')) timeOfDay -= dt * 2.5;
  timeOfDay = (timeOfDay + dt / 60 + 24) % 24; // 1 game hour per real minute
  const dayAngle = ((timeOfDay - 6) / 24) * Math.PI * 2; // 0 at 6:00 (sunrise)
  const elev = Math.sin(dayAngle) * 62;
  const az = 115 + ((timeOfDay - 6) / 12) * 130;
  const phi = THREE.MathUtils.degToRad(90 - elev), theta = THREE.MathUtils.degToRad(az);
  sunDir.setFromSphericalCoords(1, phi, theta);
  su.sunPosition.value.copy(sunDir);
  nightK = smooth(4, -7, elev);
  const dusk = smooth(-4, 12, elev) * (1 - smooth(12, 30, elev));
  const sunUp = smooth(-2, 6, elev);
  sun.intensity = 3.1 * sunUp + 0.0;
  sun.color.setHSL(0.09 - 0.03 * dusk, 0.45 * dusk + 0.08, 0.6 + 0.35 * (1 - dusk));
  hemi.intensity = lerp(0.85, 0.09, nightK);
  hemi.color.setHSL(0.6, 0.45, lerp(0.75, 0.32, nightK));
  const fogDay = new THREE.Color(0xbfd1e5).lerp(new THREE.Color(0xd9b08c), dusk * 0.6);
  scene.fog.color.copy(fogDay.lerp(new THREE.Color(0x0b1220), nightK));
  scene.fog.density = lerp(0.00042, 0.0007, nightK);
  renderer.toneMappingExposure = lerp(0.78, 1.15, nightK);
  stars.material.opacity = nightK;
  for (const m of emissiveMats) m.emissiveIntensity = (m.name === 'storefront' ? 0.55 : 0.85) * nightK;
  for (const m of glowMats) m.emissiveIntensity = m.userData.glow === 'billboard' ? 0.9 * nightK : m.userData.glow === 'lamp_glow' ? 0.4 + 6 * nightK : m.userData.glow === 'headlight' ? 0.3 + 3 * nightK : 0.6 + 2 * nightK;
  // moonlight keeps silhouettes readable at night
  if (nightK > 0.5) { sunDir.set(-0.4, 0.8, 0.3).normalize(); sun.intensity = 0.25; sun.color.set(0x9db4ff); }
  // environment map for reflections (regenerated when the light changes noticeably)
  if (force || Math.abs(timeOfDay - lastEnvTime) > 0.25) {
    lastEnvTime = timeOfDay;
    envSky.material.uniforms.sunPosition.value.copy(su.sunPosition.value);
    for (const k of ['turbidity', 'rayleigh', 'mieCoefficient', 'mieDirectionalG']) envSky.material.uniforms[k].value = su[k].value;
    const rt = pmrem.fromScene(envScene, 0.02);
    if (envRT) envRT.dispose();
    envRT = rt;
    scene.environment = envRT.texture;
    scene.environmentIntensity = lerp(1.0, 0.12, nightK);
  }
  const h = Math.floor(timeOfDay), mi = Math.floor((timeOfDay - h) * 60);
  $('time').textContent = `${String(h).padStart(2, '0')}:${String(mi).padStart(2, '0')}`;
}

// street-lamp lights near the player at night
const lampLights = [];
for (let i = 0; i < 8; i++) { const l = new THREE.PointLight(0xffd9a0, 0, 34, 2); l.castShadow = false; scene.add(l); lampLights.push(l); }
let lampTimer = 0;
const lampGrid = new Map();
function buildLampGrid() {
  for (const [x, y, r] of DATA.lamps) {
    const lx = x + Math.cos(r) * 2.05, lz = -(y + Math.sin(r) * 2.05);
    const k = Math.floor(lx / 50) * 1000 + Math.floor(lz / 50);
    let a = lampGrid.get(k); if (!a) lampGrid.set(k, a = []); a.push([lx, lz]);
  }
}
function updateLamps(dt) {
  lampTimer -= dt;
  if (lampTimer > 0) return;
  lampTimer = 0.4;
  if (nightK < 0.05) { for (const l of lampLights) l.intensity = 0; return; }
  if (!lampGrid.size) buildLampGrid();
  const p = state.pos, cand = [];
  const cx = Math.floor(p.x / 50), cz = Math.floor(p.z / 50);
  for (let i = cx - 1; i <= cx + 1; i++) for (let j = cz - 1; j <= cz + 1; j++) { const a = lampGrid.get(i * 1000 + j); if (a) for (const q of a) cand.push(q); }
  cand.sort((a, b) => Math.hypot(a[0] - p.x, a[1] - p.z) - Math.hypot(b[0] - p.x, b[1] - p.z));
  lampLights.forEach((l, i) => {
    const q = cand[i];
    if (!q) { l.intensity = 0; return; }
    l.position.set(q[0], 7.9, q[1]);
    l.intensity = 170 * nightK;
  });
}

// ------------------------------------------------------------------------------------------ maps
let mapImage;
const MAP_S = 2000; // px for 5000 m
function buildOsmMap(g, k) {
  const P = (p) => [(p[0] + HALF) * k, (p[1] + HALF) * k];
  const poly = (pts) => { g.beginPath(); pts.forEach((p, i) => { const [x, y] = P(p); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath(); g.fill(); };
  const line = (pts) => { g.beginPath(); pts.forEach((p, i) => { const [x, y] = P(p); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); };
  g.fillStyle = '#a99a7b'; g.fillRect(0, 0, MAP_S, MAP_S);
  const LC = { farmland: '#93a862', grass: '#84ad62', concrete: '#bdb6aa', asphalt: '#8a8a8a', dirt_red: '#b4825f', ground_dry: '#9a9472' };
  for (const [m, pts] of DATA.landuse) { g.fillStyle = LC[m] || '#a0a080'; poly(pts); }
  g.fillStyle = 'rgba(60,40,120,.08)'; for (const [, pts] of DATA.areas) poly(pts);
  g.fillStyle = '#5b8fb8'; for (const pts of DATA.water) poly(pts);
  g.fillStyle = '#7d7671'; for (const pts of DATA.footprints || []) poly(pts);
  g.lineCap = 'round'; g.lineJoin = 'round';
  const RC = { trunk: '#f2c14e', trunk_link: '#f2c14e', primary: '#f7f3ea', secondary: '#f7f3ea', tertiary: '#efefef', water: '#5b8fb8',
    track: '#b58a64', path: '#c49a74', footway: '#d9d2c6', pedestrian: '#d9d2c6', cycleway: '#d9d2c6' };
  const order = ['path', 'footway', 'track', 'service', 'living_street', 'residential', 'unclassified', 'road', 'tertiary', 'secondary', 'primary', 'trunk_link', 'trunk', 'water'];
  const sorted = [...DATA.roads].sort((a, b) => order.indexOf(a[2]) - order.indexOf(b[2]));
  for (const [pts, w, cls] of sorted) { g.strokeStyle = RC[cls] || '#dcdcdc'; g.lineWidth = Math.max(1.3, w * k * 1.6); line(pts); }
  g.strokeStyle = '#444'; g.lineWidth = 2.2; g.setLineDash([6, 4]); for (const pts of DATA.rail) line(pts); g.setLineDash([]);
}
function buildMaps() {
  const c = document.createElement('canvas'); c.width = c.height = MAP_S;
  const g = c.getContext('2d');
  const k = MAP_S / (2 * HALF);
  const X = (bx) => (bx + HALF) * k, Y = (by) => (HALF - by) * k; // Blender coords -> map px (north up = +by)
  if (OSM()) buildOsmMap(g, k);
  else {
  g.fillStyle = '#3a3f45'; g.fillRect(0, 0, MAP_S, MAP_S);
  const fill = { downtown: '#c9c4bb', midtown: '#bdb6aa', residential: '#a9b59a', industrial: '#a8a39a', park: '#6f9a58' };
  for (const [x0, y0, x1, y1, kind] of DATA.districts) { g.fillStyle = fill[kind] || '#999'; g.fillRect(X(x0), Y(y1), (x1 - x0) * k, (y1 - y0) * k); }
  g.fillStyle = '#4f7fa0'; for (const [x0, y0, x1, y1] of DATA.water) g.fillRect(X(x0), Y(y1), (x1 - x0) * k, (y1 - y0) * k);
  for (const [x0, y0, x1, y1, top] of DATA.buildings) {
    const s = clamp(top / 300, 0, 1);
    g.fillStyle = `rgb(${Math.round(120 - 60 * s)},${Math.round(118 - 58 * s)},${Math.round(116 - 50 * s)})`;
    g.fillRect(X(x0), Y(y1), Math.max(1, (x1 - x0) * k), Math.max(1, (y1 - y0) * k));
  }
  }
  mapImage = c;
  // big map canvas
  const bm = $('mapcanvas'), bg = bm.getContext('2d');
  bm.width = bm.height = 1000;
  bm._draw = () => {
    bg.drawImage(mapImage, 0, 0, 1000, 1000);
    bg.font = '600 13px -apple-system, sans-serif'; bg.fillStyle = 'rgba(20,20,20,.75)';
    if (OSM()) {
      bg.textAlign = 'center';
      for (const [name, x, z, type] of DATA.labels) {
        const big = type === 'place', key = big || type === 'station' || /SRM|Tech Park|Zoho|Abode|University|Hospital/i.test(name);
        if (!key) continue;
        bg.font = big ? '700 17px -apple-system, sans-serif' : '600 11px -apple-system, sans-serif';
        bg.lineWidth = 3; bg.strokeStyle = 'rgba(255,255,255,.85)'; bg.fillStyle = big ? '#1c1c1c' : '#3a2a5a';
        bg.strokeText(name, (x + HALF) / 5, (z + HALF) / 5); bg.fillText(name, (x + HALF) / 5, (z + HALF) / 5);
      }
      bg.textAlign = 'left';
    } else for (const [lbl, bx, by] of [['DOWNTOWN', 0, 0], ['CENTRAL PARK', -690, 690], ['INDUSTRIAL', 1900, -1850]]) bg.fillText(lbl, (bx + HALF) / 5 - 40, (HALF - by) / 5);
    const px = (state.pos.x + HALF) / 5, py = (state.pos.z + HALF) / 5; // three z = -by -> map y = (HALF - by) = HALF + z
    bg.save(); bg.translate(px, py); bg.rotate(-state.heading + Math.PI);
    bg.fillStyle = '#ffcf5a'; bg.strokeStyle = '#000'; bg.lineWidth = 2;
    bg.beginPath(); bg.moveTo(0, -11); bg.lineTo(7, 8); bg.lineTo(0, 4); bg.lineTo(-7, 8); bg.closePath(); bg.fill(); bg.stroke(); bg.restore();
  };
  bm.addEventListener('click', (e) => {
    const r = bm.getBoundingClientRect();
    const mx = (e.clientX - r.left) / r.width * 1000, my = (e.clientY - r.top) / r.height * 1000;
    const x = mx * 5 - HALF, z = my * 5 - HALF;
    teleport(x, z);
    toggleMap();
  });
}
function teleport(x, z) {
  if (OSM()) {
    const r = nearestRoad(x, z, 400, (sg) => ['trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential', 'living_street', 'service', 'trunk_link', 'road'].includes(sg.cls));
    if (r) {
      if (state.mode === 'drive') { drive.obj.position.set(r.px, 0.04, r.pz); drive.v = 0; drive.h = r.dir; state.pos.copy(drive.obj.position); }
      else {
        const off = r.seg.w / 2 + 1.2, nx = Math.sin(r.dir), nz = Math.cos(r.dir);
        state.pos.set(r.px + nx * off, 0.04, r.pz + nz * off);
        resolveCircle(state.pos, 0.35, nearby(state.pos.x, state.pos.z, 20, tmpList)); state.vel.set(0, 0, 0);
      }
    }
    traffic.forEach((t) => (t.active = false)); trafficStarted = false;
    toast(`Travelled to ${osmPlace(state.pos.x, state.pos.z) || 'here'}`);
    return;
  }
  if (state.mode === 'drive') {
    drive.obj.position.set(clamp(x, -HALF + 10, HALF - 10), 0, clamp(z, -HALF + 10, HALF - 10)); drive.v = 0;
    // snap onto nearest road centre so the car does not land in a building
    const li = clamp(Math.round((drive.obj.position.x + HALF) / 125), 0, 40); drive.obj.position.x = L[li] + 3; drive.h = Math.PI / 2;
    state.pos.copy(drive.obj.position);
  } else {
    const p = new THREE.Vector3(clamp(x, -HALF + 5, HALF - 5), 0, clamp(z, -HALF + 5, HALF - 5));
    // push out of any building we landed in
    for (let i = 0; i < 6; i++) resolveCircle(p, 0.35, nearby(p.x, p.z, 80, tmpList));
    if (nearby(p.x, p.z, 1, tmpList).some((c) => p.x > c.x0 && p.x < c.x1 && p.z > c.z0 && p.z < c.z1)) {
      const li = clamp(Math.round((p.x + HALF) / 125), 0, 40); p.x = L[li] + W[li] / 2 + 1.5;
    }
    p.y = groundAt(p.x, p.z);
    state.pos.copy(p); state.vel.set(0, 0, 0);
  }
  traffic.forEach((t) => (t.active = false)); trafficStarted = false;
  toast('Travelled');
}
function toggleMap() {
  mapOpen = !mapOpen;
  $('bigmap').style.display = mapOpen ? 'flex' : 'none';
  if (mapOpen) { document.exitPointerLock(); $('mapcanvas')._draw(); }
  else canvas.requestPointerLock();
}
const mini = $('mini'), mg = mini.getContext('2d');
function drawMinimap() {
  const S = mini.width, k = MAP_S / (2 * HALF), zoom = 1.6; // map px per metre * zoom
  mg.save();
  mg.fillStyle = '#2a2f35'; mg.fillRect(0, 0, S, S);
  mg.translate(S / 2, S / 2);
  mg.rotate(cam.yaw);
  const px = (state.pos.x + HALF) * k, py = (state.pos.z + HALF) * k;
  mg.scale(zoom, zoom);
  mg.drawImage(mapImage, -px, -py);
  // traffic dots
  mg.fillStyle = '#ffffff';
  for (const t of traffic) if (t.active) mg.fillRect((t.x + HALF) * k - px - 1, (t.z + HALF) * k - py - 1, 2, 2);
  mg.restore();
  // player arrow (screen up = camera forward)
  mg.save(); mg.translate(S / 2, S / 2); mg.rotate(-(state.heading - cam.yaw) + Math.PI);
  mg.fillStyle = '#ffcf5a'; mg.strokeStyle = '#111'; mg.lineWidth = 3;
  mg.beginPath(); mg.moveTo(0, -16); mg.lineTo(11, 12); mg.lineTo(0, 6); mg.lineTo(-11, 12); mg.closePath(); mg.fill(); mg.stroke(); mg.restore();
  mg.fillStyle = 'rgba(255,255,255,.85)'; mg.font = '700 22px -apple-system, sans-serif'; mg.textAlign = 'center';
  mg.save(); mg.translate(S / 2, S / 2); mg.rotate(cam.yaw); mg.fillText('N', 0, -S / 2 + 26); mg.restore();
}

// ------------------------------------------------------------------------------------------ camera
const camTarget = new THREE.Vector3();
function updateCamera(dt) {
  const rideCar = state.mode === 'passenger' && mp && mp.remotes.get(ride.id);
  if (rideCar) {
    if (performance.now() - cam.lastMouse > 1500) cam.yaw += wrapAngle(rideCar.h - Math.PI / 2 - cam.yaw) * clamp(3 * dt, 0, 1);
    camTarget.set(rideCar.x, 1.5, rideCar.z);
  } else if (state.mode === 'drive') {
    if (performance.now() - cam.lastMouse > 1500) cam.yaw += wrapAngle(drive.h - Math.PI / 2 - cam.yaw) * clamp(3 * dt, 0, 1);
    camTarget.set(drive.obj.position.x, 1.5, drive.obj.position.z);
  } else {
    camTarget.set(player.position.x, player.position.y + 1.62, player.position.z);
  }
  const cp = Math.cos(cam.pitch);
  const dir = tmpV.set(Math.sin(cam.yaw) * cp, Math.sin(cam.pitch), Math.cos(cam.yaw) * cp);
  // keep the camera out of buildings
  const list = nearby(camTarget.x, camTarget.z, cam.dist + 2, tmpList);
  const hit = rayBoxes(camTarget, dir, cam.dist + 0.3, list);
  const want = Math.max(0.8, Math.min(cam.dist, hit - 0.35));
  cam.smoothDist = want < cam.smoothDist ? want : lerp(cam.smoothDist, want, clamp(4 * dt, 0, 1));
  camera.position.copy(camTarget).addScaledVector(dir, cam.smoothDist);
  const gy = groundAt(camera.position.x, camera.position.z) + 0.3;
  if (camera.position.y < gy) camera.position.y = gy;
  // shoulder framing on foot
  if (state.mode === 'foot') {
    const right = new THREE.Vector3(Math.cos(cam.yaw), 0, -Math.sin(cam.yaw));
    camera.position.addScaledVector(right, 0.35 * Math.min(1, cam.smoothDist / 3));
    camera.lookAt(camTarget.x + right.x * 0.35, camTarget.y, camTarget.z + right.z * 0.35);
  } else camera.lookAt(camTarget);
}

function updateShadowCamera() {
  // centre the shadow frustum on the player, snapped to texels to stop shimmering
  const c = state.pos;
  const size = 150 / sun.shadow.mapSize.x;
  const sx = Math.round(c.x / size) * size, sz = Math.round(c.z / size) * size;
  sun.target.position.set(sx, 0, sz);
  sun.position.set(sx + sunDir.x * 400, sunDir.y * 400, sz + sunDir.z * 400);
  sun.target.updateMatrixWorld();
}

// ------------------------------------------------------------------------------------------ HUD
let hudT = 0;
function updateHud(dt) {
  hudT -= dt; if (hudT > 0) return; hudT = 0.25;
  const d = districtAt(state.pos.x, state.pos.z);
  const names = { downtown: 'Downtown', midtown: 'Midtown', residential: 'Residential', industrial: 'Industrial District', park: 'Park' };
  let place = d ? names[d[4]] : 'On the road';
  if (OSM()) place = osmPlace(state.pos.x, state.pos.z) || 'Kattankulathur';
  else if (state.pos.x > -1000 && state.pos.x < -375 && -state.pos.z > 375 && -state.pos.z < 1000) place = 'Central Park';
  $('place').textContent = place;
  $('street').textContent = streetName(state.pos.x, state.pos.z);
  $('coords').textContent = `${Math.round(state.pos.x)} E · ${Math.round(-state.pos.z)} N`;
  // E prompt
  let near = false;
  if (state.mode === 'foot') for (const c of nearby(state.pos.x, state.pos.z, 4, tmpList)) {
    if (c.tag && (c.tag.car !== undefined || c.tag.free) && !c.off) { const d2 = Math.hypot(state.pos.x - (c.x0 + c.x1) / 2, state.pos.z - (c.z0 + c.z1) / 2) - 1.2; if (d2 < 3.2) { near = c.tag.free ? c.tag.free.model.label : CAR_MODELS[modelFor(c.tag.car)].label; break; } }
  }
  if (state.mode === 'foot') {
    let rideName = null;
    if (mp) for (const ob of mp.obstacles()) if (ob.kind === 'car' && Math.hypot(ob.x - state.pos.x, ob.z - state.pos.z) < ob.dims[0] / 2 + 2.2) { rideName = ob.name; break; }
    if (rideName) near = `__ride__${rideName}`;      // riding with a friend takes priority
    else if (!near) { const t = nearestTrafficCar(2.2); if (t) near = `__steal__${CAR_MODELS[t.model].label}`; }
  }
  const pr = $('prompt');
  pr.style.display = near ? 'block' : 'none';
  if (near) pr.innerHTML = near.startsWith('__ride__') ? `Press <b>E</b> to ride with ${near.slice(8)}`
    : near.startsWith('__steal__') ? `Press <b>E</b> to steal the ${near.slice(9)}` : `Press <b>E</b> to drive the ${near}`;
  if (toastT && performance.now() > toastT) { $('toast').style.opacity = 0; toastT = 0; }
}

// ------------------------------------------------------------------------------------------ main loop
const clock = new THREE.Clock();
let simTime = 0;
function loop() {
  requestAnimationFrame(loop);
  const dt = Math.min(clock.getDelta(), 1 / 20);
  simTime += dt;
  if (started && !mapOpen) {
    if (state.mode === 'drive') updateDrive(dt); else if (state.mode === 'passenger') updatePassenger(dt); else updateFoot(dt);
  }
  mixer && mixer.update(dt);
  updateTime(started ? dt : 0);
  updateTraffic(dt, simTime);
  updateSignals(simTime);
  updateLamps(dt);
  updateCamera(dt);
  updateShadowCamera();
  updatePropVisibility();
  updateNearCars(dt);
  for (const m of waterMats) { m.normalMap.offset.x += dt * 0.01; m.normalMap.offset.y += dt * 0.006; }
  drawMinimap();
  updateHud(dt);
  sfx.listener(camera);
  if (mp) mp.update(dt);
  if (state.mode !== 'drive' && sfx.engOn) sfx.setEngine(false, 800, 0);
  renderer.render(scene, camera);
  stats.update();
}

// ------------------------------------------------------------------------------------------ multiplayer
function setupMultiplayer() {
  mp = new Multiplayer({
    scene, sfx, toast, carModels: CAR_MODELS, makeCarObject, charScene: charRoot, clips: charClips, mapId: () => MAPID,
    getLocal: () => state.mode === 'drive'
      ? { x: drive.obj.position.x, y: drive.obj.position.y, z: drive.obj.position.z, h: drive.h, anim: 'idle', timeScale: 1,
          drive: { model: CAR_MODELS.indexOf(drive.model), color: drive.colorIdx || 0, roll: drive.obj.rotation.z, parked: drive.parkedIdx ?? -1 } }
      : { x: player.position.x, y: player.position.y, z: player.position.z, h: state.heading,
          anim: current ? current.getClip().name : 'idle', timeScale: current ? current.timeScale : 1, drive: null,
          ride: state.mode === 'passenger' ? ride.id : null },
    onStatus: updateMpUi,
    onTakeParked: (i) => {   // another player drove off in a parked car: remove our copy of it from the kerb
      const c = parkedColliders.get(i);
      if (c && !c.off) { c.off = true; setLod(i, false); nearTimer = 0; }
    },
  });
  let saved = '';
  try { saved = localStorage.getItem('srm.mp.name') || ''; } catch (e) { /* ignore */ }
  const qRoom = new URLSearchParams(location.search).get('room') || '';
  $('mpname').value = $('mpname2').value = saved;
  $('mproom').value = $('mproom2').value = qRoom.toUpperCase();
  $('mpjoin').onclick = () => { mp.join($('mproom2').value, $('mpname2').value || 'Player'); };
  $('mpcreate').onclick = () => {
    const code = Array.from({ length: 5 }, () => 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'[Math.floor(Math.random() * 32)]).join('');
    $('mproom2').value = code; mp.join(code, $('mpname2').value || 'Player');
  };
  $('mpleave').onclick = () => mp.leave();
  $('mpcopy').onclick = async () => {
    if (!mp.room) { toast('Join or create a room first'); return; }
    const url = `${location.origin}${location.pathname}?map=${MAPID}&room=${mp.room}`;
    try { await navigator.clipboard.writeText(url); toast('Invite link copied'); } catch (e) { prompt('Copy this invite link:', url); }
  };
  setInterval(updateMpUi, 1000);
}
let mpOpen = false;
function toggleMpPanel() {
  mpOpen = !mpOpen;
  $('mppanel').style.display = mpOpen ? 'block' : 'none';
  if (mpOpen) { document.exitPointerLock(); $('mpname2').value = mp.name || $('mpname2').value; }
  else if (!mapOpen) canvas.requestPointerLock();
}
function updateMpUi() {
  if (!mp) return;
  const n = mp.count();
  const st = mp.status === 'online' ? `Online · room <b>${mp.room}</b> · ${n + 1} player${n ? 's' : ''}` :
    mp.status === 'offline' ? 'Offline — enter a room code and Join, or Create a new room.' :
    mp.status === 'error' ? 'Could not reach the multiplayer server (it runs on the online Vercel version).' : `${mp.status[0].toUpperCase()}${mp.status.slice(1)}…`;
  $('mpstatus').innerHTML = st;
  const b = $('mpbadge');
  b.style.display = mp.status === 'offline' ? 'none' : 'block';
  b.innerHTML = mp.status === 'online' ? `👥 ${mp.room} · ${n + 1}` : `👥 ${mp.status}`;
  $('mplist').innerHTML = `<li>${mp.name || 'You'} (you)</li>` + mp.list().map((p) => `<li>${p.name}${p.driving ? ' · driving' : ''}${p.mapOk ? '' : ' · other map'}</li>`).join('');
}

// test hook (used by automated checks; harmless in normal play)
let texPending = 0;
THREE.DefaultLoadingManager.onStart = () => {};
const _load = texLoader.load.bind(texLoader);
texLoader.load = (url) => { texPending++; return _load(url, () => texPending--, undefined, () => { texPending--; console.error('texture failed', url); }); };
let fpsAvg = 0;
window.__game = {
  get ready() { return started && texPending === 0; },
  get fps() { return fpsAvg; },
  get info() { const r = renderer.info.render; return { calls: r.calls, tris: r.triangles, geos: renderer.info.memory.geometries, tex: renderer.info.memory.textures }; },
  state, cam, keys, traffic, G, teleport: (x, z) => teleport(x, z), setTime: (t) => { timeOfDay = t; updateTime(0, true); },
  interact: () => interact(), get mode() { return state.mode; }, get mp() { return mp; }, get anim() { return current && current.getClip().name; },
};
let _fc = 0, _ft = performance.now();
(function fpsLoop() { _fc++; const n = performance.now(); if (n - _ft > 1000) { fpsAvg = _fc * 1000 / (n - _ft); _fc = 0; _ft = n; } requestAnimationFrame(fpsLoop); })();

function chooseMap(map) {
  const mc = $('mapchoice'); mc.classList.add('picked');
  mc.querySelector(`[data-map="${map}"]`).classList.add('on');
  $('play').textContent = 'Loading…';
  boot(map).catch((e) => { console.error(e); $('status').textContent = 'Failed to load: ' + e.message + ' — make sure you started the game with "Play Game.command".'; });
}
for (const b of document.querySelectorAll('#mapchoice button')) b.onclick = () => chooseMap(b.dataset.map);
{ const q = new URLSearchParams(location.search); if (q.has('map') || q.has('autostart')) chooseMap(q.get('map') || 'srm'); }
if (false) boot().catch((e) => { console.error(e); $('status').textContent = 'Failed to load: ' + e.message + ' — make sure you started the game with "Play Game.command".'; });
