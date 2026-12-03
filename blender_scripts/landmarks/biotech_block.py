"""
Biotech Block / School of Bioengineering — SRM IST Kattankulathur.  Landmark id: biotech_block

Evidence (visual reference only, nothing copied into textures):
  * SRMIST "Structure and Infrastructure" PDF (2019) photo "SRM School of Bio-Engineering": a tall white
    block (~G+9) with horizontal rustication grooves and raised vertical pilasters, full-height RED corner
    fins, a central bowed blue reflective glass curtain wall with silver spandrel bands, white lettering
    "SRM / School of Bio-Engineering" on the glass, a flat portico on round white columns over the entrance
    with a small blue "SRM SCHOOL OF BIOENGINEERING" board, lawn / maroon Alternanthera beds / topiary /
    cycads in front.
  * OSM way 64400114: rectangular east part + a curved west end. Per the photo (and review) the west face is
    built FLAT at the westernmost line (~44 m), glass bay gently bowed 1.6 m, red fins at the outer corners.
Guessed: the north/south/east facades (no photos found) -> white walls with punched blue window bays;
rooftop plant; exact floor count (G+9, rooms up to B7xx confirmed).

Run: Blender -b --factory-startup --python blender_scripts/landmarks/biotech_block.py -- ~/Documents/Game [--preview]
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bmesh
from mathutils import Vector

LID = "biotech_block"
rng = np.random.default_rng(64400114)

# ----------------------------------------------------------------------------------------------- footprint
fp, _ = osm_way(64400114)
fp = fp[:-1] if math.hypot(fp[0][0] - fp[-1][0], fp[0][1] - fp[-1][1]) < 0.1 else fp


def poly_centroid(p):
    a = cx = cy = 0.0
    for i in range(len(p)):
        x0, y0 = p[i]; x1, y1 = p[(i + 1) % len(p)]
        c = x0 * y1 - x1 * y0
        a += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
    return cx / (3 * a), cy / (3 * a)


AX, AY = poly_centroid(fp)
ROT = 0.0                      # long axis is east-west (53 m vs 44 m) -> +X = east
L = to_local(fp, AX, AY, ROT)
# OSM order: N-corner(-27.1,221.2), NE, SE, S-corner(-29.4,177.3), curve S->N ...
xs = [p[0] for p in L]; ys = [p[1] for p in L]
EAST = max(xs); NORTH = max(ys); SOUTH = min(ys)
# curve control points = all points with x left of the S/N corners region (west part), ordered N -> S
curve_pts = sorted([p for p in L if p[0] < EAST - 1.0], key=lambda p: -p[1])
# make sure ends are the two corners on the straight north / south walls
ncorner = max(curve_pts, key=lambda p: (p[1], p[0]))
scorner = min(curve_pts, key=lambda p: (p[1], -p[0]))


def catmull(pts, n=24):
    P = [Vector((2 * pts[0][0] - pts[1][0], 2 * pts[0][1] - pts[1][1]))] + [Vector(p) for p in pts] + \
        [Vector((2 * pts[-1][0] - pts[-2][0], 2 * pts[-1][1] - pts[-2][1]))]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(Vector(pts[-1]))
    return out


def resample(pl, step):
    d = [0.0]
    for i in range(1, len(pl)):
        d.append(d[-1] + (pl[i] - pl[i - 1]).length)
    n = max(2, int(round(d[-1] / step)))
    out = []
    j = 0
    for k in range(n + 1):
        s = d[-1] * k / n
        while j < len(d) - 2 and d[j + 1] < s:
            j += 1
        t = (s - d[j]) / max(1e-9, d[j + 1] - d[j])
        out.append(pl[j].lerp(pl[j + 1], t))
    return out, d[-1]


# smooth the hand-traced OSM curve a little (simple 1-2-1 smoothing of interior control points)
cp = curve_pts[:]
sm = [cp[0]] + [((cp[i - 1][0] + 2 * cp[i][0] + cp[i + 1][0]) / 4, (cp[i - 1][1] + 2 * cp[i][1] + cp[i + 1][1]) / 4)
                for i in range(1, len(cp) - 1)] + [cp[-1]]
# Review feedback + photo: the main (west) facade is essentially FLAT and ~44 m wide, with only the central glass
# bay gently bowed (~1.5 m).  The OSM curve is treated as approximate: the west face is a straight line at the
# footprint's westernmost x, spanning the full north-south extent; the glass bay bulges out by BULGE.
XW = min(xs)
GLASS_HALF = 8.0                   # half width of the curtain wall (photo: glass ~37 % of the facade width)
CLAD_HALF = GLASS_HALF + 1.4       # grey aluminium strips either side
BULGE = 1.6
_W = NORTH - SOUTH
_pts = []
for k in range(int(round(_W)) * 2 + 1):
    sy = _W * k / (int(round(_W)) * 2)
    t = abs(sy - _W / 2) / GLASS_HALF
    bx = BULGE * math.cos(t * math.pi / 2) ** 1.2 if t < 1 else 0.0     # gentle convex arc, 0 at the bay edges
    _pts.append(Vector((XW - bx, NORTH - sy)))
CURVE, CURVE_LEN = resample(_pts, 1.0)                  # N -> S, ~1 m segments
NE = Vector((EAST, NORTH)); SE = Vector((EAST, SOUTH))
# CCW outline: SE -> NE -> N corner -> curve (N->S) -> S corner -> SE
OUTLINE = [SE, NE] + CURVE
MID = CURVE_LEN / 2


def curve_at(s):
    """point + outward normal on the front curve at arc length s (from the north corner)."""
    s = max(0.0, min(CURVE_LEN - 1e-6, s))
    seg = CURVE_LEN / (len(CURVE) - 1)
    i = min(int(s / seg), len(CURVE) - 2)
    t = s / seg - i
    p = CURVE[i].lerp(CURVE[i + 1], t)
    d = (CURVE[i + 1] - CURVE[i]).normalized()
    return p, Vector((d.y, -d.x)), d


# ----------------------------------------------------------------------------------------------- heights
GF = 4.5          # ground floor height
FH = 3.6          # typical floor
NF = 10           # G + 9
ROOF = GF + FH * (NF - 1)          # 36.9
PARA = ROOF + 1.2                  # wing parapet top
GLASS_TOP = PARA + 1.3             # glass bay rises above the wings (blue coping)


# ----------------------------------------------------------------------------------------------- textures
def vnoise(h, w, cell, seed=0):
    r = np.random.default_rng(seed)
    gh, gw = h // cell + 2, w // cell + 2
    g = r.random((gh, gw))
    yy = np.arange(h) / cell; xx = np.arange(w) / cell
    y0 = yy.astype(int); x0 = xx.astype(int); fy = (yy - y0)[:, None]; fx = (xx - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def fbm(h, w, cell=64, oct=4, seed=0):
    s = np.zeros((h, w)); amp = 1; tot = 0
    for o in range(oct):
        s += amp * vnoise(h, w, max(1, cell >> o), seed + o); tot += amp; amp *= 0.5
    return s / tot


def col(c, h, w):
    return np.ones((h, w, 3)) * np.array(c)[None, None, :]


def tex_white_wall():
    """4 m x 3.6 m tile: off-white render, rustication grooves at floor line and mid-floor, rain streaks."""
    h, w = 256, 256
    n = fbm(h, w, 48, 4, 1)
    img = col((0.90, 0.90, 0.87), h, w) * (0.94 + 0.08 * n)[..., None]
    streak = vnoise(h, w * 4, 8, 7)[:, ::4] * np.linspace(0.6, 1.0, h)[:, None]
    img *= (1 - 0.05 * np.clip(streak - 0.5, 0, 1))[..., None]
    for v0, th, dk in ((0, 6, 0.45), (h // 2, 4, 0.62)):
        img[v0:v0 + th] *= dk
        img[(v0 + th) % h] *= 1.06      # lit lip
    return np.clip(img, 0, 1)


def tex_side():
    """4 m x 3.6 m bay: white wall, punched blue-tinted aluminium window, chajja (sunshade) shadow."""
    h, w = 256, 256
    img = tex_white_wall()
    x0, x1 = int(w * 0.14), int(w * 0.86); y0, y1 = int(h * 0.24), int(h * 0.74)
    g = np.linspace(0.75, 1.15, y1 - y0)[:, None, None]
    glass = col((0.08, 0.18, 0.32), y1 - y0, x1 - x0) * g
    glass += 0.06 * fbm(y1 - y0, x1 - x0, 32, 2, 3)[..., None]
    img[y0:y1, x0:x1] = glass
    fr = (0.80, 0.81, 0.82)
    img[y0:y0 + 4, x0:x1] = fr; img[y1 - 4:y1, x0:x1] = fr
    img[y0:y1, x0:x0 + 4] = fr; img[y0:y1, x1 - 4:x1] = fr
    for xm in (x0 + (x1 - x0) // 3, x0 + 2 * (x1 - x0) // 3):
        img[y0:y1, xm - 2:xm + 2] = fr
    img[y0 + int((y1 - y0) * 0.7) - 2:y0 + int((y1 - y0) * 0.7) + 2, x0:x1] = fr
    img[y1 + 6:y1 + 14, x0 - 10:x1 + 10] = (0.93, 0.93, 0.91)    # chajja lip
    img[y1:y1 + 6, x0 - 10:x1 + 10] *= 0.5                      # its shadow
    img[y0 - 6:y0, x0 - 4:x1 + 4] = (0.86, 0.86, 0.84)          # sill
    return np.clip(img, 0, 1)


def tex_glass():
    """1.5 m x 3.6 m curtain-wall module: reflective blue glass with silver mullions / transom."""
    h, w = 256, 128
    v = np.linspace(0, 1, h)[:, None]
    base = np.array((0.01, 0.07, 0.30))
    sky = np.array((0.12, 0.30, 0.62))
    m = 0.25 + 0.5 * v + 0.25 * (fbm(h, w, 64, 3, 11) - 0.5)
    img = base[None, None, :] * (1 - m[..., None] * 0.4) + sky[None, None, :] * (m[..., None] * 0.35)
    img = np.broadcast_to(img, (h, w, 3)).copy()
    img += 0.05 * (fbm(h, w, 40, 3, 12) - 0.5)[..., None]
    mul = (0.70, 0.73, 0.76)
    img[:, :5] = mul; img[:, -5:] = mul
    img[:6] = mul; img[-3:] = mul
    img[int(h * 0.24):int(h * 0.27)] = mul            # transom
    img[:int(h * 0.24), 5:-5] *= 0.75                 # spandrel zone darker
    return np.clip(img, 0, 1)


def tex_clad():
    """grey aluminium composite panel: 1.2 m x 1.2 m grid."""
    h, w = 128, 128
    img = col((0.66, 0.68, 0.71), h, w) * (0.95 + 0.06 * fbm(h, w, 32, 3, 21))[..., None]
    img[:3] *= 0.55; img[:, :3] *= 0.55
    return np.clip(img, 0, 1)


def tex_red():
    h, w = 128, 128
    img = col((0.78, 0.08, 0.07), h, w) * (0.93 + 0.08 * fbm(h, w, 32, 3, 31))[..., None]
    img[:4] *= 0.6; img[64:66] *= 0.75
    return np.clip(img, 0, 1)


def tex_entrance():
    """ground floor glazing behind the portico: dark tinted glass, doors, aluminium frames. 4 m x 4.5 m."""
    h, w = 256, 256
    v = np.linspace(0, 1, h)[:, None, None]
    img = np.broadcast_to(np.array((0.05, 0.12, 0.18)) * (0.8 + 0.6 * v), (h, w, 3)).copy()
    img += 0.04 * (fbm(h, w, 32, 3, 41) - 0.5)[..., None]
    fr = (0.62, 0.64, 0.66)
    img[:10] = (0.45, 0.45, 0.44)                         # plinth
    for x in (0, w // 2):
        img[:, x:x + 5] = fr
    img[int(h * 0.62):int(h * 0.62) + 5] = fr
    img[-8:] = fr
    img[10:int(h * 0.62), w // 4 - 2:w // 4 + 2] = fr     # door split
    img[10:int(h * 0.62), 3 * w // 4 - 2:3 * w // 4 + 2] = fr
    return np.clip(img, 0, 1)


def tex_ground_side():
    """ground floor of N/S/E sides: 4 m x 4.5 m, windows + grey plinth."""
    h, w = 256, 256
    img = tex_white_wall()
    img[:22] = (0.52, 0.52, 0.50)
    img[:22] *= (0.95 + 0.08 * fbm(22, w, 8, 2, 51))[..., None]
    y0, y1 = int(h * 0.25), int(h * 0.72); x0, x1 = int(w * 0.18), int(w * 0.82)
    img[y0:y1, x0:x1] = (0.14, 0.24, 0.33)
    img[y0:y1, x0:x1] *= np.linspace(0.8, 1.2, y1 - y0)[:, None, None]
    fr = (0.80, 0.81, 0.82)
    img[y0:y0 + 4, x0:x1] = fr; img[y1 - 4:y1, x0:x1] = fr; img[y0:y1, x0:x0 + 4] = fr; img[y0:y1, x1 - 4:x1] = fr
    img[y0:y1, (x0 + x1) // 2 - 2:(x0 + x1) // 2 + 2] = fr
    for xb in range(x0 + 12, x1 - 6, 14):                 # MS grille
        img[y0:y1, xb:xb + 2] *= 0.6
    return np.clip(img, 0, 1)


def tex_roof():
    h, w = 256, 256
    n = fbm(h, w, 64, 5, 61)
    img = col((0.60, 0.58, 0.55), h, w) * (0.85 + 0.25 * n)[..., None]
    img[(np.arange(h) % 32) < 1] *= 0.8
    img[:, (np.arange(w) % 32) < 1] *= 0.8
    stain = np.clip(fbm(h, w, 96, 3, 62) - 0.55, 0, 1) * 1.5
    img *= (1 - 0.35 * stain)[..., None]
    return np.clip(img, 0, 1)


def tex_pavers():
    """interlocking grey/red cement pavers, 2 m tile."""
    h, w = 256, 256
    img = col((0.62, 0.60, 0.57), h, w) * (0.9 + 0.12 * fbm(h, w, 32, 3, 71))[..., None]
    yy, xx = np.mgrid[0:h, 0:w]
    bw, bh = 32, 16
    off = ((yy // bh) % 2) * (bw // 2)
    joint = ((yy % bh) < 1) | (((xx + off) % bw) < 1)
    cell = ((yy // bh) * 7 + (xx + off) // bw * 13) % 5
    img[cell == 0] *= np.array((1.05, 0.85, 0.80))
    img[joint] *= 0.6
    return np.clip(img, 0, 1)


def tex_lawn():
    h, w = 256, 256
    n = fbm(h, w, 48, 5, 81)
    img = np.stack([0.20 + 0.10 * n, 0.42 + 0.14 * n, 0.12 + 0.05 * n], -1)
    img *= (0.9 + 0.2 * np.random.default_rng(3).random((h, w)))[..., None]
    return np.clip(img, 0, 1)


def tex_bed():
    """maroon Alternanthera bedding with a little green."""
    h, w = 128, 128
    n = fbm(h, w, 16, 4, 91)
    r = np.random.default_rng(4).random((h, w))
    img = np.stack([0.32 + 0.12 * n, 0.07 + 0.05 * n, 0.12 + 0.06 * n], -1) * (0.75 + 0.4 * r)[..., None]
    g = (fbm(h, w, 24, 3, 92) > 0.62)
    img[g] = np.array((0.25, 0.42, 0.14)) * (0.8 + 0.3 * r[g])[:, None]
    return np.clip(img, 0, 1)


def tex_leaf():
    h, w = 128, 128
    n = fbm(h, w, 12, 4, 101)
    r = np.random.default_rng(5).random((h, w))
    img = np.stack([0.10 + 0.10 * n, 0.30 + 0.18 * n, 0.07 + 0.05 * n], -1) * (0.7 + 0.5 * r)[..., None]
    return np.clip(img, 0, 1)


MAT = {}


def M(key):
    return MAT[key]


def build_materials():
    MAT["white"] = pbr("bt_white", rough=0.85, image=make_image("bt_white_wall", tex_white_wall()))
    MAT["side"] = pbr("bt_side", rough=0.7, image=make_image("bt_side_bay", tex_side()))
    MAT["glass"] = pbr("bt_glass", rough=0.18, metal=0.15, image=make_image("bt_curtain_glass", tex_glass()))
    MAT["clad"] = pbr("bt_clad", rough=0.4, metal=0.5, image=make_image("bt_acp_clad", tex_clad()))
    MAT["red"] = pbr("bt_red", rough=0.6, image=make_image("bt_red_fin", tex_red()))
    MAT["entr"] = pbr("bt_entr", rough=0.2, metal=0.3, image=make_image("bt_entrance", tex_entrance()))
    MAT["gside"] = pbr("bt_gside", rough=0.8, image=make_image("bt_ground_side", tex_ground_side()))
    MAT["roof"] = pbr("bt_roof", rough=0.95, image=make_image("bt_roof", tex_roof()))
    MAT["pave"] = pbr("bt_pave", rough=0.9, image=make_image("bt_pavers", tex_pavers()))
    MAT["lawn"] = pbr("bt_lawn", rough=0.95, image=make_image("bt_lawn", tex_lawn()))
    MAT["bed"] = pbr("bt_bed", rough=0.95, image=make_image("bt_bed", tex_bed()))
    MAT["leaf"] = pbr("bt_leaf", rough=0.9, image=make_image("bt_leaf", tex_leaf()))
    MAT["paint"] = pbr("bt_paint", (0.92, 0.92, 0.90), 0.7)
    MAT["coping"] = pbr("bt_coping", (0.05, 0.12, 0.38), 0.4, 0.3)
    MAT["silver"] = pbr("bt_silver", (0.60, 0.63, 0.67), 0.45, 0.2)
    MAT["signblue"] = pbr("bt_signblue", (0.04, 0.16, 0.55), 0.5)
    MAT["letter"] = pbr("bt_letter", (0.97, 0.97, 0.97), 0.5, emit=(0.25, 0.25, 0.25))
    MAT["kerb_w"] = pbr("bt_kerb_w", (0.88, 0.88, 0.86), 0.8)
    MAT["kerb_k"] = pbr("bt_kerb_k", (0.10, 0.10, 0.10), 0.8)
    MAT["concrete"] = pbr("bt_concrete", (0.66, 0.65, 0.62), 0.9)
    MAT["tank"] = pbr("bt_tank", (0.08, 0.08, 0.09), 0.6)
    MAT["metal"] = pbr("bt_metal", (0.55, 0.57, 0.6), 0.5, 0.6)
    MAT["solar"] = pbr("bt_solar", (0.05, 0.07, 0.15), 0.25, 0.4)
    MAT["trunk"] = pbr("bt_trunk", (0.30, 0.22, 0.15), 0.9)
    MAT["granite"] = pbr("bt_granite", (0.30, 0.29, 0.28), 0.4)


# ----------------------------------------------------------------------------------------------- mesh builder
class MB:
    def __init__(s, name):
        s.name = name; s.v = []; s.f = []; s.uv = []; s.mi = []; s.mats = []

    def mat(s, m):
        if m not in s.mats:
            s.mats.append(m)
        return s.mats.index(m)

    def face(s, pts, uvs, m):
        i0 = len(s.v)
        s.v += [tuple(p) for p in pts]
        s.f.append(list(range(i0, i0 + len(pts))))
        s.uv.append([tuple(u) for u in uvs])
        s.mi.append(s.mat(m))

    def quad(s, a, b, c, d, m, uvs=None):
        s.face([a, b, c, d], uvs or [(0, 0), (1, 0), (1, 1), (0, 1)], m)

    def box(s, c, size, m, rotz=0.0, uvscale=1.0, top=True, bottom=False):
        cx, cy, cz = c; hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        cs, sn = math.cos(rotz), math.sin(rotz)
        P = lambda x, y, z: (cx + x * cs - y * sn, cy + x * sn + y * cs, cz + z)
        v = [P(-hx, -hy, -hz), P(hx, -hy, -hz), P(hx, hy, -hz), P(-hx, hy, -hz),
             P(-hx, -hy, hz), P(hx, -hy, hz), P(hx, hy, hz), P(-hx, hy, hz)]
        k = uvscale
        sx, sy, sz = 2 * hx / k, 2 * hy / k, 2 * hz / k
        s.quad(v[0], v[1], v[5], v[4], m, [(0, 0), (sx, 0), (sx, sz), (0, sz)])
        s.quad(v[1], v[2], v[6], v[5], m, [(0, 0), (sy, 0), (sy, sz), (0, sz)])
        s.quad(v[2], v[3], v[7], v[6], m, [(0, 0), (sx, 0), (sx, sz), (0, sz)])
        s.quad(v[3], v[0], v[4], v[7], m, [(0, 0), (sy, 0), (sy, sz), (0, sz)])
        if top:
            s.quad(v[4], v[5], v[6], v[7], m, [(0, 0), (sx, 0), (sx, sy), (0, sy)])
        if bottom:
            s.quad(v[3], v[2], v[1], v[0], m, [(0, 0), (sx, 0), (sx, sy), (0, sy)])

    def cyl(s, c, r, h, m, n=10, top=True, r2=None):
        r2 = r if r2 is None else r2
        cx, cy, cz = c
        for i in range(n):
            a0 = 2 * math.pi * i / n; a1 = 2 * math.pi * (i + 1) / n
            p0 = (cx + r * math.cos(a0), cy + r * math.sin(a0), cz); p1 = (cx + r * math.cos(a1), cy + r * math.sin(a1), cz)
            q0 = (cx + r2 * math.cos(a0), cy + r2 * math.sin(a0), cz + h); q1 = (cx + r2 * math.cos(a1), cy + r2 * math.sin(a1), cz + h)
            s.quad(p0, p1, q1, q0, m, [(i / n, 0), ((i + 1) / n, 0), ((i + 1) / n, 1), (i / n, 1)])
        if top:
            s.face([(cx + r2 * math.cos(2 * math.pi * i / n), cy + r2 * math.sin(2 * math.pi * i / n), cz + h) for i in range(n)],
                   [(0.5 + 0.5 * math.cos(2 * math.pi * i / n), 0.5 + 0.5 * math.sin(2 * math.pi * i / n)) for i in range(n)], m)

    def blob(s, c, rx, ry, rz, m, seed=0):
        """low-poly ellipsoid crown (icosphere-ish via UV sphere 8x5)."""
        r = np.random.default_rng(seed)
        nu, nv = 8, 5
        pts = {}
        for j in range(nv + 1):
            th = math.pi * j / nv
            for i in range(nu):
                ph = 2 * math.pi * i / nu
                j_ = 1 + 0.12 * (r.random() - 0.5) if 0 < j < nv else 1
                pts[(i, j)] = (c[0] + rx * j_ * math.sin(th) * math.cos(ph), c[1] + ry * j_ * math.sin(th) * math.sin(ph), c[2] - rz * math.cos(th))
        for j in range(nv):
            for i in range(nu):
                a, b = pts[(i, j)], pts[((i + 1) % nu, j)]
                cc, d = pts[((i + 1) % nu, j + 1)], pts[(i, j + 1)]
                uv = [(i / 2, j / 2), ((i + 1) / 2, j / 2), ((i + 1) / 2, (j + 1) / 2), (i / 2, (j + 1) / 2)]
                if j == 0:
                    s.face([a, cc, d], [uv[0], uv[2], uv[3]], m)
                elif j == nv - 1:
                    s.face([a, b, cc], uv[:3], m)
                else:
                    s.quad(a, b, cc, d, m, uv)

    def build(s):
        me = bpy.data.meshes.new(s.name)
        me.from_pydata(s.v, [], s.f)
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for poly, fu in zip(me.polygons, s.uv):
            for li, u in zip(poly.loop_indices, fu):
                uvl.data[li].uv = u
        for m in s.mats:
            me.materials.append(m)
        for poly, mi in zip(me.polygons, s.mi):
            poly.material_index = mi
        me.validate(); me.update()
        ob = bpy.data.objects.new(s.name, me)
        bpy.context.scene.collection.objects.link(ob)
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bm.to_mesh(me); bm.free()
        for p in me.polygons:
            p.use_smooth = False
        return ob


# ----------------------------------------------------------------------------------------------- building
def front_zone(s):
    d = abs(s - MID)
    if d < GLASS_HALF:
        return "glass"
    if d < CLAD_HALF:
        return "clad"
    return "white"


def build_shell():
    b = MB("bt_building")
    # ---- walls: per outline edge, ground floor + upper floors
    n = len(OUTLINE)
    s_acc = 0.0
    curve_s = 0.0
    for i in range(n):
        p0, p1 = OUTLINE[i], OUTLINE[(i + 1) % n]
        seg = (p1 - p0).length
        on_curve = i >= 2 and i < n - 1
        if on_curve:
            zone = front_zone(curve_s + seg / 2)
            curve_s += seg
        else:
            zone = "side"
        u0, u1 = (s_acc, s_acc + seg) if on_curve else (0.0, seg)
        s_acc += seg
        if not on_curve:
            dd = (p1 - p0).normalized(); nn = Vector((dd.y, -dd.x)); ang = math.atan2(dd.y, dd.x)
            k = 8.0
            while k < seg - 2.0:            # raised pilasters every 2 bays (between windows)
                q = p0 + dd * k + nn * 0.18
                b.box((q.x, q.y, PARA / 2 + 0.15), (0.7, 0.36, PARA + 0.3), M("white"), rotz=ang, uvscale=4.0)
                k += 8.0
            q = p0 + dd * (seg / 2) + nn * 0.25    # top cornice + first-floor band
            b.box((q.x, q.y, PARA - 0.25), (seg + 0.5, 0.5, 0.5), M("paint"), rotz=ang)
            b.box((q.x, q.y, GF - 0.1), (seg + 0.3, 0.4, 0.35), M("paint"), rotz=ang)
        P = lambda p, z: (p.x, p.y, z)
        top = GLASS_TOP if zone == "glass" else PARA
        if zone == "glass":
            gm, um, us, gs = M("entr"), M("glass"), 1.5, 4.0
        elif zone == "clad":
            gm, um, us, gs = M("clad"), M("clad"), 1.2, 1.2
        elif zone == "white":
            gm, um, us, gs = M("white"), M("white"), 4.0, 4.0
        else:
            gm, um, us, gs = M("gside"), M("side"), 4.0, 4.0
        if zone == "clad":
            b.quad(P(p0, 0), P(p1, 0), P(p1, top), P(p0, top), um,
                   [(u0 / us, 0), (u1 / us, 0), (u1 / us, top / 1.2), (u0 / us, top / 1.2)])
            continue
        gv = 1.0 if zone != "white" else GF / FH
        b.quad(P(p0, 0), P(p1, 0), P(p1, GF), P(p0, GF), gm, [(u0 / gs, 0), (u1 / gs, 0), (u1 / gs, gv), (u0 / gs, gv)])
        vt = (top - GF) / FH
        b.quad(P(p0, GF), P(p1, GF), P(p1, top), P(p0, top), um, [(u0 / us, 0), (u1 / us, 0), (u1 / us, vt), (u0 / us, vt)])
    # ---- roof slab (fan from centroid; outline is convex-ish so fan is fine) + parapet inner face + cap
    inset = []
    for i in range(n):
        pa, pb, pc = OUTLINE[i - 1], OUTLINE[i], OUTLINE[(i + 1) % n]
        d1 = (pb - pa).normalized(); d2 = (pc - pb).normalized()
        n1 = Vector((d1.y, -d1.x)); n2 = Vector((d2.y, -d2.x))
        nn = (n1 + n2).normalized()
        k = 0.3 / max(0.3, nn.dot(n1))
        inset.append(pb - nn * k)
    c = Vector((0, 0))
    for p in inset:
        c += p
    c /= len(inset)
    for i in range(n):
        a, bb = inset[i], inset[(i + 1) % n]
        b.face([(c.x, c.y, ROOF), (a.x, a.y, ROOF), (bb.x, bb.y, ROOF)],
               [(c.x / 4, c.y / 4), (a.x / 4, a.y / 4), (bb.x / 4, bb.y / 4)], M("roof"))
        # inner parapet face (faces inward -> reverse order)
        b.quad((bb.x, bb.y, ROOF), (a.x, a.y, ROOF), (a.x, a.y, PARA), (bb.x, bb.y, PARA), M("paint"))
        o0, o1 = OUTLINE[i], OUTLINE[(i + 1) % n]
        b.quad((a.x, a.y, PARA), (bb.x, bb.y, PARA), (o1.x, o1.y, PARA), (o0.x, o0.y, PARA), M("concrete"))
    return b


def offset_strip(b, s0, s1, z0, z1, off, m, step=1.0, us=None, cap=True):
    """a strip that follows the front curve between arc lengths s0..s1, offset outward by `off`."""
    k = max(1, int(math.ceil((s1 - s0) / step)))
    prev = None
    for j in range(k + 1):
        s = s0 + (s1 - s0) * j / k
        p, nrm, _ = curve_at(s)
        o = p + nrm * off
        i_ = p + nrm * 0.0
        if prev is not None:
            po, pi_, ps = prev
            u0 = ps / (us or 1); u1 = s / (us or 1)
            vz = (z1 - z0) / (us or 1)
            b.quad((po.x, po.y, z0), (o.x, o.y, z0), (o.x, o.y, z1), (po.x, po.y, z1), m, [(u0, 0), (u1, 0), (u1, vz), (u0, vz)])
            if cap:
                b.quad((pi_.x, pi_.y, z1), (po.x, po.y, z1), (o.x, o.y, z1), (i_.x, i_.y, z1), m)
                b.quad((i_.x, i_.y, z0), (o.x, o.y, z0), (po.x, po.y, z0), (pi_.x, pi_.y, z0), m)
        prev = (o, i_, s)


def build_front_details(b):
    # silver spandrel bands across the curtain wall (photo: 3 bands + blue coping on top)
    for z0, z1 in ((13.0, 14.8), (23.6, 25.4), (33.2, 35.6)):
        offset_strip(b, MID - GLASS_HALF, MID + GLASS_HALF, z0, z1, 0.12, M("silver"))
    offset_strip(b, MID - GLASS_HALF - 0.2, MID + GLASS_HALF + 0.2, GLASS_TOP - 0.9, GLASS_TOP, 0.25, M("coping"))
    # back side + lid of the glass bay where it rises above the parapet (seen from the roof)
    k = int(GLASS_HALF * 2)
    for j in range(k):
        sa = MID - GLASS_HALF + 2 * GLASS_HALF * j / k; sb = MID - GLASS_HALF + 2 * GLASS_HALF * (j + 1) / k
        pa, na, _ = curve_at(sa); pb, nb, _ = curve_at(sb)
        ia, ib = pa - na * 0.4, pb - nb * 0.4
        b.quad((ib.x, ib.y, PARA), (ia.x, ia.y, PARA), (ia.x, ia.y, GLASS_TOP), (ib.x, ib.y, GLASS_TOP), M("paint"))
        b.quad((ia.x, ia.y, GLASS_TOP), (ib.x, ib.y, GLASS_TOP), (pb.x, pb.y, GLASS_TOP), (pa.x, pa.y, GLASS_TOP), M("concrete"))
    for sE in (MID - GLASS_HALF, MID + GLASS_HALF):
        pe, ne, de = curve_at(sE); ie = pe - ne * 0.4
        o = [(pe.x, pe.y, PARA), (ie.x, ie.y, PARA), (ie.x, ie.y, GLASS_TOP), (pe.x, pe.y, GLASS_TOP)]
        b.face(o if sE > MID else o[::-1], [(0, 0), (1, 0), (1, 1), (0, 1)], M("paint"))
    # vertical silver mullion fins every 3 m on the glass
    s = MID - GLASS_HALF
    while s <= MID + GLASS_HALF + 0.01:
        offset_strip(b, s - 0.12, s + 0.12, GF + 0.7, GLASS_TOP - 0.9, 0.18, M("silver"), step=0.3)
        s += 3.0
    # red corner fins at both curve ends (full height, rising above parapet)
    for s_end, sgn in ((0.0, 1), (CURVE_LEN, -1)):
        p, nrm, d = curve_at(s_end + sgn * 1.0)
        ang = math.atan2(d.y, d.x)
        c = p + nrm * 0.15
        b.box((c.x, c.y, (PARA + 2.0) / 2), (2.2, 0.7, PARA + 2.0), M("red"), rotz=ang, uvscale=1.2)
    # raised white pilasters on the wings (2 per wing)
    for s in (5.0, 9.6, CURVE_LEN - 5.0, CURVE_LEN - 9.6):
        offset_strip(b, s - 0.45, s + 0.45, 0.0, PARA + 0.3, 0.3, M("white"), step=0.9, us=4.0)
    # thin floor-line cornices on wings at each floor (gives the grooved look relief)
    for s0, s1 in ((1.4, MID - CLAD_HALF), (MID + CLAD_HALF, CURVE_LEN - 1.4)):
        offset_strip(b, s0, s1, PARA - 0.35, PARA + 0.15, 0.15, M("paint"))


def build_portico(b):
    p, nrm, d = curve_at(MID)
    ang = math.atan2(d.y, d.x)          # d runs N->S along the curve; nrm points west (outward)
    W, D = 15.0, 6.0
    cz0, cz1 = 4.6, 5.3
    c = p + nrm * (D / 2 - 0.6)
    b.box((c.x, c.y, (cz0 + cz1) / 2), (W, D, cz1 - cz0), M("paint"), rotz=ang, bottom=True)
    # fascia upstand + parapet edge on the canopy
    fe = p + nrm * (D - 0.6)
    b.box((fe.x, fe.y, cz1 + 0.25), (W, 0.25, 0.5), M("paint"), rotz=ang)
    for sgn in (-1, 1):
        e = c + d * sgn * (W / 2 - 0.12)
        b.box((e.x, e.y, cz1 + 0.25), (0.25, D, 0.5), M("paint"), rotz=ang)
    # round columns
    for k in (-1, -0.33, 0.33, 1):
        q = p + nrm * (D - 1.2) + d * k * (W / 2 - 1.0)
        b.cyl((q.x, q.y, 0.45), 0.35, cz0 - 0.45, M("paint"), n=12, top=False)
        b.box((q.x, q.y, cz0 - 0.15), (0.95, 0.95, 0.3), M("paint"), rotz=ang)
    # steps (3 risers) + raised granite plinth under the portico
    for i, (dep, hz) in enumerate(((D + 2.4, 0.15), (D + 1.6, 0.30), (D + 0.8, 0.45))):
        q = p + nrm * (dep / 2 - 0.6)
        b.box((q.x, q.y, hz / 2), (W + 2.0 - i * 0.6, dep, hz), M("granite"), rotz=ang, uvscale=2.0)
    # blue name board on the canopy fascia
    fb = p + nrm * (D - 0.6 + 0.16)
    b.box((fb.x, fb.y, cz1 + 0.6), (6.6, 0.1, 0.75), M("signblue"), rotz=ang)
    return p, nrm, d, ang, fb


def text_mesh(body, size, extrude=0.03):
    cu = bpy.data.curves.new("txt", "FONT")
    cu.body = body; cu.size = size; cu.align_x = "CENTER"; cu.align_y = "CENTER"
    cu.extrude = extrude; cu.resolution_u = 2; cu.fill_mode = "BOTH"
    ob = bpy.data.objects.new("txt", cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob); bpy.data.curves.remove(cu)
    verts = [v.co.copy() for v in me.vertices]
    faces = [list(p.vertices) for p in me.polygons]
    bpy.data.meshes.remove(me)
    return verts, faces


def add_text(b, body, size, mapper, m):
    verts, faces = text_mesh(body, size)
    mv = [mapper(v) for v in verts]
    for f in faces:
        b.face([mv[i] for i in f], [(0, 0)] * len(f), m)


def build_signage(b, portico):
    p, nrm, d, ang, fb = portico
    # big lettering wrapped onto the bowed glass (s runs N->S; text x runs left->right seen from outside = S->N?)
    # standing outside facing east, left hand is north.  Curve s increases N->S, so text x -> s = MID + x.
    def on_glass(zc, off):
        def f(v):
            q, nn, _ = curve_at(MID + v.x)
            o = q + nn * (off + v.z)
            return (o.x, o.y, zc + v.y)
        return f
    add_text(b, "SRM", 1.6, on_glass(20.3, 0.16), M("letter"))
    add_text(b, "School of Bio-Engineering", 1.05, on_glass(18.2, 0.16), M("letter"))
    # canopy board text (flat board)
    def on_board(v):
        o = fb + nrm * (0.06 + v.z) + d * v.x
        return (o.x, o.y, 5.3 + 0.6 + v.y)
    add_text(b, "SRM  SCHOOL OF BIOENGINEERING", 0.42, on_board, M("letter"))


def build_roof(b):
    # local rooftop kit (east part = rectangle); lift machine room, stair cabin, water tanks, AC units, solar
    z = ROOF
    b.box((-2.0, 2.0, z + 1.8), (7.0, 5.5, 3.6), M("paint"))
    b.box((-2.0, 2.0, z + 3.75), (7.4, 5.9, 0.3), M("concrete"))
    b.box((10.0, -8.0, z + 1.5), (4.5, 4.0, 3.0), M("paint"))
    b.box((10.0, -8.0, z + 3.15), (4.9, 4.4, 0.3), M("concrete"))
    for i in range(4):     # black Sintex-style tanks on a frame
        x = -1.5 + i * 2.0
        b.cyl((x, 2.0, z + 3.9), 0.85, 1.6, M("tank"), n=12)
    for i in range(3):
        for j in range(2):
            b.box((14.0 + i * 2.2, 10.0 + j * 2.0, z + 0.65), (1.4, 0.8, 1.3), M("metal"))
    for i in range(5):     # tilted PV row
        x = 2.0 + i * 2.6
        b.box((x, 13.0, z + 0.7), (2.2, 6.0, 0.08), M("solar"), rotz=0.0)
    for i in range(5):
        x = 2.0 + i * 2.6
        b.box((x, 13.0, z + 0.35), (0.1, 5.0, 0.7), M("metal"))


def build_landscape(b):
    """apron + front lawn/beds/paths (west of the curved facade) + north access path."""
    # perimeter paving apron (2.2 m) around the building
    n = len(OUTLINE)
    for i in range(n):
        p0, p1 = OUTLINE[i], OUTLINE[(i + 1) % n]
        dd = (p1 - p0).normalized(); nn = Vector((dd.y, -dd.x))
        a, bb = p0 + nn * 2.2, p1 + nn * 2.2
        b.quad((p0.x, p0.y, 0.04), (p1.x, p1.y, 0.04), (bb.x, bb.y, 0.04), (a.x, a.y, 0.04), M("pave"),
               [(p0.x / 2, p0.y / 2), (p1.x / 2, p1.y / 2), (bb.x / 2, bb.y / 2), (a.x / 2, a.y / 2)])
    # front lawn: a band following the curve from 2.2 m to 14 m out, excluding entrance walk
    p, nrm, d = curve_at(MID)
    walk_half = 4.0
    beds = []
    for s0, s1 in ((2.0, MID - walk_half), (MID + walk_half, CURVE_LEN - 2.0)):
        k = int((s1 - s0) / 1.5)
        for j in range(k):
            sa = s0 + (s1 - s0) * j / k; sb = s0 + (s1 - s0) * (j + 1) / k
            qa, na, _ = curve_at(sa); qb, nb, _ = curve_at(sb)
            for r0, r1, mat, zz in ((2.2, 3.4, "bed", 0.12), (3.4, 8.2, "lawn", 0.06), (8.2, 9.4, "bed", 0.12)):
                A, B_, C, D_ = qa + na * r0, qb + nb * r0, qb + nb * r1, qa + na * r1
                sc = 3.0 if mat == "lawn" else 1.5
                b.quad((A.x, A.y, zz), (B_.x, B_.y, zz), (C.x, C.y, zz), (D_.x, D_.y, zz), M(mat),
                       [(A.x / sc, A.y / sc), (B_.x / sc, B_.y / sc), (C.x / sc, C.y / sc), (D_.x / sc, D_.y / sc)])
            # white/black kerb at the lawn edge
            A, B_ = qa + na * 9.4, qb + nb * 9.4
            mk = M("kerb_w") if j % 2 == 0 else M("kerb_k")
            mid_ = (A + B_) / 2; ang = math.atan2((B_ - A).y, (B_ - A).x)
            b.box((mid_.x, mid_.y, 0.12), ((B_ - A).length, 0.2, 0.24), mk, rotz=ang)
    # entrance walk from steps straight out (west) then a path north to the road (y ~ +27 local)
    ang = math.atan2(d.y, d.x)
    w0 = p + nrm * 6.6
    b.box((w0.x - 0.0, w0.y, 0.03), (2 * walk_half, 8.0, 0.06), M("pave"), rotz=ang, uvscale=2.0)
    q = p + nrm * 12.0
    b.box((q.x, (q.y + 30.0) / 2, 0.035), (4.0, 30.0 - q.y + 2, 0.07), M("pave"), uvscale=2.0)
    # plants: topiary trees in the lawn, cycads, low hedges along the apron
    rr = np.random.default_rng(7)
    for j, s in enumerate(list(np.arange(4.0, MID - walk_half - 1, 5.0)) + list(np.arange(MID + walk_half + 2, CURVE_LEN - 3, 5.0))):
        qq, nn, dd = curve_at(s)
        r_out = 4.6 + 2.6 * (j % 2)
        t = qq + nn * r_out
        if j % 3 == 2:      # cycad: low crown of fronds
            for f in range(9):
                a = 2 * math.pi * f / 9 + rr.random() * 0.3
                ln = 1.1 + 0.3 * rr.random()
                base = (t.x, t.y, 0.4)
                tip = (t.x + ln * math.cos(a), t.y + ln * math.sin(a), 0.85 + 0.2 * rr.random())
                side = (-0.18 * math.sin(a), 0.18 * math.cos(a))
                b.face([base, (base[0] + side[0] + 0.5 * (tip[0] - base[0]), base[1] + side[1] + 0.5 * (tip[1] - base[1]), 0.95), tip,
                        (base[0] - side[0] + 0.5 * (tip[0] - base[0]), base[1] - side[1] + 0.5 * (tip[1] - base[1]), 0.95)],
                       [(0, 0), (1, 0), (1, 1), (0, 1)], M("leaf"))
                b.face([base, (base[0] - side[0] + 0.5 * (tip[0] - base[0]), base[1] - side[1] + 0.5 * (tip[1] - base[1]), 0.95), tip,
                        (base[0] + side[0] + 0.5 * (tip[0] - base[0]), base[1] + side[1] + 0.5 * (tip[1] - base[1]), 0.95)],
                       [(0, 0), (1, 0), (1, 1), (0, 1)], M("leaf"))
            b.cyl((t.x, t.y, 0.0), 0.25, 0.45, M("trunk"), n=6)
        else:               # clipped Ficus topiary: slim trunk + egg-shaped crown
            h = 2.6 + rr.random() * 1.4
            b.cyl((t.x, t.y, 0.0), 0.08, h * 0.45, M("trunk"), n=5, top=False)
            b.blob((t.x, t.y, h * 0.45 + h * 0.3), 0.7 + 0.2 * rr.random(), 0.7 + 0.2 * rr.random(), h * 0.32, M("leaf"), seed=j)
    # low hedge boxes flanking the entrance walk
    for sgn in (-1, 1):
        hq = p + nrm * 6.0 + d * sgn * (walk_half + 0.5)
        b.box((hq.x, hq.y, 0.4), (0.8, 7.0, 0.8), M("leaf"), rotz=ang, uvscale=1.0)


def build_colliders():
    cols = [[(XW + EAST) / 2, (NORTH + SOUTH) / 2, 0.0, (EAST - XW) / 2, (NORTH - SOUTH) / 2, PARA],
            [XW - BULGE / 2, (NORTH + SOUTH) / 2, 0.0, BULGE / 2 + 0.05, GLASS_HALF * 0.8, PARA]]
    p, nrm, d = curve_at(MID)          # portico columns line
    q = p + nrm * 4.8
    cols.append([q.x, q.y, math.atan2(d.y, d.x), 7.5, 0.6, 5.3])
    return cols


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    build_materials()
    b = build_shell()
    build_front_details(b)
    portico = build_portico(b)
    build_signage(b, portico)
    build_roof(b)
    bld = b.build()
    lnd = MB("bt_landscape"); build_landscape(lnd); land = lnd.build()
    objs = [bld, land]
    cols = build_colliders()
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
    print("BT tris", tris, "anchor", AX, AY, "curve len", CURVE_LEN, "ROOF", ROOF)
    export(objs, LID, "Biotech Block", anchor=(AX, AY, ROT), colliders=cols, replaces_osm_ids=[64400114],
           notes=("School of Bioengineering (Biotech Block), SRM KTR. G+9 (~10 floors, roof 36.9 m, parapet 38.1 m, glass bay 39.4 m). "
                  "OSM's curved west end treated as approximate: west face built FLAT (~44 m) at the footprint's westernmost line, as in the photo, with a gently bowed (1.6 m) central blue reflective curtain wall with silver bands and "
                  "'SRM School of Bio-Engineering' lettering, white grooved wings with pilasters, full-height red corner fins, "
                  "columned portico + blue name board, front lawn/maroon beds/topiary. Main facade matches SRMIST photo; "
                  "N/S/E facades, rooftop plant and exact floor count are educated guesses."),
           references=["https://webstor.srmist.edu.in/web_assets/srm_mainsite/files/2019/structure-and-infrastructure.pdf",
                       "https://www.openstreetmap.org/way/64400114"])
    if "--preview" in sys.argv:
        od = os.path.join(GAME, "source_assets", "ref", LID, "previews")
        render_previews(LID, od, dist=75.0, target_z=14.0)
        sc = bpy.context.scene; cam = sc.camera
        for nm, loc, tgt in (("photo_match", (-88.0, -20.0, 1.7), (-28.0, -2.0, 17.0)),
                             ("front_nw", (-60.0, 45.0, 6.0), (-20.0, 0.0, 15.0))):
            cam.location = loc
            cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = os.path.join(od, f"{LID}_{nm}.png")
            bpy.ops.render.render(write_still=True)


main()
