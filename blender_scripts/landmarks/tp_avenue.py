"""
TP Avenue (landmark id: tp_avenue) -- the stretch of "SRM Auditorium Road" (OSM way 35460675) that runs past the
front (south face) of SRM Tech Park ("TP") and Tech Park 2, SRM IST Kattankulathur.  Students call the
road + TP stairs forecourt "TP"/"TP Avenue".

What is built here (dressing only -- NOT the Tech Park building, NOT the asphalt, which osm_world.py already draws):
  * raised interlocking-paver footpaths with painted kerbs on both sides of the 4 m service road
  * the grand TP Stairs (OSM way 188582613, handrail=yes) rising ~2.9 m to the entrance landing, with
    terracotta-brick flower-terraces on the west flank and a sloped lawn on the east flank (as in photos)
  * the big black "#SRM" letters on a plinth at the foot of the stairs (photo reference)
  * red "SRM TECH PARK" board, green campus direction sign
  * a row of food / tea / juice / xerox kiosks with striped canopies + umbrella tables at the north end of
    Vendhar Square food court (south side, opposite TP)  [kiosk count/brands are a best guess]
  * avenue trees (rain trees / neem), palms, hedges, lamp posts, benches, bollards, dustbins,
    rows of parked two-wheelers in front of the TP wings (photo reference)

Local frame: origin = (137.0, 147.5) map metres on the road centreline in front of the TP stairs,
+X along the road towards the east (map rotation -0.03 rad), +Y towards Tech Park (north).
Run:  Blender -b --factory-startup --python blender_scripts/landmarks/tp_avenue.py -- ~/Documents/Game
"""
import os, sys, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bpy
import numpy as np

LID = "tp_avenue"
AX, AY, ROT = 137.0, 147.5, -0.03
R = random.Random(7)
RNG = np.random.default_rng(7)

# ------------------------------------------------------------------ scene reset
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

# ------------------------------------------------------------------ road centreline (local) from OSM
road_pts, _ = osm_way(35460675)
ROAD_L = sorted(to_local(road_pts, AX, AY, ROT))


def ry(x):
    """local y of the road centre at local x"""
    xs = [p[0] for p in ROAD_L]; ys = [p[1] for p in ROAD_L]
    return float(np.interp(x, xs, ys))


ROAD_HW = 2.0          # game draws service roads 4 m wide
FP_IN = 2.25           # footpath starts this far from the road centre (kerb face)

# ------------------------------------------------------------------ procedural textures
def resize_wrap(a, h, w):
    """bilinear, tileable upscale of a small 2D grid to (h, w)"""
    gh, gw = a.shape
    yy = np.arange(h) * gh / h; xx = np.arange(w) * gw / w
    y0 = np.floor(yy).astype(int); x0 = np.floor(xx).astype(int)
    fy = (yy - y0)[:, None]; fx = (xx - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % gh; x1 = (x0 + 1) % gw
    a00 = a[y0][:, x0]; a01 = a[y0][:, x1]; a10 = a[y1][:, x0]; a11 = a[y1][:, x1]
    return (a00 * (1 - fx) + a01 * fx) * (1 - fy) + (a10 * (1 - fx) + a11 * fx) * fy


def fbm(h, w, base=4, octaves=5):
    out = np.zeros((h, w)); amp = 1.0; tot = 0
    for o in range(octaves):
        g = base * 2 ** o
        out += amp * resize_wrap(RNG.random((g, g)), h, w); tot += amp; amp *= 0.5
    return out / tot


def tint(n, c0, c1):
    n = n[..., None]
    return np.array(c0) * (1 - n) + np.array(c1) * n


def tex_paver(S=1024):           # 2 m tile, 0.2 x 0.1 m pavers, grey field with terracotta bands
    yy, xx = np.mgrid[0:S, 0:S] / S * 2.0
    row = np.floor(yy / 0.1).astype(int)
    xo = xx + (row % 2) * 0.1
    col = np.floor(xo / 0.2).astype(int)
    fx = (xo / 0.2) % 1; fy = (yy / 0.1) % 1
    joint = (np.minimum(fx, 1 - fx) * 0.2 < 0.006) | (np.minimum(fy, 1 - fy) * 0.1 < 0.006)
    rnd = RNG.random((40, 40))
    pv = rnd[row % 40, col % 40]
    base = tint(pv, (0.50, 0.49, 0.47), (0.62, 0.60, 0.57))
    red = (row % 10 == 0) | (row % 10 == 9)
    base[red] = tint(pv[red], (0.52, 0.28, 0.20), (0.62, 0.34, 0.24))
    n = fbm(S, S, 8, 4)[..., None]
    rgb = base * (0.85 + 0.3 * n)
    rgb[joint] *= 0.45
    return rgb


def tex_concrete(S=512, c=(0.66, 0.64, 0.6)):
    n = fbm(S, S, 6, 5); sp = RNG.random((S, S)) < 0.01
    rgb = tint(n, np.array(c) * 0.85, np.array(c) * 1.08)
    rgb[sp] *= 0.7
    return rgb


def tex_brick(S=512):            # 1 m tile; 0.25 x 0.0833 bricks, terracotta
    yy, xx = np.mgrid[0:S, 0:S] / S
    row = np.floor(yy * 12).astype(int)
    xo = xx + (row % 2) * 0.125
    col = np.floor(xo * 4).astype(int)
    fx = (xo * 4) % 1; fy = (yy * 12) % 1
    mortar = (np.minimum(fx, 1 - fx) < 0.035) | (np.minimum(fy, 1 - fy) < 0.08)
    pv = RNG.random((12, 8))[row % 12, col % 8]
    rgb = tint(pv, (0.55, 0.25, 0.15), (0.72, 0.36, 0.22)) * (0.9 + 0.2 * fbm(S, S, 16, 3)[..., None])
    rgb[mortar] = (0.75, 0.72, 0.66)
    return rgb


def tex_grass(S=512):
    n = fbm(S, S, 4, 6); m = RNG.random((S, S))
    rgb = tint(n, (0.18, 0.32, 0.08), (0.36, 0.50, 0.14))
    rgb *= (0.85 + 0.3 * m[..., None])
    dry = fbm(S, S, 3, 3) > 0.62
    rgb[dry] = rgb[dry] * 0.6 + np.array((0.55, 0.48, 0.28)) * 0.4
    return rgb


def tex_flowers(S=512):
    rgb = tint(fbm(S, S, 8, 5), (0.10, 0.26, 0.07), (0.25, 0.42, 0.12))
    for col, dens in (((0.95, 0.25, 0.65), 0.02), ((0.85, 0.15, 0.45), 0.012), ((0.98, 0.85, 0.2), 0.004), ((0.97, 0.96, 0.95), 0.004)):
        m = RNG.random((S // 4, S // 4)) < dens
        m = np.repeat(np.repeat(m, 4, 0), 4, 1)
        rgb[m] = col
    return rgb


def tex_leaves(S=256, c0=(0.08, 0.20, 0.05), c1=(0.26, 0.42, 0.12)):
    n = fbm(S, S, 8, 5); m = RNG.random((S, S))
    rgb = tint(n, c0, c1) * (0.75 + 0.5 * m[..., None])
    return rgb


def tex_bark(S=256):
    yy, xx = np.mgrid[0:S, 0:S] / S
    n = fbm(S, S, 8, 4)
    stripes = 0.5 + 0.5 * np.sin(xx * 40 + n * 6)
    return tint(stripes * 0.6 + n * 0.4, (0.22, 0.17, 0.12), (0.45, 0.38, 0.30))


def tex_kerb(S=256):             # 2 m tile along U: 1 m black / 1 m white
    yy, xx = np.mgrid[0:S, 0:S] / S
    rgb = np.where((xx < 0.5)[..., None], np.array((0.88, 0.88, 0.85)), np.array((0.08, 0.08, 0.08)))
    return rgb * (0.85 + 0.2 * fbm(S, S, 8, 3)[..., None])


def tex_canopy(S=256):           # 1 m tile, coloured stripes along U
    yy, xx = np.mgrid[0:S, 0:S] / S
    st = (np.floor(xx * 4) % 2)[..., None]
    rgb = st * np.array((0.95, 0.95, 0.92)) + (1 - st) * np.array((0.10, 0.35, 0.72))
    return rgb * (0.9 + 0.12 * fbm(S, S, 4, 3)[..., None])


def tex_shutter(S=256):
    yy, xx = np.mgrid[0:S, 0:S] / S
    rib = 0.75 + 0.25 * np.sin(yy * 2 * math.pi * 12)
    return tint(rib * (0.85 + 0.15 * fbm(S, S, 8, 3)), (0.35, 0.37, 0.38), (0.70, 0.72, 0.72))


# ---- tiny 5x7 bitmap font for signboards and 3-D letters
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "#": ["01010", "01010", "11111", "01010", "11111", "01010", "01010"],
    "<": ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    ">": ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    " ": ["00000"] * 7,
}

SIGNS = [  # (text, background, ink) -> one 1024x64 row each in the atlas
    ("TEA & COFFEE", (0.80, 0.08, 0.06), (1.0, 0.92, 0.2)),
    ("FRESH JUICE", (0.10, 0.55, 0.20), (1.0, 1.0, 1.0)),
    ("FAST FOOD", (0.95, 0.70, 0.05), (0.55, 0.05, 0.05)),
    ("XEROX & PRINT", (0.08, 0.25, 0.65), (1.0, 1.0, 1.0)),
    ("SNACKS", (0.55, 0.10, 0.45), (1.0, 0.95, 0.6)),
    ("SRM TECH PARK", (0.70, 0.04, 0.05), (1.0, 0.85, 0.35)),
    ("< TECH PARK", (0.05, 0.40, 0.18), (1.0, 1.0, 1.0)),
    ("VENDHAR SQUARE >", (0.05, 0.40, 0.18), (1.0, 1.0, 1.0)),
]


def tex_signs():
    W, H = 1024, 64 * len(SIGNS)
    rgb = np.zeros((H, W, 3))
    for i, (txt, bg, ink) in enumerate(SIGNS):
        r0 = H - (i + 1) * 64          # row 0 = bottom -> sign i occupies v in [1-(i+1)/n, 1-i/n]
        rgb[r0:r0 + 64] = bg
        rgb[r0:r0 + 4] = 0.95; rgb[r0 + 60:r0 + 64] = 0.95
        px = min(6, int(980 / (len(txt) * 6)))
        tw = len(txt) * 6 * px - px
        x0 = (W - tw) // 2; y0 = r0 + (64 - 7 * px) // 2
        for k, ch in enumerate(txt):
            g = FONT.get(ch, FONT[" "])
            for gy in range(7):
                for gx in range(5):
                    if g[gy][gx] == "1":
                        yy = y0 + (6 - gy) * px; xx = x0 + (k * 6 + gx) * px
                        rgb[yy:yy + px, xx:xx + px] = ink
    return rgb


# ------------------------------------------------------------------ materials
MATS, TILE = {}, {}


def mat(name, color=(0.8, 0.8, 0.8), rough=0.7, metal=0.0, img=None, tile=1.0, emit=None):
    MATS[name] = pbr("tpa_" + name, color, rough, metal, image=img, emit=emit)
    TILE[name] = tile


mat("paver", img=make_image("tpa_paver", tex_paver()), tile=2.0, rough=0.85)
mat("concrete", img=make_image("tpa_concrete", tex_concrete()), tile=2.0, rough=0.9)
mat("granite", img=make_image("tpa_granite", tex_concrete(256, (0.50, 0.47, 0.45))), tile=1.0, rough=0.5)
mat("brick", img=make_image("tpa_brick", tex_brick()), tile=1.0, rough=0.9)
mat("grass", img=make_image("tpa_grass", tex_grass()), tile=3.0, rough=0.95)
mat("flowers", img=make_image("tpa_flowers", tex_flowers()), tile=2.0, rough=0.9)
mat("leaves", img=make_image("tpa_leaves", tex_leaves()), tile=2.5, rough=0.8)
mat("leaves2", img=make_image("tpa_leaves2", tex_leaves(256, (0.12, 0.24, 0.04), (0.38, 0.52, 0.16))), tile=2.5, rough=0.8)
mat("hedge", img=make_image("tpa_hedge", tex_leaves(256, (0.20, 0.33, 0.05), (0.48, 0.60, 0.15))), tile=1.5, rough=0.85)
mat("bark", img=make_image("tpa_bark", tex_bark()), tile=1.5, rough=0.95)
mat("kerb", img=make_image("tpa_kerb", tex_kerb()), tile=2.0, rough=0.8)
mat("canopy", img=make_image("tpa_canopy", tex_canopy()), tile=1.0, rough=0.7)
mat("shutter", img=make_image("tpa_shutter", tex_shutter()), tile=1.5, rough=0.5, metal=0.6)
mat("signs", img=make_image("tpa_signs", tex_signs()), tile=1.0, rough=0.5)
mat("steel", (0.55, 0.57, 0.6), 0.35, 0.9)
mat("darkmetal", (0.12, 0.13, 0.14), 0.5, 0.7)
mat("lamp", (1.0, 0.95, 0.8), 0.3, emit=(1.0, 0.9, 0.7))
mat("black", (0.03, 0.03, 0.03), 0.35)
mat("white", (0.92, 0.92, 0.9), 0.5)
mat("interior", (0.10, 0.08, 0.07), 0.9)
mat("kiosk_teal", (0.05, 0.45, 0.50), 0.5, 0.3)
mat("kiosk_yellow", (0.90, 0.70, 0.08), 0.5, 0.3)
mat("kiosk_red", (0.70, 0.10, 0.08), 0.5, 0.3)
mat("kiosk_cream", (0.88, 0.84, 0.72), 0.6)
mat("plastic_red", (0.75, 0.08, 0.06), 0.45)
mat("plastic_white", (0.9, 0.9, 0.88), 0.45)
mat("bike_red", (0.65, 0.05, 0.05), 0.3, 0.5)
mat("bike_blue", (0.05, 0.15, 0.55), 0.3, 0.5)
mat("bike_grey", (0.45, 0.46, 0.48), 0.3, 0.6)
mat("bike_black", (0.05, 0.05, 0.06), 0.3, 0.5)
mat("tyre", (0.03, 0.03, 0.03), 0.9)
mat("palm", (0.20, 0.38, 0.10), 0.7)
mat("pinkbin", (0.10, 0.35, 0.15), 0.6)

# ------------------------------------------------------------------ mesh builder (per material buffers)
BUF = {}


def _buf(m):
    return BUF.setdefault(m, {"v": [], "f": [], "uv": []})


def face(m, pts, uvs=None):
    """append a polygon (list of (x,y,z), CCW seen from the front)"""
    b = _buf(m)
    if uvs is None:
        p = np.array(pts, float)
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(n) < 1e-9 and len(p) > 3:
            n = np.cross(p[2] - p[0], p[3] - p[0])
        a = np.argmax(np.abs(n)); t = TILE[m]
        if a == 2:
            uvs = [(q[0] / t, q[1] / t) for q in pts]
        elif a == 1:
            uvs = [(q[0] / t, q[2] / t) for q in pts]
        else:
            uvs = [(q[1] / t, q[2] / t) for q in pts]
    i0 = len(b["v"])
    b["v"].extend(pts); b["f"].append(list(range(i0, i0 + len(pts)))); b["uv"].extend(uvs)


def T(cx, cy, rot=0.0, cz=0.0):
    c, s = math.cos(rot), math.sin(rot)
    return lambda x, y, z: (cx + x * c - y * s, cy + x * s + y * c, cz + z)


def box(m, cx, cy, z0, lx, ly, lz, rot=0.0, mtop=None, mside=None, bottom=False, tf=None):
    """axis box centred (cx,cy), bottom z0, size lx,ly,lz rotated rot about Z (then optional outer transform tf)"""
    t = T(cx, cy, rot, z0)
    hx, hy = lx / 2, ly / 2
    P = lambda x, y, z: (tf(*t(x, y, z)) if tf else t(x, y, z))
    c = [P(-hx, -hy, 0), P(hx, -hy, 0), P(hx, hy, 0), P(-hx, hy, 0), P(-hx, -hy, lz), P(hx, -hy, lz), P(hx, hy, lz), P(-hx, hy, lz)]
    ms = mside or m
    face(mtop or m, [c[4], c[5], c[6], c[7]])
    face(ms, [c[0], c[1], c[5], c[4]]); face(ms, [c[1], c[2], c[6], c[5]])
    face(ms, [c[2], c[3], c[7], c[6]]); face(ms, [c[3], c[0], c[4], c[7]])
    if bottom:
        face(ms, [c[3], c[2], c[1], c[0]])


def cyl(m, p0, p1, r0, r1=None, n=8, caps=True, mcap=None):
    """cylinder/cone between 3-D points p0 -> p1"""
    r1 = r0 if r1 is None else r1
    p0 = np.array(p0, float); p1 = np.array(p1, float)
    ax = p1 - p0; L = np.linalg.norm(ax); ax /= L
    ref = np.array((0, 0, 1.0)) if abs(ax[2]) < 0.9 else np.array((1.0, 0, 0))
    u = np.cross(ax, ref); u /= np.linalg.norm(u); v = np.cross(ax, u)
    ring = lambda c, r: [tuple(c + r * (math.cos(2 * math.pi * k / n) * u + math.sin(2 * math.pi * k / n) * v)) for k in range(n)]
    A, B = ring(p0, r0), ring(p1, r1)
    circ = 2 * math.pi * max(r0, r1)
    for k in range(n):
        k2 = (k + 1) % n
        u0, u1 = circ * k / n / TILE[m], circ * (k + 1) / n / TILE[m]
        face(m, [A[k], A[k2], B[k2], B[k]], [(u0, 0), (u1, 0), (u1, L / TILE[m]), (u0, L / TILE[m])])
    if caps:
        if r1 > 0.001:
            face(mcap or m, B)
        if r0 > 0.001:
            face(mcap or m, A[::-1])


def blob(m, c, r, seg=8, rings=5, jitter=0.18):
    """lumpy ellipsoid (foliage)"""
    rx, ry_, rz = r
    pts = {}
    for i in range(1, rings):
        th = math.pi * i / rings
        for k in range(seg):
            ph = 2 * math.pi * k / seg
            j = 1 + R.uniform(-jitter, jitter)
            pts[(i, k)] = (c[0] + rx * j * math.sin(th) * math.cos(ph), c[1] + ry_ * j * math.sin(th) * math.sin(ph), c[2] + rz * j * math.cos(th))
    top = (c[0], c[1], c[2] + rz); bot = (c[0], c[1], c[2] - rz * 0.8)
    for k in range(seg):
        k2 = (k + 1) % seg
        face(m, [top, pts[(1, k)], pts[(1, k2)]])
        for i in range(1, rings - 1):
            face(m, [pts[(i, k)], pts[(i + 1, k)], pts[(i + 1, k2)], pts[(i, k2)]])
        face(m, [pts[(rings - 1, k)], bot, pts[(rings - 1, k2)]])


def sign_quad(idx, p_bl, p_br, p_tr, p_tl):
    n = len(SIGNS)
    v0, v1 = 1 - (idx + 1) / n, 1 - idx / n
    face("signs", [p_bl, p_br, p_tr, p_tl], [(0, v0), (1, v0), (1, v1), (0, v1)])


COLL = []   # [cx, cy, rot, half_len, half_wid, height]


def coll(cx, cy, rot, lx, ly, h):
    COLL.append([cx, cy, rot, lx / 2, ly / 2, h])


# ------------------------------------------------------------------ props
def tree(x, y, h=8.0, spread=4.0, leaves="leaves"):
    cyl("bark", (x, y, 0), (x, y, h * 0.45), 0.24, 0.17, n=7, caps=False)
    for a in range(3):                      # main limbs
        ang = a * 2.1 + R.uniform(-0.3, 0.3)
        cyl("bark", (x, y, h * 0.4), (x + math.cos(ang) * spread * 0.45, y + math.sin(ang) * spread * 0.45, h * 0.7), 0.13, 0.07, n=5, caps=False)
    blob(leaves, (x, y, h * 0.75), (spread, spread, h * 0.28))
    for a in range(4):
        ang = a * 1.57 + R.uniform(-0.4, 0.4)
        d = spread * R.uniform(0.55, 0.8)
        blob(leaves, (x + math.cos(ang) * d, y + math.sin(ang) * d, h * R.uniform(0.62, 0.78)), (spread * 0.55, spread * 0.55, h * 0.18), seg=7, rings=4)
    coll(x, y, 0, 0.6, 0.6, 3)


def palm(x, y, h=7.0):
    lean = (R.uniform(-0.4, 0.4), R.uniform(-0.4, 0.4))
    segs = 4; prev = (x, y, 0)
    for i in range(1, segs + 1):
        t = i / segs
        p = (x + lean[0] * t * t, y + lean[1] * t * t, h * t)
        cyl("bark", prev, p, 0.2 - 0.04 * t, 0.18 - 0.04 * t, n=6, caps=False)
        prev = p
    top = prev
    nf = 9
    for k in range(nf):
        ang = 2 * math.pi * k / nf + R.uniform(-0.2, 0.2)
        L = R.uniform(2.6, 3.4); d = (math.cos(ang), math.sin(ang)); w = 0.45
        pts = []
        for i in range(5):
            t = i / 4
            px = top[0] + d[0] * L * t; py = top[1] + d[1] * L * t
            pz = top[2] + 0.5 * math.sin(t * math.pi * 0.8) - 1.4 * t * t
            ww = w * math.sin(min(1, t * 1.2 + 0.15) * math.pi * 0.95)
            pts.append(((px - d[1] * ww, py + d[0] * ww, pz), (px + d[1] * ww, py - d[0] * ww, pz)))
        for i in range(4):
            face("palm", [pts[i][0], pts[i][1], pts[i + 1][1], pts[i + 1][0]])
    blob("bark", top, (0.35, 0.35, 0.3), seg=6, rings=3)
    coll(x, y, 0, 0.5, 0.5, 3)


def lamp(x, y, facing, h=8.0, double=False):
    """tall campus street lamp; facing = angle (rad) of the arm"""
    cyl("steel", (x, y, 0), (x, y, h), 0.11, 0.06, n=8)
    box("concrete", x, y, 0, 0.5, 0.5, 0.45)
    arms = [facing, facing + math.pi] if double else [facing]
    for a in arms:
        ex, ey = x + math.cos(a) * 1.6, y + math.sin(a) * 1.6
        cyl("steel", (x, y, h - 0.25), (ex, ey, h + 0.15), 0.04, n=5, caps=False)
        box("darkmetal", ex, ey, h - 0.05, 0.75, 0.32, 0.16, rot=a)
        box("lamp", ex, ey, h - 0.08, 0.6, 0.24, 0.03, rot=a)
    coll(x, y, 0, 0.5, 0.5, 4)


def bench(x, y, rot):
    t = T(x, y, rot)
    for sx in (-0.75, 0.75):
        px, py, _ = t(sx, 0, 0)
        box("granite", px, py, 0, 0.18, 0.45, 0.42, rot)
    box("granite", x, y, 0.42, 1.9, 0.5, 0.08, rot)


def bollard(x, y):
    cyl("concrete", (x, y, 0), (x, y, 0.75), 0.11, 0.09, n=6)
    cyl("black", (x, y, 0.55), (x, y, 0.65), 0.112, n=6, caps=False)


def dustbin(x, y):
    cyl("pinkbin", (x, y, 0), (x, y, 0.8), 0.26, 0.3, n=8)
    cyl("darkmetal", (x, y, 0.8), (x, y, 0.86), 0.32, n=8)


def bike(x, y, rot, m):
    """parked two-wheeler (scooter / motorcycle), length along local +X of rot"""
    t = T(x, y, rot)
    def P(a, b, c):
        return t(a, b, c)
    for wx in (-0.62, 0.62):
        a = P(wx, -0.05, 0.29); b = P(wx, 0.05, 0.29)
        cyl("tyre", a, b, 0.29, n=8)
    bx, by, _ = P(0, 0, 0)
    box(m, bx, by, 0.35, 1.05, 0.3, 0.38, rot)
    sx, sy, _ = P(-0.2, 0, 0)
    box("black", sx, sy, 0.73, 0.7, 0.28, 0.1, rot)
    fx, fy, _ = P(0.6, 0, 0)
    box(m, fx, fy, 0.45, 0.18, 0.28, 0.55, rot)
    hx, hy, _ = P(0.62, 0, 0)
    box("darkmetal", hx, hy, 1.0, 0.06, 0.7, 0.04, rot)


def letters3d(text, x0, y, z0, ph, depth, m, m_hash=None):
    """extruded 5x7 bitmap letters, ph = pixel size; text runs along +X, front faces -Y"""
    for k, ch in enumerate(text):
        g = FONT[ch]
        mm = m_hash if (ch == "#" and m_hash) else m
        for gy in range(7):
            row = g[gy]; gx = 0
            while gx < 5:
                if row[gx] == "1":
                    e = gx
                    while e < 5 and row[e] == "1":
                        e += 1
                    cx = x0 + (k * 6 + (gx + e) / 2) * ph
                    box(mm, cx, y, z0 + (6 - gy) * ph, (e - gx) * ph, depth, ph)
                    gx = e
                else:
                    gx += 1


def kiosk(x, y, rot, body, sign_idx, w=3.2, d=2.4, h=2.7):
    """roadside food kiosk; front (counter) faces local -Y of its frame -> rot chosen so it faces the road"""
    t = T(x, y, rot)
    def at(a, b):
        p = t(a, b, 0); return p[0], p[1]
    cx, cy = at(0, 0.2)
    box(body, cx, cy, 0, w, d - 0.4, h, rot, mtop="concrete")                  # body
    fx, fy = at(0, -d / 2 + 0.2 - 0.005)
    box("interior", fx, fy, 0.95, w - 0.3, 0.02, 1.5, rot)                       # dark open hatch
    kx, ky = at(0, -d / 2 + 0.05)
    box("granite", kx, ky, 0, w + 0.1, 0.5, 1.0, rot, mside=body)               # counter
    sx, sy = at(0, -d / 2 + 0.2 - 0.03)
    box("shutter", sx, sy, 2.25, w - 0.2, 0.08, 0.3, rot)                        # rolled-up shutter
    # sloping striped canopy
    a0 = t(-w / 2 - 0.2, -d / 2 + 0.2, h - 0.05); a1 = t(w / 2 + 0.2, -d / 2 + 0.2, h - 0.05)
    b0 = t(-w / 2 - 0.2, -d / 2 - 1.2, h - 0.5); b1 = t(w / 2 + 0.2, -d / 2 - 1.2, h - 0.5)
    face("canopy", [b0, b1, a1, a0], [(0, 0), (w + 0.4, 0), (w + 0.4, 1.4), (0, 1.4)])
    face("canopy", [a0, a1, b1, b0], [(0, 1.4), (w + 0.4, 1.4), (w + 0.4, 0), (0, 0)])
    for sxx in (-w / 2 - 0.1, w / 2 + 0.1):                                      # canopy poles
        cyl("steel", t(sxx, -d / 2 - 1.1, 0), t(sxx, -d / 2 - 1.1, h - 0.48), 0.04, n=5, caps=False)
    # signboard on the roof edge, facing the road
    z0, z1 = h, h + 0.65
    yb = -d / 2 + 0.18
    sign_quad(sign_idx, t(-w / 2, yb, z0), t(w / 2, yb, z0), t(w / 2, yb, z1), t(-w / 2, yb, z1))
    bx_, by_ = at(0, yb + 0.04)
    box("darkmetal", bx_, by_, z0, w, 0.06, 0.65, rot)
    # jars / urns on the counter
    for i in range(4):
        jx, jy = at(-w / 2 + 0.5 + i * 0.6, -d / 2 + 0.05)
        cyl("steel" if i % 2 else "plastic_white", (jx, jy, 1.0), (jx, jy, 1.0 + R.uniform(0.25, 0.4)), 0.13, n=6)
    coll(cx, cy, rot, w + 0.1, d, h)


def umbrella_table(x, y, col="plastic_red"):
    cyl("plastic_white", (x, y, 0), (x, y, 0.72), 0.06, n=5, caps=False)
    cyl("plastic_white", (x, y, 0.72), (x, y, 0.75), 0.45, n=10)
    cyl("steel", (x, y, 0.75), (x, y, 2.3), 0.025, n=4, caps=False)
    cyl(col, (x, y, 2.05), (x, y, 2.55), 1.3, 0.05, n=8, caps=True)
    for k in range(3):
        a = k * 2.094 + 0.4
        px, py = x + math.cos(a) * 0.8, y + math.sin(a) * 0.8
        box(col, px, py, 0, 0.42, 0.42, 0.44, a)
        bx_, by_ = px + math.cos(a) * 0.19, py + math.sin(a) * 0.19
        box(col, bx_, by_, 0.44, 0.05, 0.42, 0.42, a)


def hedge(x0, x1, y, w=0.8, h=0.9, along_road=True):
    n = max(1, int(abs(x1 - x0) / 6))
    for i in range(n):
        a = x0 + (x1 - x0) * i / n; b = x0 + (x1 - x0) * (i + 1) / n
        yc = ry((a + b) / 2) + y if along_road else y
        box("hedge", (a + b) / 2, yc, 0.12, abs(b - a) - 0.05, w, h)


def footpath(x0, x1, side, width, seg=6.0):
    """raised paver footpath with painted kerb, following the road; side=+1 north, -1 south"""
    n = max(1, int(math.ceil((x1 - x0) / seg)))
    for i in range(n):
        a = x0 + (x1 - x0) * i / n; b = x0 + (x1 - x0) * (i + 1) / n
        ya, yb = ry(a), ry(b)
        i0, o0 = ya + side * FP_IN, ya + side * (FP_IN + width)
        i1, o1 = yb + side * FP_IN, yb + side * (FP_IN + width)
        z = 0.15
        q = [(a, i0, z), (b, i1, z), (b, o1, z), (a, o0, z)]
        face("paver", q if side > 0 else q[::-1])
        # kerb (road-side face + top band)
        k0, k1 = ya + side * FP_IN, yb + side * FP_IN
        face("kerb", [(a, k0, 0.0), (b, k1, 0.0), (b, k1, z), (a, k0, z)], [(a / 2, 0), (b / 2, 0), (b / 2, 0.1), (a / 2, 0.1)])
        face("kerb", [(a, k0, z + 0.002), (b, k1, z + 0.002), (b, k1 + side * 0.2, z + 0.002), (a, k0 + side * 0.2, z + 0.002)],
             [(a / 2, 0), (b / 2, 0), (b / 2, 0.1), (a / 2, 0.1)])
        # back face
        face("concrete", [(a, o0, 0), (b, o1, 0), (b, o1, z), (a, o0, z)])
    for xe in (x0, x1):                       # end caps
        y0 = ry(xe)
        face("concrete", [(xe, y0 + side * FP_IN, 0), (xe, y0 + side * (FP_IN + width), 0), (xe, y0 + side * (FP_IN + width), 0.15), (xe, y0 + side * FP_IN, 0.15)])


def lawn(x0, x1, y0, y1, m="grass", z=0.08):
    face(m, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)])


# =================================================================== LAYOUT
# ---- footpaths both sides (keep the N-S road junction at local x ~ -3..5 on the south side open)
footpath(-80, 2.5, +1, 2.6)            # north: west wing + stairs forecourt
footpath(12, 80, +1, 2.8)              # north: east of TP wedge / Tech Park 2
footpath(-80, -4.5, -1, 3.0)           # south: west of the N-S road
footpath(6.0, 80, -1, 3.0)             # south: east of the N-S road (Vendhar Square side)

# ---- TP STAIRS forecourt (recess in TP south face, local x -32..2)
SX0, SX1 = -27.0, -4.0                 # stair flight 23 m wide: spans nearly the whole entrance block (photo)
Y0, Y1 = 5.2, 12.2                     # stair run
NST = 18
RISE = 0.16
# forecourt slab between footpath and stairs
yf = ry(-15) + FP_IN + 2.6
face("paver", [(-32, yf, 0.15), (2.5, yf, 0.15), (2.5, Y0, 0.15), (-32, Y0, 0.15)])
for i in range(NST):
    y = Y0 + (Y1 - Y0) * i / NST
    dy = (Y1 - Y0) / NST
    box("concrete", (SX0 + SX1) / 2, y + (Y1 - y) / 2, 0.15 + i * RISE - 0.001, SX1 - SX0, Y1 - y, RISE)
TOPZ = 0.15 + NST * RISE
box("granite", (SX0 + SX1) / 2 - 3, Y1 + 0.9, 0.0, SX1 - SX0 + 14, 1.8, TOPZ, mtop="granite")   # entrance landing
for hx in (SX0 + 0.3, (SX0 + SX1) / 2, SX1 - 0.3):                    # handrails (OSM handrail=yes)
    posts = []
    for i in range(0, 5):
        t = i / 4
        y = Y0 + 0.2 + (Y1 - Y0 - 0.4) * t
        z = 0.15 + (y - Y0) / (Y1 - Y0) * NST * RISE
        cyl("steel", (hx, y, z), (hx, y, z + 0.95), 0.03, n=4, caps=False)
        posts.append((hx, y, z + 0.95))
    cyl("steel", posts[0], posts[-1], 0.035, n=5, caps=False)
coll((SX0 + SX1) / 2, (Y0 + Y1) / 2 + 0.6, 0, SX1 - SX0, Y1 - Y0 + 1.2, 1.2)

# west flank: stepped terracotta-brick flower terraces
for i, (ya, yb, h) in enumerate(((Y0, Y0 + 2.4, 0.7), (Y0 + 2.4, Y0 + 4.8, 1.6), (Y0 + 4.8, Y1 + 0.2, 2.6))):
    box("brick", -29.6, (ya + yb) / 2, 0.0, 5.2, yb - ya, h, mtop="flowers")
    coll(-29.6, (ya + yb) / 2, 0, 5.2, yb - ya, h)
for i in range(2):
    blob("flowers", (-31 + i * 2.6, Y0 + 3.6, 1.75), (0.9, 0.8, 0.5), seg=6, rings=4)
    blob("flowers", (-31 + i * 2.6, Y0 + 1.2, 0.85), (0.9, 0.7, 0.4), seg=6, rings=4)
# east flank: sloped lawn embankment (photo: grass slope right of the stairs)
EX0, EX1 = -4.0, 2.5
e = [(EX0, Y0, 0.15), (EX1, Y0, 0.15), (EX1, Y1, TOPZ), (EX0, Y1, TOPZ)]
face("grass", e)
face("concrete", [(EX1, Y0, 0), (EX1, Y1, 0), (EX1, Y1, TOPZ), (EX1, Y0, 0.15)])
face("concrete", [(EX0, Y1, 0), (EX0, Y0, 0), (EX0, Y0, 0.15), (EX0, Y1, TOPZ)])
for i in range(3):
    blob("flowers", (-2.8 + i * 2.2, Y0 + 2.5 + i * 0.8, 0.15 + (2.5 + i * 0.8) / (Y1 - Y0) * NST * RISE + 0.25), (0.8, 0.7, 0.35), seg=6, rings=3)
coll((EX0 + EX1) / 2, (Y0 + Y1) / 2, 0, EX1 - EX0, Y1 - Y0, 1.5)

# "#SRM" big black letters on a granite plinth at the foot of the stairs (photo reference)
FONTS = ["/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf"]


def text3d(txt, m, x0, y, z0, cap_h, depth, add=True):
    """bold serif text -> mesh triangles appended to BUF[m]; text runs along +X, front faces -Y, baseline at z0.
    Returns the advance width (m)."""
    cu = bpy.data.curves.new("txt", "FONT"); cu.body = txt
    for f in FONTS:
        if os.path.exists(f):
            cu.font = bpy.data.fonts.load(f); break
    cu.size = cap_h / 0.66                      # cap height of Times Bold ~0.66 em
    cu.extrude = depth / 2; cu.resolution_u = 4; cu.fill_mode = "BOTH"
    ob = bpy.data.objects.new("txt", cu); bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    xs = [v.co.x for v in me.vertices]
    for poly in (me.polygons if add else []):
        # rotate +90 deg about X: (x, y, z) -> (x, -z, y), then translate
        pts = [(x0 - min(xs) + me.vertices[i].co.x, y - me.vertices[i].co.z, z0 + me.vertices[i].co.y) for i in poly.vertices]
        face(m, pts)
    w = max(xs) - min(xs)
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
    return w


txt = "#SRM"
py = Y0 - 0.75
CAP = 2.0
HASH_W = text3d("#", "white", 0, 0, 0, CAP, 0.25, add=False)
SRM_W = text3d("SRM", "black", 0, 0, 0, CAP, 0.25, add=False)
GAP = 0.35
tw = HASH_W + GAP + SRM_W
px0 = -15.5 - tw / 2
box("granite", -15.5, py, 0.15, tw + 1.2, 1.0, 0.35)
text3d("#", "white", px0, py, 0.5, CAP, 0.25)
text3d("SRM", "black", px0 + HASH_W + GAP, py, 0.5, CAP, 0.25)
coll(-15.5, py, 0, tw + 1.2, 1.0, 2.6)
# low bollards keeping vehicles off the forecourt
for bx_ in np.arange(-31, 2.6, 2.2):
    if abs(bx_ + 15.5) > tw / 2 + 0.9:
        bollard(float(bx_), ry(float(bx_)) + FP_IN + 0.35)

# ---- NORTH side, west wing front (local x -80..-33; TP west wing face at y ~5)
for x in np.arange(-76, -34, 9.0):
    tree(float(x), ry(float(x)) + FP_IN + 1.3, h=R.uniform(7, 9), spread=R.uniform(2.6, 3.4), leaves="leaves2")
for x in np.arange(-71.5, -36, 9.0):
    lamp(float(x), ry(float(x)) + FP_IN + 0.4, -math.pi / 2)
# two-wheelers nose-in along the TP west wing (photo 2)
bcols = ["bike_black", "bike_red", "bike_blue", "bike_grey", "bike_black", "bike_grey"]
for i, x in enumerate(np.arange(-74, -35, 1.05)):
    if any(abs(x - t_) < 1.2 for t_ in np.arange(-76, -34, 9.0)):
        continue
    bike(float(x) + R.uniform(-0.1, 0.1), ry(float(x)) + FP_IN + 1.6, math.pi / 2 + R.uniform(-0.25, 0.25), bcols[i % 6])
# far west: lawn and palms (beyond TP's west edge, local x < -55)
lawn(-80, -56, ry(-68) + FP_IN + 2.7, 14)
for (px, py_) in ((-78, 8), (-70, 11), (-62, 7.5)):
    palm(px, py_, R.uniform(6.5, 8))

# ---- NORTH side, east (x 12..80): TP east wing (face y~8.5), gap, Tech Park 2 (face y~11)
lawn(12, 80, ry(40) + FP_IN + 2.85, 8.2)
hedge(12, 26, FP_IN + 3.4, w=0.7, h=0.8)
red_x = 16.0
for sx in (red_x - 1.3, red_x + 1.3):
    box("darkmetal", sx, 5.6, 0, 0.12, 0.12, 1.3)
sign_quad(5, (red_x - 1.6, 5.53, 1.3), (red_x + 1.6, 5.53, 1.3), (red_x + 1.6, 5.53, 3.3), (red_x - 1.6, 5.53, 3.3))
box("kiosk_red", red_x, 5.66, 1.3, 3.2, 0.2, 2.0)
coll(red_x, 5.6, 0, 3.4, 0.4, 3.3)
for x in np.arange(29.5, 62, 1.1):           # bikes in front of Tech Park 2
    i = int(x * 3)
    bike(float(x), ry(float(x)) + FP_IN + 3.9, math.pi / 2 + R.uniform(-0.25, 0.25), bcols[i % 6])
for x in (22.0, 66.0, 74.0):
    tree(x, ry(x) + FP_IN + 4.2, h=R.uniform(7, 9), spread=3.0, leaves="leaves")
for x in (27.0, 63.5, 79.0):
    palm(x, 9.0, R.uniform(6.5, 8))
for x in np.arange(16, 80, 14.0):
    lamp(float(x), ry(float(x)) + FP_IN + 0.4, -math.pi / 2)

# ---- SOUTH side, west of the N-S road (x -80..-5): tree belt with benches facing the stairs
lawn(-80, -4.5, -11.3, ry(-40) - FP_IN - 3.0, z=0.07)
for x in np.arange(-77, -6, 8.5):
    tree(float(x), ry(float(x)) - FP_IN - 5.2, h=R.uniform(7.5, 10), spread=R.uniform(3.0, 4.0), leaves="leaves" if int(x) % 2 else "leaves2")
for x in np.arange(-73, -6, 17.0):
    lamp(float(x), ry(float(x)) - FP_IN - 0.4, math.pi / 2, double=False)
for x in np.arange(-68.5, -8, 8.5):
    if int(x) % 3 == 0:
        dustbin(float(x) + 1.6, ry(float(x)) - FP_IN - 2.6)
    bench(float(x) + 4.25, ry(float(x)) - FP_IN - 2.4, 0.0)
hedge(-80, -5, -10.6, w=0.8, h=0.9, along_road=False)

# ---- SOUTH side, east of the N-S road: food kiosks at the north end of Vendhar Square (x ~8..46)
KIOSKS = [("kiosk_red", 0), ("kiosk_teal", 1), ("kiosk_yellow", 2), ("kiosk_cream", 4), ("kiosk_teal", 3), ("kiosk_yellow", 0)]
kx = 9.0
for i, (body, sidx) in enumerate(KIOSKS):
    w = 3.4 if i % 2 == 0 else 3.0
    xm = kx + w / 2
    kiosk(xm, ry(26) - FP_IN - 3.0 - 4.2, math.pi, body, sidx, w=w)
    kx += w + 0.5
# paved seating apron in front of the kiosks, umbrella tables
ya = ry(26) - FP_IN - 3.0
face("paver", [(8.5, ya - 3.2, 0.12), (kx, ya - 3.2, 0.12), (kx, ya, 0.12), (8.5, ya, 0.12)])
for i, x in enumerate(np.arange(11.5, kx - 1, 5.2)):
    umbrella_table(float(x), float(ya) - 1.6, "plastic_red" if i % 2 else "kiosk_yellow")
# scooters parked between road and kiosks
for x in np.arange(kx + 1.0, kx + 14, 1.05):
    i = int(x * 7)
    bike(float(x), ry(float(x)) - FP_IN - 1.5, -math.pi / 2 + R.uniform(-0.3, 0.3), bcols[i % 6])
# east of the kiosks: tree belt, lamps, benches (along the park 748948564)
lawn(kx + 0.5, 80, -8.9, ry(60) - FP_IN - 3.0, z=0.07)
for x in np.arange(kx + 16, 80, 9.0):
    tree(float(x), ry(float(x)) - FP_IN - 5.0, h=R.uniform(7.5, 10), spread=R.uniform(3.0, 3.8), leaves="leaves2" if int(x) % 2 else "leaves")
for x in np.arange(10, 80, 17.0):
    lamp(float(x), ry(float(x)) - FP_IN - 0.4, math.pi / 2)
for x in np.arange(kx + 20, 78, 9.0):
    bench(float(x), ry(float(x)) - FP_IN - 2.4, 0.0)
dustbin(kx + 0.6, ry(kx) - FP_IN - 2.5)
dustbin(8.0, ry(8.0) - FP_IN - 2.5)

# ---- green campus direction sign at the N-S road junction (south-west corner)
gx, gy = -6.0, ry(-6) - FP_IN - 1.0
box("steel", gx - 1.0, gy, 0, 0.1, 0.1, 2.9); box("steel", gx + 1.0, gy, 0, 0.1, 0.1, 2.9)
sign_quad(6, (gx - 1.25, gy - 0.06, 2.35), (gx + 1.25, gy - 0.06, 2.35), (gx + 1.25, gy - 0.06, 2.85), (gx - 1.25, gy - 0.06, 2.85))
sign_quad(7, (gx - 1.25, gy - 0.06, 1.75), (gx + 1.25, gy - 0.06, 1.75), (gx + 1.25, gy - 0.06, 2.25), (gx - 1.25, gy - 0.06, 2.25))
box("darkmetal", gx, gy + 0.02, 1.75, 2.5, 0.06, 1.1)
coll(gx, gy, 0, 2.4, 0.3, 2.9)

# =================================================================== build meshes
objs = []
for mname, b in BUF.items():
    me = bpy.data.meshes.new("tpa_" + mname)
    me.from_pydata(b["v"], [], b["f"])
    uvl = me.uv_layers.new(name="UVMap")
    uv = np.array(b["uv"], float).ravel()
    uvl.data.foreach_set("uv", uv)
    me.materials.append(MATS[mname])
    me.validate(); me.update()
    for p in me.polygons:
        p.use_smooth = mname in ("leaves", "leaves2", "hedge", "bark", "steel", "tyre")
    ob = bpy.data.objects.new("tpa_" + mname, me)
    bpy.context.scene.collection.objects.link(ob)
    objs.append(ob)

REFS = [
    "https://commons.wikimedia.org/wiki/File:SRM_Tech_Park_Chennai.jpg",
    "https://commons.wikimedia.org/wiki/File:SRM_Tech_Park.jpg",
    "https://commons.wikimedia.org/wiki/File:Tech_Park.jpg",
    "https://jc8223.github.io/SrmExplorer/",
    "https://medium.com/elucidationtoday/life-of-an-engineer-at-srm-institute-of-science-and-technology-d6db566ca97b",
    "https://www.mappls.com/place-my+cake+valley-vendhar+square-srm+ktr+campus-srm+nagar-potheri-kattankulathur-tamil+nadu-603203-RJ9Z0F",
    "https://www.openstreetmap.org/way/35460675",
    "https://www.openstreetmap.org/way/188582613",
]
NOTES = ("TP Avenue = the SRM Auditorium Road stretch (OSM 35460675) in front of SRM Tech Park & Tech Park 2, local x -80..80 "
         "(map x ~57..217), plus the TP Stairs forecourt. Dressing only: footpaths with kerbs, TP grand stairs (top landing z~3.0 m, "
         "local x -23.5..-6.5, y 5.2..13), brick flower terraces, lawn slope, #SRM letters, kiosks (north end of Vendhar Square), "
         "trees, palms, lamps, benches, two-wheelers, signs. Road asphalt (4 m) and the N-S road junction at local x~0 south are left "
         "open. Kiosk names/count, benches, bollards are plausible guesses; stairs/#SRM/planters/bikes are from photos. "
         "The integrator may want to suppress osm_world's generated roadside houses along SRM Auditorium Road here.")

if "--norender" not in sys.argv:
    export(objs, LID, "TP Avenue", (AX, AY, ROT), COLL, replaces_osm_ids=[], notes=NOTES, references=REFS)

# =================================================================== previews
if "--noprev" not in sys.argv:
    prev = os.path.join(GAME, "source_assets", "ref", LID, "previews")
    # visual-only stand-ins for the game's road strip (not exported)
    rm = pbr("prev_asphalt", (0.16, 0.16, 0.17), 0.9)
    for i in range(len(ROAD_L) - 1):
        (xa, ya_), (xb, yb_) = ROAD_L[i], ROAD_L[i + 1]
        if xb < -95 or xa > 95:
            continue
        me = bpy.data.meshes.new("rd"); me.from_pydata([(xa, ya_ - 2, 0.03), (xb, yb_ - 2, 0.03), (xb, yb_ + 2, 0.03), (xa, ya_ + 2, 0.03)], [], [[0, 1, 2, 3]])
        me.materials.append(rm); o = bpy.data.objects.new("rd", me); bpy.context.scene.collection.objects.link(o)
    me = bpy.data.meshes.new("rd2"); me.from_pydata([(-2, -70, 0.03), (2, -70, 0.03), (2, 0, 0.03), (-2, 0, 0.03)], [], [[0, 1, 2, 3]])
    me.materials.append(rm); o = bpy.data.objects.new("rd2", me); bpy.context.scene.collection.objects.link(o)
    # stand-in block for Tech Park (grey, preview only) so the stairs read in context
    bm = pbr("prev_tp", (0.85, 0.75, 0.2), 0.6)
    for (x0, x1, y0, y1) in ((-54.5, -33.8, 5.2, 40), (-32, 3, 13.4, 40), (11.4, 19.6, 8.5, 30), (28.2, 62, 11.2, 50)):
        me = bpy.data.meshes.new("tp")
        v = [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0), (x0, y0, 20), (x1, y0, 20), (x1, y1, 20), (x0, y1, 20)]
        me.from_pydata(v, [], [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7]])
        me.materials.append(bm); o = bpy.data.objects.new("tp", me); bpy.context.scene.collection.objects.link(o)
    vs = bpy.context.scene.view_settings
    vs.view_transform = "Standard"; vs.exposure = -1.6
    render_previews(LID, prev, dist=70.0, target_z=2.0)
    # extra close-ups
    from mathutils import Vector
    sc = bpy.context.scene; cam = sc.camera
    shots = {"stairs": ((-12, -4.0, 1.7), (-15, 8, 2.0)), "kiosks": ((2, -3, 1.8), (24, -9, 1.6)), "kiosk_front": ((18, 2.5, 2.2), (18, -8, 2.2)),
             "street_w": ((-5, -1, 1.5), (-60, 2, 1.5)), "street_e": ((-10, 1.0, 1.6), (60, 0, 1.4)),
             "overview": ((-20, -45, 28), (0, 0, 0))}
    for k, (loc, tgt) in shots.items():
        cam.location = loc
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(prev, f"{LID}_{k}.png")
        bpy.ops.render.render(write_still=True)
    print("TRIS", sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons))
