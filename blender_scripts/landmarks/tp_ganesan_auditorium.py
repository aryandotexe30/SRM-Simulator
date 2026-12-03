"""Dr. T.P. Ganesan Auditorium, SRM IST Kattankulathur.

Location: large unmapped hall at the east end of "SRM Auditorium Road" (north side), map x 211..317, y 162..244
(identified on ESRI satellite imagery: big light gable roof 82x45 m + rear block 106x38 m). Not in OSM.
Style from SRM estate-office photo: cream classical wings on a blue-grey base, blue-grey pavilions with tall
arched glazing + white columns + pediments, white colonnade with blue capitals, balustraded terrace, globe sculpture,
blue roof sign "Dr. T.P. GANESAN AUDITORIUM".
Local frame: origin = footprint centre (map 264, 203), +X = east along the south (entrance) facade, rot = 0.
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bpy, bmesh
import numpy as np

LID = "tp_ganesan_auditorium"
AX, AY, ROT = 264.0, 203.0, 0.0
PREV = os.path.join(GAME, "source_assets", "ref", LID, "previews")

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

rng = np.random.default_rng(7)


# ---------------------------------------------------------------- textures
def vnoise(h, w, cells, seed=0):
    r = np.random.default_rng(seed).random((cells + 2, cells + 2))
    ys = np.linspace(0, cells, h, endpoint=False); xs = np.linspace(0, cells, w, endpoint=False)
    y0 = ys.astype(int); x0 = xs.astype(int); fy = (ys - y0)[:, None]; fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = r[y0][:, x0]; b = r[y0][:, x0 + 1]; c = r[y0 + 1][:, x0]; d = r[y0 + 1][:, x0 + 1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy


def fbm(h, w, base=4, oct=5, seed=0):
    s = np.zeros((h, w)); amp = 1.0; tot = 0
    for i in range(oct):
        s += amp * vnoise(h, w, base * 2 ** i, seed + i); tot += amp; amp *= 0.5
    return s / tot


CREAM = np.array([0.93, 0.87, 0.70])
BLUE = np.array([0.33, 0.42, 0.52])
WHITE = np.array([0.95, 0.94, 0.90])


def plaster(col, n=512, seed=1, stain=0.10):
    f = fbm(n, n, 4, 5, seed)[..., None]
    g = fbm(n, n, 2, 3, seed + 10)[..., None]
    img = col[None, None, :] * (0.92 + 0.16 * f) * (1 - stain * np.clip(g - 0.55, 0, 1) * 3)
    return img


def rect(img, x0, x1, y0, y1, col, W, H):
    """draw rect in metres (x across, y up) into img of size representing W x H metres."""
    h, w = img.shape[:2]
    a, b = int(x0 / W * w), int(x1 / W * w); c, d = int(y0 / H * h), int(y1 / H * h)
    img[max(c, 0):max(d, 0), max(a, 0):max(b, 0)] = col


def tri(img, cx, half, y0, y1, col, W, H, thick=None):
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    X = xx / w * W; Y = yy / h * H
    inside = (Y >= y0) & (Y <= y1) & (np.abs(X - cx) <= half * (1 - (Y - y0) / (y1 - y0)))
    if thick:
        inner = (Y >= y0 + thick) & (np.abs(X - cx) <= half * (1 - (Y - y0) / (y1 - y0)) - thick * 1.6)
        inside &= ~inner
    img[inside] = col


def wing_bay_tex():
    """one 6 m x 14 m bay of the cream classical wing (blue base, pilasters, pedimented louvred panel, attic balusters)."""
    W, H = 6.0, 14.0
    h, w = 1024, 448
    img = plaster(CREAM, 1024, 3)[:, :w].copy()
    base = plaster(BLUE, 1024, 4)[:, :w]
    k = int(3.6 / H * h); img[:k] = base[:k]
    for z in np.arange(0.3, 3.6, 0.45):            # rustication lines in base
        rect(img, 0, W, z, z + 0.05, BLUE * 0.75, W, H)
    rect(img, 1.8, 4.2, 1.0, 2.8, np.array([0.16, 0.2, 0.25]), W, H)      # small base window
    for x in np.arange(1.95, 4.2, 0.25):
        rect(img, x, x + 0.05, 1.0, 2.8, BLUE * 0.6, W, H)
    rect(img, 0, W, 3.6, 4.0, WHITE * 0.9, W, H)                          # plinth band
    # louvred panel with frame
    rect(img, 1.25, 4.75, 4.6, 8.4, WHITE, W, H)
    rect(img, 1.4, 4.6, 4.75, 8.25, np.array([0.92, 0.86, 0.62]), W, H)
    for z in np.arange(7.2, 8.2, 0.12):
        rect(img, 1.45, 4.55, z, z + 0.05, np.array([0.70, 0.64, 0.45]), W, H)
    rect(img, 1.4, 4.6, 7.05, 7.15, WHITE, W, H)
    tri(img, 3.0, 2.0, 8.6, 9.5, WHITE, W, H)                             # pediment
    tri(img, 3.0, 1.75, 8.72, 9.35, CREAM * 0.95, W, H)
    # pilasters
    for x0 in (0.0, W - 0.5):
        rect(img, x0, x0 + 0.5, 4.0, 9.9, WHITE, W, H)
        rect(img, x0 - 0.05, x0 + 0.55, 9.5, 9.9, BLUE * 0.9, W, H)       # blue capital
    rect(img, 0, W, 9.9, 10.6, WHITE * 0.93, W, H)                        # entablature
    rect(img, 0, W, 10.45, 10.6, WHITE * 0.75, W, H)
    # attic baluster panel
    rect(img, 1.0, 5.0, 11.0, 12.7, BLUE * 0.85, W, H)
    rect(img, 1.1, 4.9, 11.1, 12.6, np.array([0.55, 0.55, 0.52]), W, H)
    for x in np.arange(1.25, 4.8, 0.32):
        rect(img, x, x + 0.18, 11.15, 12.55, WHITE, W, H)
    for x0 in (0.0, W - 0.45):
        rect(img, x0, x0 + 0.45, 10.6, 13.3, WHITE * 0.96, W, H)
    rect(img, 0, W, 13.3, 14.0, WHITE, W, H)                              # coping
    g = fbm(h, w, 6, 4, 9)[..., None]
    return img * (0.94 + 0.1 * g)


def colonnade_wall_tex():
    """4 m x 14 m bay behind the colonnade: cream wall with tall dark window + pediment, attic panels."""
    W, H = 4.0, 14.0
    h, w = 1024, 296
    img = plaster(CREAM, 1024, 5)[:, :w].copy()
    base = plaster(BLUE, 1024, 6)[:, :w]
    k = int(1.4 / H * h); img[:k] = base[:k]
    rect(img, 0, W, 1.4, 1.7, WHITE, W, H)
    rect(img, 1.0, 3.0, 2.2, 8.3, WHITE, W, H)
    rect(img, 1.15, 2.85, 2.35, 8.15, np.array([0.12, 0.15, 0.2]), W, H)
    for z in (4.4, 6.3):
        rect(img, 1.15, 2.85, z, z + 0.08, WHITE * 0.9, W, H)
    rect(img, 1.96, 2.04, 2.35, 8.15, WHITE * 0.9, W, H)
    tri(img, 2.0, 1.3, 8.5, 9.3, WHITE, W, H)
    tri(img, 2.0, 1.1, 8.6, 9.18, CREAM * 0.94, W, H)
    rect(img, 0, W, 10.0, 10.8, WHITE * 0.92, W, H)
    rect(img, 0.6, 3.4, 11.2, 12.8, np.array([0.80, 0.76, 0.62]), W, H)
    rect(img, 0.75, 3.25, 11.35, 12.65, CREAM * 1.02, W, H)
    rect(img, 0, W, 13.3, 14.0, WHITE, W, H)
    return img


def pavilion_tex():
    n = 512
    img = plaster(BLUE, n, 11, 0.05)
    for i in range(0, n, 16):                     # horizontal rustication every ~0.5 m
        img[i:i + 2] *= 0.72
    return img


def roof_tex():
    n = 512
    img = np.ones((n, n, 3)) * np.array([0.78, 0.79, 0.77])
    xx = np.arange(n)
    rib = (np.abs(((xx % 32) - 16)) < 3)
    img[:, rib] *= 0.82
    img[:, (xx % 32) == 19] *= 0.7
    g = fbm(n, n, 3, 4, 21)[..., None]
    return img * (0.88 + 0.18 * g)


def paving_tex():
    n = 512
    img = np.zeros((n, n, 3))
    yy, xx = np.mgrid[0:n, 0:n]
    bx = (xx // 32 + (yy // 16) % 2 * 0.5).astype(int)
    tone = np.random.default_rng(3).random((64, 64))[(yy // 16) % 64, bx % 64]
    col = np.array([0.62, 0.40, 0.33]) * (0.85 + 0.25 * tone[..., None])
    img[:] = col
    joint = ((yy % 16) < 1) | (((xx + (yy // 16) % 2 * 16) % 32) < 1)
    img[joint] = [0.45, 0.42, 0.38]
    return img * (0.9 + 0.15 * fbm(n, n, 4, 4, 33)[..., None])


def concrete_tex(seed=40, col=(0.62, 0.61, 0.58)):
    n = 512
    return np.array(col)[None, None, :] * (0.8 + 0.3 * fbm(n, n, 5, 5, seed)[..., None])


def balustrade_tex():
    """1 baluster bay 2.4 m x 1.2 m with alpha: rails + 7 vase balusters."""
    h, w = 128, 256
    rgb = np.ones((h, w, 3)) * WHITE
    a = np.zeros((h, w))
    a[:18] = 1; a[-16:] = 1
    yy, xx = np.mgrid[0:h, 0:w]
    t = (yy - 18) / (h - 34)
    prof = 0.35 + 0.45 * np.exp(-((t - 0.35) / 0.18) ** 2) + 0.15 * (t < 0.1) + 0.15 * (t > 0.88)
    for i in range(7):
        cx = (i + 0.5) * w / 7
        m = (np.abs(xx - cx) < prof * 15) & (yy >= 18) & (yy < h - 16)
        a[m] = 1
        rgb[m] *= (0.82 + 0.18 * np.cos((xx[m] - cx) / 15 * 1.4))[:, None]
    rgb[:4] *= 0.8
    return rgb, a


def solar_tex():
    n = 256
    img = np.ones((n, n, 3)) * np.array([0.08, 0.12, 0.25])
    yy, xx = np.mgrid[0:n, 0:n]
    img[(xx % 32 < 1) | (yy % 21 < 1)] = [0.6, 0.62, 0.65]
    return img


IM = {}
IM["wing"] = make_image("tpg_wing_bay", wing_bay_tex())
IM["coln"] = make_image("tpg_colonnade_wall", colonnade_wall_tex())
IM["cream"] = make_image("tpg_cream_plaster", plaster(CREAM, 512, 12))
IM["pav"] = make_image("tpg_blue_rusticated", pavilion_tex())
IM["roof"] = make_image("tpg_metal_roof", roof_tex())
IM["pave"] = make_image("tpg_paving", paving_tex())
IM["conc"] = make_image("tpg_concrete", concrete_tex())
IM["white"] = make_image("tpg_white_trim", plaster(WHITE, 256, 14, 0.05))
br, ba = balustrade_tex()
IM["bal"] = make_image("tpg_balustrade", br, ba)
IM["solar"] = make_image("tpg_solar", solar_tex())

M = {}
M["wing"] = pbr("tpg_wing", rough=0.85, image=IM["wing"])
M["coln"] = pbr("tpg_colonnade_wall", rough=0.85, image=IM["coln"])
M["cream"] = pbr("tpg_cream", rough=0.9, image=IM["cream"])
M["pav"] = pbr("tpg_blue", rough=0.85, image=IM["pav"])
M["roof"] = pbr("tpg_roof", rough=0.5, metal=0.3, image=IM["roof"])
M["pave"] = pbr("tpg_paving", rough=0.9, image=IM["pave"])
M["conc"] = pbr("tpg_concrete", rough=0.95, image=IM["conc"])
M["white"] = pbr("tpg_white", rough=0.7, image=IM["white"])
M["bal"] = pbr("tpg_balustrade", rough=0.7, image=IM["bal"], alpha_clip=True)
M["glass"] = pbr("tpg_glass", (0.08, 0.12, 0.16), rough=0.12, metal=0.4)
M["solar"] = pbr("tpg_solar", rough=0.25, metal=0.2, image=IM["solar"])
M["sign"] = pbr("tpg_sign_blue", (0.05, 0.18, 0.55), rough=0.5)
M["letter"] = pbr("tpg_sign_letters", (0.97, 0.97, 0.97), rough=0.4, emit=(0.25, 0.25, 0.25))
M["globe"] = pbr("tpg_globe", (0.12, 0.38, 0.72), rough=0.3, metal=0.2)
M["land"] = pbr("tpg_globe_land", (0.75, 0.65, 0.25), rough=0.4, metal=0.4)
M["plant"] = pbr("tpg_plant", (0.16, 0.36, 0.10), rough=0.9)
M["flower"] = pbr("tpg_flower", (0.85, 0.25, 0.45), rough=0.8)
M["pot"] = pbr("tpg_pot", (0.55, 0.25, 0.14), rough=0.85)
M["lamp"] = pbr("tpg_lamp", (0.95, 0.95, 0.92), rough=0.3, emit=(0.4, 0.4, 0.38))
M["dark"] = pbr("tpg_dark", (0.2, 0.22, 0.24), rough=0.8)
# glTF alpha clip: route alpha through a Round node, double sided
nt = M["bal"].node_tree
bsdf = nt.nodes["Principled BSDF"]
tex = [n for n in nt.nodes if n.type == "TEX_IMAGE"][0]
rnd = nt.nodes.new("ShaderNodeMath"); rnd.operation = "ROUND"
nt.links.new(tex.outputs["Alpha"], rnd.inputs[0]); nt.links.new(rnd.outputs[0], bsdf.inputs["Alpha"])
M["bal"].use_backface_culling = False
MAT_LIST = list(M.keys())


# ---------------------------------------------------------------- mesh builder
class MB:
    def __init__(self):
        self.v, self.f, self.uv, self.m = [], [], [], []

    def poly(self, pts, mat, uvs, hint=None):
        pts = [tuple(map(float, p)) for p in pts]
        if hint is not None:
            n = np.zeros(3)
            for i in range(len(pts)):
                a = np.array(pts[i]); b = np.array(pts[(i + 1) % len(pts)])
                n += np.cross(a, b)
            if np.dot(n, hint) < 0:
                pts = pts[::-1]; uvs = uvs[::-1]
        base = len(self.v)
        self.v += pts
        self.f.append(tuple(range(base, base + len(pts))))
        self.uv.append([tuple(u) for u in uvs])
        self.m.append(MAT_LIST.index(mat))

    def build(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        uvl = me.uv_layers.new(name="UVMap")
        li = 0
        for p, uvs in zip(me.polygons, self.uv):
            p.material_index = self.m[p.index]
            for k, li2 in enumerate(p.loop_indices):
                uvl.data[li2].uv = uvs[k]
        for k in MAT_LIST:
            me.materials.append(M[k])
        me.validate(); me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


B = MB()


def box(x0, x1, y0, y1, z0, z1, mat="cream", tile=(4, 4), faces="NSEWT", side=None, top=None, bottom=False):
    """side: dict face->(mat, tu, tv, vz0). UV u measured from each face's left edge."""
    side = side or {}
    def uvs(face, pts):
        m, tu, tv, vz0 = side.get(face, (mat, tile[0], tile[1], 0.0))
        out = []
        for p in pts:
            if face == "S": u = p[0] - x0
            elif face == "N": u = x1 - p[0]
            elif face == "E": u = p[1] - y0
            else: u = y1 - p[1]
            out.append((u / tu, (p[2] - vz0) / tv))
        return m, out
    F = {
        "S": ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0)),
        "N": ([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], (0, 1, 0)),
        "E": ([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], (1, 0, 0)),
        "W": ([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], (-1, 0, 0)),
    }
    for k in faces:
        if k == "T":
            tm, tt = top if top else (mat, tile[0])
            pts = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
            B.poly(pts, tm, [(p[0] / tt, p[1] / tt) for p in pts], (0, 0, 1))
            continue
        pts, n = F[k]
        m, uv = uvs(k, pts)
        B.poly(pts, m, uv, n)
    if bottom:
        pts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
        B.poly(pts, mat, [(p[0] / tile[0], p[1] / tile[0]) for p in pts], (0, 0, -1))


def cyl(cx, cy, z0, z1, r, seg=12, mat="white", cap=True):
    for i in range(seg):
        a0 = 2 * math.pi * i / seg; a1 = 2 * math.pi * (i + 1) / seg
        p = [(cx + r * math.cos(a0), cy + r * math.sin(a0), z0), (cx + r * math.cos(a1), cy + r * math.sin(a1), z0),
             (cx + r * math.cos(a1), cy + r * math.sin(a1), z1), (cx + r * math.cos(a0), cy + r * math.sin(a0), z1)]
        am = (a0 + a1) / 2
        B.poly(p, mat, [(i / seg, 0), ((i + 1) / seg, 0), ((i + 1) / seg, (z1 - z0) / 3), (i / seg, (z1 - z0) / 3)],
               (math.cos(am), math.sin(am), 0))
    if cap:
        pts = [(cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg), z1) for i in range(seg)]
        B.poly(pts, mat, [(0.5 + 0.5 * math.cos(2 * math.pi * i / seg), 0.5 + 0.5 * math.sin(2 * math.pi * i / seg)) for i in range(seg)], (0, 0, 1))


def column(cx, cy, z0, h, r=0.45):
    """classical column: square base, shaft, blue capital, abacus"""
    box(cx - r * 1.35, cx + r * 1.35, cy - r * 1.35, cy + r * 1.35, z0, z0 + 0.6, "white", (1, 1))
    cyl(cx, cy, z0 + 0.6, z0 + h - 0.7, r, 12, "white", cap=False)
    cyl(cx, cy, z0 + h - 0.7, z0 + h - 0.25, r * 1.25, 12, "pav", cap=False)
    box(cx - r * 1.45, cx + r * 1.45, cy - r * 1.45, cy + r * 1.45, z0 + h - 0.25, z0 + h, "white", (1, 1))


def pediment(cx, y0, y1, zb, w, hp, mat_face="pav", facing=-1, axis="x"):
    """triangular gable prism. axis x: spans along X, front face at y0 (facing -Y if facing=-1)."""
    hw = w / 2
    if axis == "x":
        P = lambda u, d, z: (cx + u, d, z)
        fn = (0, facing, 0)
    else:
        P = lambda u, d, z: (d, cx + u, z)
        fn = (facing, 0, 0)
    for d, hint in ((y0, fn), (y1, tuple(-c for c in fn))):
        pts = [P(-hw, d, zb), P(hw, d, zb), P(0, d, zb + hp)]
        B.poly(pts, "white", [(0, 0), (1, 0), (0.5, 0.5)], hint)
    # tympanum inset
    tw = hw - 0.7; th = hp * tw / hw
    dd = y0 + facing * 0.03
    pts = [P(-tw, dd, zb + 0.35), P(tw, dd, zb + 0.35), P(0, dd, zb + 0.35 + th * 0.85)]
    B.poly(pts, mat_face, [(0, 0), (1, 0), (0.5, 0.6)], fn)
    for s in (-1, 1):
        pts = [P(s * (hw + 0.3), y0 + facing * 0.3, zb - 0.05), P(0, y0 + facing * 0.3, zb + hp + 0.2),
               P(0, y1, zb + hp + 0.2), P(s * (hw + 0.3), y1, zb - 0.05)]
        up = (0, 0, 1)
        side = (s, 0, 0) if axis == "x" else (0, s, 0)
        B.poly(pts, "white", [(0, 0), (1, 0), (1, 1), (0, 1)], tuple(np.add(up, side)))


def arch_window(cx, yf, z0, w, hs, mat="glass", facing=-1, axis="x", ring=0.45, depth=0.35):
    """arched glazed opening on a face at y=yf (axis x) with a white surround ring."""
    r = w / 2; seg = 12
    if axis == "x":
        P = lambda u, d, z: (cx + u, d, z); fn = (0, facing, 0)
    else:
        P = lambda u, d, z: (d, cx + u, z); fn = (facing, 0, 0)
    d = yf + facing * 0.02
    outline = [(-r, z0)] + [(r * math.cos(math.pi - math.pi * i / seg), z0 + hs + r * math.sin(math.pi - math.pi * i / seg)) for i in range(seg + 1)] + [(r, z0)]
    outline = outline[:1] + outline[1:-1] + outline[-1:]
    pts = [P(u, d, z) for u, z in outline]
    B.poly(pts, mat, [((u + r) / w, (z - z0) / (hs + r)) for u, z in outline], fn)
    # mullions
    dm = yf + facing * 0.06
    for u in (-r / 2, 0, r / 2):
        top = z0 + hs + math.sqrt(max(r * r - u * u, 0))
        box_p(P, u - 0.06, u + 0.06, d, dm, z0, top)
    for z in (z0 + hs * 0.33, z0 + hs * 0.66, z0 + hs):
        box_p(P, -r, r, d, dm, z - 0.06, z + 0.06)
    # surround ring
    R = r + ring
    df = yf + facing * depth
    for i in range(seg):
        a0 = math.pi - math.pi * i / seg; a1 = math.pi - math.pi * (i + 1) / seg
        q = [(r * math.cos(a0), z0 + hs + r * math.sin(a0)), (r * math.cos(a1), z0 + hs + r * math.sin(a1)),
             (R * math.cos(a1), z0 + hs + R * math.sin(a1)), (R * math.cos(a0), z0 + hs + R * math.sin(a0))]
        B.poly([P(u, df, z) for u, z in q], "white", [(0, 0), (1, 0), (1, 1), (0, 1)], fn)
        am = (a0 + a1) / 2
        o = [(R * math.cos(a0), z0 + hs + R * math.sin(a0)), (R * math.cos(a1), z0 + hs + R * math.sin(a1))]
        B.poly([P(o[0][0], yf, o[0][1]), P(o[1][0], yf, o[1][1]), P(o[1][0], df, o[1][1]), P(o[0][0], df, o[0][1])],
               "white", [(0, 0), (1, 0), (1, 1), (0, 1)],
               tuple(np.add((0, 0, math.sin(am)), ((math.cos(am), 0, 0) if axis == "x" else (0, math.cos(am), 0)))))
    for s in (-1, 1):    # jambs
        box_p(P, s * r - (ring if s < 0 else 0), s * r + (ring if s > 0 else 0), yf, df, z0, z0 + hs)
    # keystone
    box_p(P, -0.35, 0.35, yf, df + facing * 0.1, z0 + hs + r - 0.1, z0 + hs + R + 0.35)


def box_p(P, u0, u1, d0, d1, z0, z1, mat="white"):
    a = P(u0, d0, z0); b = P(u1, d1, z1)
    box(min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]), z0, z1, mat, (1, 1), faces="NSEWT")


# ---------------------------------------------------------------- layout (local metres)
X0, X1 = -53.0, 53.0      # overall footprint
YS, YN = -41.0, 41.0
HW = 14.0                 # wing / facade height
HALL = (-45.0, 40.0, -33.0, 3.0)
PAVX = (-37.0, 23.0)      # pavilion centres (south facade)
PW = 11.0                 # pavilion width
PH = 17.5                 # pavilion cornice height

# -- south front block (foyer) : facade split into wing bays / colonnade wall
box(X0, 48.0, YS, -33.0, 0, HW, "cream", (4, 4), faces="EW",
    side={"W": ("wing", 6.0, HW, 0.0), "E": ("wing", 6.0, HW, 0.0)})
_cs = (PAVX[1] - PAVX[0] - PW - 4.0) / 10.0          # colonnade column spacing (11 columns)
_ca = PAVX[0] + PW / 2 + 2.0 - _cs                   # wall bay starts on a column axis
box(X0, PAVX[0] - PW / 2, YS, -33.0, 0, HW, "cream", faces="S", side={"S": ("wing", 6.0, HW, 0.0)})
box(_ca, PAVX[1] - PW / 2 + _cs, YS, -33.0, 0, HW, "cream", faces="S", side={"S": ("coln", _cs, HW, 0.0)})
box(PAVX[1] + PW / 2, 48.0, YS, -33.0, 0, HW, "cream", faces="S", side={"S": ("wing", 6.0, HW, 0.0)})
box(X0, 48.0, YS, -33.0, HW - 0.01, HW, "conc", faces="T", top=("conc", 8))
# west wing (the photographed cream facade with pedimented bays)
box(X0, -45.0, -33.0, YN, 0, HW, "cream", faces="WN", side={"W": ("wing", 6.0, HW, 0.0), "N": ("wing", 6.0, HW, 0.0)})
box(X0, -45.0, -33.0, YN, HW - 0.01, HW, "conc", faces="T", top=("conc", 8))
# east wing
box(40.0, 48.0, -33.0, 3.0, 0, HW, "cream", faces="E", side={"E": ("wing", 6.0, HW, 0.0)})
box(40.0, 48.0, -33.0, 3.0, HW - 0.01, HW, "conc", faces="T", top=("conc", 8))
# north block (rear: green rooms / mini halls / ramps)
HNB = 12.0
box(-45.0, X1, 3.0, YN, 0, HNB, "cream", faces="NE", side={"N": ("wing", 6.0, HW, 0.0), "E": ("wing", 6.0, HW, 0.0)})
box(48.0, X1, 3.0 - 0.01, 3.0, 0, HNB, "cream", faces="S", side={"S": ("wing", 6.0, HW, 0.0)})
box(-45.0, X1, 3.0, YN, HNB - 0.01, HNB, "conc", faces="T", top=("conc", 8))
# fill wall west wing top step (west wing 14 m vs north block 12 m): north block E end
box(-45.0, -44.99, 3.0, YN, HNB, HW, "cream", faces="E", side={"E": ("cream", 4, 4, 0)})

# perimeter cornice + coping (projecting white bands)
for (x0, x1, y0, y1, z) in [(X0 - 0.35, 48.35, YS - 0.35, -33.0, 10.0), (X0 - 0.35, -45.0, -33.0, YN + 0.35, 10.0),
                            (40.0, 48.35, -33.0, 3.0, 10.0)]:
    box(x0, x1, y0, y1, z, z + 0.55, "white", (1, 1), faces="NSEWT")
for (x0, x1, y0, y1, z) in [(X0 - 0.2, 48.2, YS - 0.2, -33.0, HW), (X0 - 0.2, -45.0, -33.0, YN + 0.2, HW),
                            (40.0, 48.2, -33.0, 3.0, HW), (-45.0, X1 + 0.2, 3.0, YN + 0.2, HNB)]:
    box(x0, x1, y0, y1, z, z + 0.4, "white", (1, 1), faces="NSEWT")
box(-45.0, X1 + 0.3, 3.0, YN + 0.3, 8.6, 9.1, "white", (1, 1), faces="NE")

# -- main hall core with low gable roof (ridge along X)
hx0, hx1, hy0, hy1 = HALL
HH, HR = 18.0, 21.5
ym = (hy0 + hy1) / 2
box(hx0, hx1, hy0, hy1, HW, HH, "cream", faces="NSEW",
    side={k: ("cream", 4, 4, 0) for k in "NSEW"})
for x0, x1 in ((hx0, hx1),):
    for (a, b), n in (((hy0, ym), (0, -1, 2)), ((hy1, ym), (0, 1, 2))):
        o = -0.6 if a < b else 0.6
        pts = [(x0 - 0.6, a + o, HH - 0.15), (x1 + 0.6, a + o, HH - 0.15), (x1 + 0.6, b, HR), (x0 - 0.6, b, HR)]
        sl = math.hypot(b - a - o, HR - HH)
        B.poly(pts, "roof", [(0, 0), ((x1 - x0) / 6, 0), ((x1 - x0) / 6, sl / 6), (0, sl / 6)], n)
for xe, n in ((hx0, (-1, 0, 0)), (hx1, (1, 0, 0))):
    pts = [(xe, hy0, HH), (xe, hy1, HH), (xe, ym, HR - 0.1)]
    B.poly(pts, "cream", [(0, 0), ((hy1 - hy0) / 4, 0), ((ym - hy0) / 4, (HR - HH) / 4)], n)
# small louvre vents on hall upper walls
for x in np.arange(hx0 + 6, hx1 - 4, 8):
    box(x, x + 2.2, hy0 - 0.08, hy0, HW + 1.2, HW + 2.6, "dark", (1, 1), faces="S")
    box(x, x + 2.2, hy1, hy1 + 0.08, HW + 1.2, HW + 2.6, "dark", (1, 1), faces="N")
# rooftop AHUs on the foyer and east wing
for x in (-20, -8, 4, 30):
    box(x, x + 3.5, -39.0, -36.0, HW + 0.4, HW + 2.0, "conc", (2, 2), faces="NSEWT", top=("conc", 2))

# -- north block roof: solar strip + ribbed sheet roof + ramp roofs at the ends
for x in np.arange(-38, 44, 6.5):
    p = [(x, 5.0, HNB + 0.5), (x + 6.0, 5.0, HNB + 0.5), (x + 6.0, 13.0, HNB + 1.6), (x, 13.0, HNB + 1.6)]
    B.poly(p, "solar", [(0, 0), (3, 0), (3, 4), (0, 4)], (0, -0.3, 1))
    box(x + 0.3, x + 5.7, 5.2, 5.5, HNB, HNB + 0.5, "dark", (1, 1), faces="S")
pts = [(-38.0, 16.0, HNB + 0.2), (46.0, 16.0, HNB + 0.2), (46.0, 38.0, HNB + 1.6), (-38.0, 38.0, HNB + 1.6)]
B.poly(pts, "roof", [(0, 0), (84 / 6, 0), (84 / 6, 22 / 6), (0, 22 / 6)], (0, -0.1, 1))
box(-38.0, 46.0, 37.99, 38.0, HNB, HNB + 1.6, "white", (1, 1), faces="N")

# -- south pavilions (blue-grey, rusticated, arched glazing, columns, pediment)
for cx in PAVX:
    x0, x1 = cx - PW / 2, cx + PW / 2
    y0 = YS - 3.0
    box(x0, x1, y0, YS, 0.0, PH, "pav", (4, 4), faces="SEWT", top=("conc", 4))
    box(x0 - 0.4, x1 + 0.4, y0 - 0.4, YS, PH, PH + 0.8, "white", (1, 1), faces="SEWT")
    box(x0 - 0.2, x1 + 0.2, y0 - 0.2, YS, PH - 1.2, PH, "white", (1, 1), faces="SEW")      # entablature
    pediment(cx, y0 - 0.4, YS + 1.0, PH + 0.8, PW + 0.6, 3.4)
    arch_window(cx, y0, 1.2, 5.6, 9.0)
    box(cx - 2.8, cx + 2.8, y0 - 0.02, y0, 0.0, 1.2, "dark", (1, 1), faces="S")
    for s in (-1, 1):
        column(cx + s * (PW / 2 - 0.9), y0 - 0.8, 1.2, PH - 2.4, 0.5)
    # side faces get arches too

# -- colonnade between the pavilions on the raised terrace
TZ = 1.2
cx0 = PAVX[0] + PW / 2 + 2.0
cx1 = PAVX[1] - PW / 2 - 2.0
ncol = 11
xs = np.linspace(cx0, cx1, ncol)
for x in xs:
    column(x, YS - 2.2, TZ, 9.6, 0.42)
box(cx0 - 1.4, cx1 + 1.4, YS - 3.0, YS, TZ + 9.6, TZ + 10.6, "white", (1, 1), faces="SEWT")
box(cx0 - 1.4, cx1 + 1.4, YS - 3.2, YS, TZ + 10.6, TZ + 10.9, "white", (1, 1), faces="SEWT")
# colonnade roof slab underside visible: ceiling
B.poly([(cx0 - 1.4, YS - 3.0, TZ + 9.6), (cx1 + 1.4, YS - 3.0, TZ + 9.6), (cx1 + 1.4, YS, TZ + 9.6), (cx0 - 1.4, YS, TZ + 9.6)],
       "white", [(0, 0), (8, 0), (8, 1), (0, 1)], (0, 0, -1))
# attic balustrade above colonnade
def balustrade(xa, xb, y, z, h=1.2, facing=(0, -1, 0), axis="x"):
    L = xb - xa
    if axis == "x":
        pts = [(xa, y, z), (xb, y, z), (xb, y, z + h), (xa, y, z + h)]
    else:
        pts = [(y, xa, z), (y, xb, z), (y, xb, z + h), (y, xa, z + h)]
    B.poly(pts, "bal", [(0, 0), (L / 2.4, 0), (L / 2.4, 1), (0, 1)], facing)


balustrade(cx0 - 1.2, cx1 + 1.2, YS - 3.0, TZ + 10.9, 1.2)
cmid = (cx0 + cx1) / 2
pediment(cmid, YS - 3.3, YS + 0.5, TZ + 10.9, 12.0, 3.0)
for x in np.linspace(cx0 - 1.2, cx1 + 1.2, 7):
    box(x - 0.35, x + 0.35, YS - 3.2, YS - 2.5, TZ + 10.9, TZ + 12.3, "white", (1, 1), faces="SEWT")

# -- raised terrace with balustrade, steps, lamps, planters, globe
TY0 = YS - 9.0
box(X0 - 1.0, 49.0, TY0, YS, 0.0, TZ, "pav", (4, 4), faces="SEW", top=("pave", 4))
for cx in PAVX:      # steps in front of pavilions
    for i in range(6):
        z = TZ - (i + 1) * TZ / 6
        box(cx - 3.5, cx + 3.5, TY0 - (i + 1) * 0.35, TY0 - i * 0.35, 0, z + TZ / 6, "white", (1, 1), faces="SEWT", top=("conc", 2))
posts = []
xa = X0 - 1.0
segs = [(xa, PAVX[0] - 3.5), (PAVX[0] + 3.5, PAVX[1] - 3.5), (PAVX[1] + 3.5, 49.0)]
for a, b in segs:
    balustrade(a, b, TY0 + 0.1, TZ, 1.1)
    box(a, b, TY0 + 0.02, TY0 + 0.3, TZ + 1.1, TZ + 1.22, "white", (1, 1), faces="SNT")
    for x in np.linspace(a, b, max(2, int((b - a) / 6) + 1)):
        posts.append(x)
for x in posts:
    box(x - 0.3, x + 0.3, TY0 - 0.15, TY0 + 0.45, TZ, TZ + 1.35, "white", (1, 1), faces="SNEWT")
for x in posts[::2]:
    cyl(x, TY0 + 0.15, TZ + 1.35, TZ + 1.9, 0.07, 6, "dark", cap=False)
    # lamp globe (octahedral-ish)
    c = (x, TY0 + 0.15, TZ + 2.15); r = 0.28
    ring = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a), c[2]) for a in np.linspace(0, 2 * math.pi, 7)[:-1]]
    for i in range(6):
        a, b = ring[i], ring[(i + 1) % 6]
        for pole, hz in (((c[0], c[1], c[2] + r), 1), ((c[0], c[1], c[2] - r), -1)):
            mid = ((a[0] + b[0]) / 2 - c[0], (a[1] + b[1]) / 2 - c[1], hz * r)
            B.poly([a, b, pole], "lamp", [(0, 0), (1, 0), (0.5, 1)], mid)
# west side balustrade return
balustrade(TY0, YS, X0 - 1.0, TZ, 1.1, facing=(-1, 0, 0), axis="y")

# planters + shrubs along terrace front and in the bed between colonnade and balustrade
def shrub(x, y, z, r, mat="plant"):
    pts_top = (x, y, z + 1.6 * r)
    ring = [(x + r * math.cos(a), y + r * math.sin(a), z + 0.7 * r) for a in np.linspace(0, 2 * math.pi, 6)[:-1]]
    for i in range(5):
        a, b = ring[i], ring[(i + 1) % 5]
        B.poly([a, b, pts_top], mat, [(0, 0), (1, 0), (0.5, 1)], ((a[0] + b[0]) / 2 - x, (a[1] + b[1]) / 2 - y, 0.5))
        B.poly([b, a, (x, y, z)], mat, [(0, 0), (1, 0), (0.5, 1)], ((a[0] + b[0]) / 2 - x, (a[1] + b[1]) / 2 - y, -0.3))


for x in np.arange(X0, 48, 3.0):
    if any(abs(x - c) < 4.5 for c in PAVX):
        continue
    box(x - 0.3, x + 0.3, TY0 - 0.9, TY0 - 0.3, 0, 0.55, "pot", (1, 1), faces="SNEWT")
    shrub(x, TY0 - 0.6, 0.5, 0.45, "flower" if int(x) % 2 else "plant")
for x in np.arange(X0 + 1, 48, 2.2):
    if any(abs(x - c) < 6.2 for c in PAVX):
        continue
    shrub(x + rng.uniform(-0.4, 0.4), TY0 + 2.0 + rng.uniform(-0.6, 0.8), TZ, rng.uniform(0.7, 1.2))

# globe sculpture on pedestal near the east pavilion
gx, gy = PAVX[1] - PW / 2 - 4.0, TY0 + 2.6
box(gx - 0.8, gx + 0.8, gy - 0.8, gy + 0.8, TZ, TZ + 1.6, "white", (1, 1), faces="SNEWT")
cyl(gx, gy, TZ + 1.6, TZ + 2.4, 0.3, 8, "white", cap=False)
gc = (gx, gy, TZ + 3.6); gr = 1.25
nu, nv = 14, 8
for j in range(nv):
    t0 = math.pi * j / nv - math.pi / 2; t1 = math.pi * (j + 1) / nv - math.pi / 2
    for i in range(nu):
        p0 = 2 * math.pi * i / nu; p1 = 2 * math.pi * (i + 1) / nu
        P = lambda p, t: (gc[0] + gr * math.cos(t) * math.cos(p), gc[1] + gr * math.cos(t) * math.sin(p), gc[2] + gr * math.sin(t))
        q = [P(p0, t0), P(p1, t0), P(p1, t1), P(p0, t1)]
        if j == 0: q = [P(p0, t0), P(p1, t1), P(p0, t1)]
        if j == nv - 1: q = [P(p0, t0), P(p1, t0), P(p0, t1)]
        land = ((i * 7 + j * 3) % 5 == 0) or (i in (3, 4) and j in (3, 4, 5)) or (i in (9, 10) and j in (4, 5))
        pm = ((p0 + p1) / 2); tm = (t0 + t1) / 2
        B.poly(q, "land" if land else "globe", [(i / nu, j / nv)] * len(q),
               (math.cos(tm) * math.cos(pm), math.cos(tm) * math.sin(pm), math.sin(tm)))

# forecourt paving between terrace and Auditorium Road
B.poly([(X0 - 2, TY0 - 3.0, 0.03), (53.0, TY0 - 3.0, 0.03), (53.0, TY0, 0.03), (X0 - 2, TY0, 0.03)], "pave",
       [(0, 0), (108 / 4, 0), (108 / 4, 0.75), (0, 0.75)], (0, 0, 1))

# west wing: service entrance canopy + sign posts
box(X0 - 3.0, X0, -10.0, -4.0, 3.2, 3.5, "white", (1, 1), faces="SNEWT")
for y in (-9.6, -4.4):
    cyl(X0 - 2.7, y, 0, 3.2, 0.12, 6, "white", cap=False)

# -- roof sign boards (blue, on steel posts) : south (above west wing bays) and west
SIGN_TXT = "Dr. T.P. GANESAN AUDITORIUM"
signs = []


def sign(cx, cy, z, w, h, axis="x", facing=-1):
    if axis == "x":
        box(cx - w / 2, cx + w / 2, cy - 0.1, cy + 0.1, z, z + h, "sign", (1, 1), faces="SNEWT")
        for s in (-0.38, 0.38):
            box(cx + s * w - 0.06, cx + s * w + 0.06, cy - 0.06, cy + 0.06, z - 2.0, z, "dark", (1, 1), faces="SNEW")
    else:
        box(cy - 0.1, cy + 0.1, cx - w / 2, cx + w / 2, z, z + h, "sign", (1, 1), faces="SNEWT")
        for s in (-0.38, 0.38):
            box(cy - 0.06, cy + 0.06, cx + s * w - 0.06, cx + s * w + 0.06, z - 2.0, z, "dark", (1, 1), faces="SNEW")
    for line, size, dz in ((SIGN_TXT, h * 0.42, h * 0.14), ("டாக்டர்", 0, 0)):
        if size == 0:
            continue
        cu = bpy.data.curves.new("signtxt", "FONT")
        cu.body = line; cu.size = size; cu.extrude = 0.03; cu.align_x = "CENTER"
        ob = bpy.data.objects.new("sign_text", cu)
        bpy.context.scene.collection.objects.link(ob)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        bpy.data.objects.remove(ob)
        dims = np.array([v.co[:] for v in me.vertices])
        sx = (w * 0.9) / max(dims[:, 0].max() - dims[:, 0].min(), 1e-3)
        sc = min(1.0, sx)
        t = bpy.data.objects.new("tpg_sign_text", me)
        bpy.context.scene.collection.objects.link(t)
        me.materials.append(M["letter"])
        t.scale = (sc, sc, 1)
        if axis == "x":
            t.location = (cx, cy - 0.12, z + dz); t.rotation_euler = (math.pi / 2, 0, 0)
        else:
            t.location = (cy - 0.12, cx, z + dz); t.rotation_euler = (math.pi / 2, 0, -math.pi / 2)
        signs.append(t)
    # Tamil line is represented as a thinner white strip (default font has no Tamil glyphs)
    r2 = np.random.default_rng(int(abs(cx) * 10))
    u = -w * 0.36
    while u < w * 0.36:
        gw = r2.uniform(0.18, 0.42); gh = r2.uniform(0.6, 1.0) * h * 0.16
        if axis == "x":
            box(cx + u, cx + u + gw, cy - 0.13, cy - 0.1, z + h * 0.64, z + h * 0.64 + gh, "letter", (1, 1), faces="S")
        else:
            box(cy - 0.13, cy - 0.1, cx + u, cx + u + gw, z + h * 0.64, z + h * 0.64 + gh, "letter", (1, 1), faces="W")
        u += gw + r2.uniform(0.04, 0.12) + (0.3 if r2.random() < 0.15 else 0)


sign(-46.0, -37.5, HW + 2.4, 13.0, 2.0)
sign(-10.0, -49.5, HW + 2.4, 13.0, 2.0, axis="y")

main = B.build("tpg_auditorium")
objs = [main] + signs

# ---------------------------------------------------------------- checks / export
around = osm_nearby(AX, AY, 70)
for wid, tags, pts in around:
    loc = to_local(pts, AX, AY, ROT)
    inside = [p for p in loc if X0 - 1 < p[0] < X1 + 1 and TY0 - 3 < p[1] < YN + 1]
    if inside and ("building" in tags or "highway" in tags):
        print("OSM overlap check:", wid, tags.get("name", tags.get("highway", tags.get("building"))), len(inside), "pts inside")

colliders = [
    [0.0, 0.0, 0.0, 53.0, 41.0, 18.0],                     # whole building mass
    [-2.0, YS - 4.5, 0.0, 51.5, 4.5, 1.2],                 # raised terrace + colonnade
]
for cx in PAVX:
    colliders.append([cx, YS - 1.5, 0.0, PW / 2, 1.5, PH])

notes = ("Not mapped in OSM. Placed on the large unmapped hall at the east end of 'SRM Auditorium Road' (north side), "
         "map x 211..317, y 162..244, visible on ESRI World Imagery as an 82x45 m light gable roof (main hall, estate office "
         "gives 206'x121'6\" = 63x37 m inside, 3000 seats) plus a 106x38 m rear block with solar panels. Entrance facade "
         "faces south onto the road and the open ground beyond; the only exterior photo (SRM estate-office PDF) shows the SW "
         "corner with Tech Park 2 behind, consistent with this placement. Facade style (cream classical wings on blue-grey "
         "base, blue rusticated pavilions with arched glazing, white colonnade w/ blue capitals, balustraded terrace, globe, "
         "blue roof sign) follows that photo; north/east elevations, exact heights (wings 14 m, hall ridge 21.5 m, pavilions "
         "~21 m to pediment apex) and the rear block are inferred. Tamil sign line is a white strip (no Tamil font).")
refs = ["https://webstor.srmist.edu.in/web_assets/downloads/2021/dr-t-p-ganesan-and-seminar-hall.pdf",
        "https://dental.srmist.edu.in/highlights/auditorium/",
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer (satellite, location only)"]
if "--nopreview" not in sys.argv:
    pass
export(objs, LID, "T.P. Ganesan Auditorium", (AX, AY, ROT), colliders, replaces_osm_ids=[], notes=notes, references=refs)
if "--preview" in sys.argv:
    bpy.context.scene.view_settings.exposure = -1.3
    render_previews(LID, PREV, dist=95.0, target_z=9.0)
