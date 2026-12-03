"""
SRM KTR — MBA Block (SRM School of Management) and Architecture Block (SRM School of Architecture).

Evidence (visual reference only, see notes in export): SRMIST "structure and infrastructure" 2019 PDF photos
(front elevation of the School of Architecture module, a street view of both modules side by side, and two aerials
taken from the Tech Park roof), plus a front photo of the "SRM School of Management" module.
They are ONE continuous G+4 complex facing east onto the plaza in front of Tech Park: two identical modules
(Management = south = OSM 188582627, Architecture = north = OSM 188582615). Each module front = dark-grey ACP frame,
central teal curtain-wall bay with the school name and a yellow transom band, flanking bays of white horizontal
louvres over blue glass, white L-frame around the dark-grey ground floor with a glass strip, white columned
entrance portico, white parapet with yellow blocks. Sides / rear = typical SRM pink plaster with windows.

Run: Blender -b --factory-startup --python blender_scripts/landmarks/mba_architecture.py -- ~/Documents/Game
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bpy
import numpy as np

PREV = os.path.join(GAME, "source_assets", "ref", "mba_architecture", "previews")
RNG = np.random.default_rng(7)


def lin(c):
    return tuple(v ** 2.2 for v in c)


# ----------------------------------------------------------------------------- textures (sRGB values, row0 = bottom)
def noise(h, w, scale, amp):
    s = max(2, int(scale))
    g = RNG.random((h // s + 2, w // s + 2))
    yi = np.linspace(0, g.shape[0] - 2, h); xi = np.linspace(0, g.shape[1] - 2, w)
    y0 = yi.astype(int); x0 = xi.astype(int); fy = (yi - y0)[:, None]; fx = (xi - x0)[None, :]
    a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
    v = a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy
    return (v - 0.5) * amp


def tex_glass():
    """5 m x 4 m: 4 x 4 panes, teal reflective glass with sky gradient + soft cloud reflections."""
    h = w = 512
    y = np.linspace(0, 1, h)[:, None, None]
    base = np.array([0.16, 0.44, 0.50]) * (0.85 + 0.25 * y) + noise(h, w, 48, 0.10)[..., None] * np.array([0.6, 0.8, 0.9])
    rgb = np.broadcast_to(base, (h, w, 3)).copy()
    # per-pane tint variation
    for i in range(4):
        for j in range(4):
            rgb[i * 128:(i + 1) * 128, j * 128:(j + 1) * 128] *= 0.93 + 0.12 * RNG.random()
    m = np.array([0.20, 0.22, 0.24])
    for k in range(5):
        p = min(k * 128, 511)
        rgb[max(0, p - 3):p + 3, :] = m
        rgb[:, max(0, p - 3):p + 3] = m
    return make_image("mbaarch_glass", rgb)


def tex_blueglass():
    """Glass behind the louvres, 4 m x 4 m, bluer and with thin mullions."""
    h = w = 256
    y = np.linspace(0, 1, h)[:, None, None]
    rgb = np.broadcast_to(np.array([0.22, 0.45, 0.66]) * (0.8 + 0.3 * y), (h, w, 3)).copy()
    rgb += noise(h, w, 32, 0.08)[..., None]
    for p in (0, 128, 255):
        rgb[:, max(0, p - 2):p + 2] = (0.15, 0.17, 0.2)
    rgb[0:3, :] = (0.15, 0.17, 0.2)
    return make_image("mbaarch_blueglass", rgb)


def tex_cladding():
    """Dark grey ACP panels 1.2 x 0.6 m; tile 4.8 x 4.8 m."""
    h = w = 512
    rgb = np.ones((h, w, 3)) * np.array([0.19, 0.20, 0.22])
    pw, ph = 128, 64
    for i in range(h // ph):
        for j in range(w // pw):
            rgb[i * ph:(i + 1) * ph, j * pw:(j + 1) * pw] *= 0.92 + 0.14 * RNG.random()
    rgb += noise(h, w, 64, 0.04)[..., None]
    rgb[::ph, :] = 0.09; rgb[1::ph, :] = 0.09
    rgb[:, ::pw] = 0.09; rgb[:, 1::pw] = 0.09
    return make_image("mbaarch_cladding", rgb)


def tex_white():
    """Off-white ACP / plaster panels, tile 2.4 m."""
    h = w = 256
    rgb = np.ones((h, w, 3)) * np.array([0.90, 0.90, 0.88]) + noise(h, w, 40, 0.05)[..., None]
    rgb[::128, :] *= 0.75; rgb[:, ::128] *= 0.75
    return make_image("mbaarch_white", rgb)


def tex_pink():
    """SRM pink plaster, one bay 3.6 m wide x one floor 4 m tall with a window, white frame, chajja shadow, louvre fins."""
    h = w = 512
    px = w / 3.6; pz = h / 4.0
    rgb = np.ones((h, w, 3)) * np.array([0.88, 0.64, 0.65]) + noise(h, w, 24, 0.05)[..., None]
    rgb += noise(h, w, 6, 0.025)[..., None]
    Z, X = np.meshgrid(np.arange(h) / pz, np.arange(w) / px, indexing='ij')
    # window opening 2.5 x 1.7 at sill 1.0
    win = (np.abs(X - 1.8) < 1.25) & (Z > 1.0) & (Z < 2.7)
    frame = (np.abs(X - 1.8) < 1.36) & (Z > 0.92) & (Z < 2.8) & ~win
    glass = np.array([0.18, 0.24, 0.30])[None, None, :] + (0.12 * (Z - 1.0) / 1.7)[..., None] + 0 * X[..., None]
    rgb = np.where(win[..., None], glass, rgb)
    # mullions
    mul = win & ((np.abs(X - 1.8) < 0.03) | (np.abs(X - 0.97) < 0.03) | (np.abs(X - 2.63) < 0.03) | (np.abs(Z - 2.1) < 0.03))
    rgb[mul] = (0.85, 0.85, 0.85)
    rgb[frame] = (0.95, 0.94, 0.92)
    # vertical white louvre fins over window (as seen on north end)
    fins = win & (((X - 0.55) % 0.42) < 0.07)
    rgb[fins] = (0.93, 0.92, 0.90)
    # chajja (sunshade) slab + shadow under it
    rgb[(Z > 2.95) & (Z < 3.12) & (np.abs(X - 1.8) < 1.6)] = (0.96, 0.93, 0.92)
    rgb[(Z > 2.8) & (Z <= 2.95) & (np.abs(X - 1.8) < 1.6)] *= 0.6
    # floor band
    rgb[(Z > 3.75)] *= 0.93
    return make_image("mbaarch_pink", rgb)


def tex_roof():
    h = w = 256
    rgb = np.ones((h, w, 3)) * np.array([0.74, 0.73, 0.70]) + noise(h, w, 30, 0.10)[..., None] + noise(h, w, 4, 0.04)[..., None]
    rgb[::32, :] *= 0.85; rgb[:, ::32] *= 0.85
    stain = noise(h, w, 80, 0.3)
    rgb *= (1 - np.clip(stain, 0, 1) * 0.4)[..., None]
    return make_image("mbaarch_roof", rgb)


def tex_paving():
    h = w = 256
    rgb = np.ones((h, w, 3)) * np.array([0.62, 0.58, 0.55]) + noise(h, w, 16, 0.07)[..., None]
    rgb[::64, :] *= 0.8; rgb[:, ::64] *= 0.8
    return make_image("mbaarch_paving", rgb)


def make_materials():
    M = {}
    M["glass"] = (pbr("ma_glass", rough=0.08, metal=0.35, image=tex_glass()), (5.0, 4.0))
    M["blueglass"] = (pbr("ma_blueglass", rough=0.1, metal=0.3, image=tex_blueglass()), (4.0, 4.0))
    M["clad"] = (pbr("ma_cladding", rough=0.35, metal=0.2, image=tex_cladding()), (4.8, 4.8))
    M["white"] = (pbr("ma_white", rough=0.5, image=tex_white()), (2.4, 2.4))
    M["pink"] = (pbr("ma_pink", rough=0.85, image=tex_pink()), (3.6, 4.0))
    M["roof"] = (pbr("ma_roof", rough=0.9, image=tex_roof()), (8.0, 8.0))
    M["paving"] = (pbr("ma_paving", rough=0.9, image=tex_paving()), (4.0, 4.0))
    M["louvre"] = (pbr("ma_louvre", lin((0.93, 0.93, 0.92)), 0.4, 0.1), (1, 1))
    M["yellow"] = (pbr("ma_yellow", lin((0.88, 0.70, 0.10)), 0.45), (1, 1))
    M["teal"] = (pbr("ma_teal", lin((0.30, 0.55, 0.60)), 0.5), (1, 1))
    M["steel"] = (pbr("ma_steel", lin((0.55, 0.57, 0.6)), 0.35, 0.8), (1, 1))
    M["sign"] = (pbr("ma_signblue", lin((0.12, 0.28, 0.62)), 0.5), (1, 1))
    M["text"] = (pbr("ma_text", (0.95, 0.95, 0.95), 0.4, emit=(0.5, 0.5, 0.5)), (1, 1))
    M["door"] = (pbr("ma_door", lin((0.40, 0.22, 0.12)), 0.6), (1, 1))
    M["dark"] = (pbr("ma_darkglass", lin((0.10, 0.13, 0.16)), 0.1, 0.4), (1, 1))
    return M


# ----------------------------------------------------------------------------- mesh builder with world-anchored UVs
class MB:
    def __init__(self, M):
        self.M = M; self.v = []; self.f = []; self.uv = []; self.mat = []; self.names = list(M.keys())

    def face(self, pts, m, origin=None):
        pts = [tuple(map(float, p)) for p in pts]
        tw, th = self.M[m][1]
        a, b, c = (np.array(p) for p in pts[:3])
        n = np.cross(b - a, c - a); n = n / (np.linalg.norm(n) + 1e-12)
        o = np.zeros(3) if origin is None else np.array(origin, float)
        if abs(n[2]) > 0.7:                       # horizontal
            uv = [((p[0] - o[0]) / tw, (p[1] - o[1]) / th) for p in pts]
        else:
            t = np.array([-n[1], n[0], 0.0]); t /= np.linalg.norm(t) + 1e-12   # "rightward" for a viewer facing the wall
            uv = [(float(np.dot(np.array(p) - o, t)) / tw, (p[2] - o[2]) / th) for p in pts]
        i0 = len(self.v); self.v += pts
        self.f.append(list(range(i0, i0 + len(pts)))); self.uv.append(uv); self.mat.append(self.names.index(m))

    def prism(self, poly, z0, z1, m_side, m_top=None, origin=None, bottom=False, skip_edges=()):
        """poly: 2D points CCW (from above)."""
        poly = [tuple(p) for p in poly]
        if signed_area(poly) < 0:
            poly = poly[::-1]
        n = len(poly)
        for i in range(n):
            if i in skip_edges:
                continue
            a, b = poly[i], poly[(i + 1) % n]
            ms = m_side[i] if isinstance(m_side, (list, tuple)) else m_side
            self.face([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], ms, origin)
        if m_top:
            self.face([(p[0], p[1], z1) for p in poly], m_top, origin)
        if bottom:
            self.face([(p[0], p[1], z0) for p in poly[::-1]], m_top or m_side, origin)

    def box(self, x0, y0, x1, y1, z0, z1, m, m_top=None, origin=None, bottom=False):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, m, m_top or m, origin, bottom)

    def cyl(self, cx, cy, r, z0, z1, m, seg=10):
        pts = [(cx + r * math.cos(2 * math.pi * k / seg), cy + r * math.sin(2 * math.pi * k / seg)) for k in range(seg)]
        self.prism(pts, z0, z1, m, None)

    def build(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for poly, uv in zip(me.polygons, self.uv):
            for li, u in zip(poly.loop_indices, uv):
                uvl.data[li].uv = u
        for key in self.names:
            me.materials.append(self.M[key][0])
        for poly, mi in zip(me.polygons, self.mat):
            poly.material_index = mi
        me.validate(); me.update()
        ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
        return ob


def signed_area(p):
    return 0.5 * sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))


def centroid(p):
    A = signed_area(p); cx = cy = 0
    for i in range(len(p)):
        x0, y0 = p[i]; x1, y1 = p[(i + 1) % len(p)]; c = x0 * y1 - x1 * y0
        cx += (x0 + x1) * c; cy += (y0 + y1) * c
    return cx / (6 * A), cy / (6 * A)


def text_obj(body, size, loc, mat, align="CENTER", extrude=0.03, rot=(math.pi / 2, 0, 0)):
    cu = bpy.data.curves.new("txt", "FONT"); cu.body = body; cu.size = size; cu.align_x = align
    cu.extrude = extrude; cu.resolution_u = 2
    ob = bpy.data.objects.new("txt_" + body[:8], cu); bpy.context.scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True)
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.active_object
    ob.data.materials.clear(); ob.data.materials.append(mat)
    return ob


# ----------------------------------------------------------------------------- one module (building)
H = 20.0          # roof slab (G+4, 4 m floors)
PAR = 21.4        # parapet top


def build(way_id, school, lid):
    M = make_materials()
    pts, tags = osm_way(way_id)
    if pts[0] == pts[-1] or math.dist(pts[0], pts[-1]) < 0.01:
        pts = pts[:-1]
    # front (east) edge = the edge whose midpoint has the largest x; its direction (pointing north) = +X local
    best = max(range(len(pts)), key=lambda i: (pts[i][0] + pts[(i + 1) % len(pts)][0]))
    a, b = pts[best], pts[(best + 1) % len(pts)]
    if b[1] < a[1]:
        a, b = b, a
    rot = math.atan2(b[1] - a[1], b[0] - a[0])
    cx, cy = centroid(pts)
    loc = to_local(pts, cx, cy, rot)
    if signed_area(loc) < 0:
        loc = loc[::-1]
    fa, fb = to_local([a, b], cx, cy, rot)
    yF = (fa[1] + fb[1]) / 2               # front line (east), outward = -Y
    x0, x1 = min(fa[0], fb[0]), max(fa[0], fb[0])
    L = x1 - x0
    print(lid, "anchor", cx, cy, math.degrees(rot), "front y", yF, "len", L, "local", loc)

    mb = MB(M)
    # main volume: front edge gets cladding (covered by facade), the rest pink
    n = len(loc)
    sides = []
    for i in range(n):
        p, q = loc[i], loc[(i + 1) % n]
        sides.append("clad" if abs(p[1] - yF) < 0.5 and abs(q[1] - yF) < 0.5 else "pink")
    mb.prism(loc, 0.0, H, sides, "roof", origin=(0, 0, 0))
    # parapet rim on the non-front edges (thin, inward)
    for i in range(n):
        if sides[i] == "clad":
            continue
        p, q = np.array(loc[i]), np.array(loc[(i + 1) % n])
        d = (q - p) / np.linalg.norm(q - p); inw = np.array([-d[1], d[0]])
        t = 0.3
        poly = [tuple(p), tuple(q), tuple(q + inw * t), tuple(p + inw * t)]
        mb.prism(poly, H, PAR - 0.4, "white", "white")
    # small plinth along pink sides
    for i in range(n):
        if sides[i] == "clad":
            continue
        p, q = np.array(loc[i]), np.array(loc[(i + 1) % n])
        d = (q - p) / np.linalg.norm(q - p); out = np.array([d[1], -d[0]])
        mb.prism([tuple(p), tuple(p + out * 0.6), tuple(q + out * 0.6), tuple(q)][::-1], 0, 0.45, "teal", "paving")

    # ---------------- front facade (east), along x0..x1 at y = yF
    yo = yF
    end_w = 1.4
    gw = round(0.30 * L, 1)                       # glass bay width
    pier = 2.6
    gx0 = (x0 + x1) / 2 - gw / 2; gx1 = gx0 + gw
    lv = [(x0 + end_w, gx0 - pier), (gx1 + pier, x1 - end_w)]   # louvre bays

    # white end piers (full height) + white L-frame
    for ex0, ex1 in ((x0, x0 + end_w), (x1 - end_w, x1)):
        mb.box(ex0, yo - 0.7, ex1, yo, 0, 8.4, "white")          # white L-frame upright
        mb.box(ex0, yo - 0.5, ex1, yo, 8.4, 19.3, "clad")         # grey surround of louvre bay
        mb.box(ex0, yo - 0.55, ex1, yo, 19.3, PAR, "white")       # parapet
    # dark-grey piers flanking glass bay, running up above parapet
    for px0, px1 in ((gx0 - pier, gx0), (gx1, gx1 + pier)):
        mb.box(px0, yo - 0.9, px1, yo, 0, PAR + 0.6, "clad", origin=(px0, 0, 0))
    # dark-grey head over the glass bay
    mb.box(gx0, yo - 0.5, gx1, yo, 18.8, PAR + 0.6, "clad")
    # glass curtain wall (two tiers, yellow transom band)
    mb.face([(gx0, yo - 0.05, 6.0), (gx1, yo - 0.05, 6.0), (gx1, yo - 0.05, 18.8), (gx0, yo - 0.05, 18.8)], "glass", origin=(gx0, 0, 6.0))
    mb.box(gx0, yo - 0.35, gx1, yo - 0.05, 9.0, 9.35, "yellow")
    # small yellow fins on top of the glass bay head
    for k in range(8):
        fx = gx0 + 0.6 + k * (gw - 1.2) / 7
        mb.box(fx - 0.15, yo - 0.55, fx + 0.15, yo - 0.25, PAR + 0.6, PAR + 1.1, "yellow")
    # ground floor behind portico: dark glass + timber doors
    mb.face([(gx0, yo - 0.04, 0.45), (gx1, yo - 0.04, 0.45), (gx1, yo - 0.04, 6.0), (gx0, yo - 0.04, 6.0)], "blueglass", origin=(gx0, 0, 0.45))
    nd = 4
    for k in range(nd):
        dx = gx0 + gw * (k + 0.5) / nd
        mb.box(dx - 1.1, yo - 0.12, dx + 1.1, yo - 0.04, 0.45, 3.4, "door")
        mb.box(dx - 0.9, yo - 0.14, dx + 0.9, yo - 0.12, 0.6, 2.4, "dark")

    for lx0, lx1 in lv:
        w = lx1 - lx0
        # ground floor: glass strip + dark cladding, white L frame band at 7.4..8.4 and white inner pier
        mb.face([(lx0, yo - 0.05, 0.45), (lx1, yo - 0.05, 0.45), (lx1, yo - 0.05, 2.6), (lx0, yo - 0.05, 2.6)], "blueglass", origin=(lx0, 0, 0.45))
        mb.box(lx0, yo - 0.6, lx1, yo, 7.4, 8.4, "white")
        # louvre zone: blue glass + white horizontal slats + vertical mullion fins
        mb.face([(lx0, yo - 0.05, 8.4), (lx1, yo - 0.05, 8.4), (lx1, yo - 0.05, 18.6), (lx0, yo - 0.05, 18.6)], "blueglass", origin=(lx0, 0, 8.4))
        z = 9.0
        while z < 18.4:
            mb.box(lx0 + 0.3, yo - 0.75, lx1 - 0.3, yo - 0.25, z, z + 0.14, "louvre")
            z += 0.72
        nfin = max(2, int(round(w / 6.5)))
        for k in range(nfin + 1):
            fx = lx0 + 0.3 + (w - 0.6) * k / nfin
            mb.box(fx - 0.09, yo - 0.8, fx + 0.09, yo - 0.05, 8.4, 18.6, "louvre")
        # grey frame head + white parapet with yellow block
        mb.box(lx0, yo - 0.45, lx1, yo, 18.6, 19.3, "clad")
        mb.box(lx0, yo - 0.55, lx1, yo, 19.3, PAR, "white")
        yc = (lx0 + lx1) / 2
        mb.box(yc - 2.6, yo - 0.65, yc + 2.6, yo - 0.4, 19.9, PAR - 0.15, "yellow")
        for fx in (lx0 + 0.8, lx1 - 0.8):
            mb.box(fx - 0.15, yo - 0.65, fx + 0.15, yo - 0.4, PAR - 0.6, PAR + 0.4, "yellow")

    # front plinth / paved strip
    mb.box(x0 - 0.5, yo - 2.0, x1 + 0.5, yo, 0, 0.45, "teal", "paving")

    # ---------------- portico (6 white columns, flat white canopy with teal fascia, glazed roof strip)
    px0, px1 = gx0 - 2.2, gx1 + 2.2
    pd = 7.0
    mb.box(px0, yo - pd - 0.6, px1, yo - 2.0, 0, 0.6, "teal", "paving")
    for s in range(3):                                         # steps
        mb.box(px0 + 1, yo - pd - 0.6 - (s + 1) * 0.4, px1 - 1, yo - pd - 0.6 - s * 0.4, 0, 0.6 - (s + 1) * 0.15, "paving")
    ncol = 6
    for k in range(ncol):
        fx = px0 + 0.6 + (px1 - px0 - 1.2) * k / (ncol - 1)
        mb.box(fx - 0.35, yo - pd + 0.25, fx + 0.35, yo - pd + 0.95, 0.6, 5.4, "louvre")
        mb.box(fx - 0.45, yo - pd + 0.15, fx + 0.45, yo - pd + 1.05, 0.6, 1.0, "louvre")
    mb.box(px0, yo - pd, px1, yo, 5.4, 5.75, "teal", "white")
    mb.box(px0 - 0.2, yo - pd - 0.2, px1 + 0.2, yo, 5.75, 6.35, "white", "white")
    mb.box(px0 + 1.5, yo - pd + 1.2, px1 - 1.5, yo - 1.2, 6.35, 6.45, "blueglass", "dark")

    # ---------------- rooftop: stair/lift rooms, water tanks, school name board
    xs = [p[0] for p in loc]; ys = [p[1] for p in loc]
    rx0, rx1, ry0, ry1 = max(xs[0], min(xs)) , max(xs), min(ys), max(ys)
    cxr = (min(xs) + max(xs)) / 2
    mb.box(cxr - 9, ry1 - 14, cxr - 3, ry1 - 8, H, H + 3.6, "white", "roof")
    mb.box(cxr + 6, ry1 - 15, cxr + 11, ry1 - 9, H, H + 3.6, "white", "roof")
    for k in range(3):
        mb.cyl(cxr - 2 + k * 2.6, ry1 - 5, 1.0, H + 3.6 - 3.6, H + 1.8, "white", seg=8)
    # big name board on the roof near the front, facing east
    bx0, bx1 = x1 - 16, x1 - 2
    bz0, bz1 = PAR + 0.8, PAR + 3.0
    by = yo + 3.0
    for fx in (bx0 + 0.5, (bx0 + bx1) / 2, bx1 - 0.5):
        mb.box(fx - 0.08, by, fx + 0.08, by + 0.16, H, bz0, "steel")
    mb.box(bx0, by - 0.1, bx1, by, bz0, bz1, "sign")

    # AC condenser rows + a raised rear roof slab (as in the aerials)
    for r in range(2):
        for k in range(6):
            ax = cxr - 12 + k * 3.2; ay = ry0 + 10 + r * 3.5
            mb.box(ax, ay, ax + 1.6, ay + 0.9, H, H + 1.1, "louvre", "steel")
    mb.box(min(xs) + 3, ry1 - 7, max(xs) - 3, ry1 - 1.2, H, H + 1.2, "white", "roof")
    body = mb.build(lid + "_body")
    objs = [body]
    # ---------------- lettering
    gm = (gx0 + gx1) / 2
    objs.append(text_obj("SRM", 1.25, (gm, yo - 0.1, 14.6), M["text"][0]))
    objs.append(text_obj(school, 0.95 if len(school) < 22 else 0.85, (gm, yo - 0.1, 12.9), M["text"][0]))
    bn = ("SRM " + school).upper()
    objs.append(text_obj(bn, min(1.0, 13.0 / (0.62 * len(bn))), ((bx0 + bx1) / 2, by - 0.12, bz0 + 0.75), M["text"][0], extrude=0.0))
    for o in objs[1:]:
        o.data.materials[0] = M["text"][0]

    # colliders (local): main body bbox (oriented with local axes) + portico
    colliders = [[(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 0.0, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2, PAR],
                 [(px0 + px1) / 2, yo - pd / 2, 0.0, (px1 - px0) / 2 + 0.2, pd / 2, 6.4]]
    return objs, (cx, cy, rot), colliders


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


REFS = [
    "https://webstor.srmist.edu.in/web_assets/srm_mainsite/files/2019/structure-and-infrastructure.pdf (photos: School of Architecture front elevation; both modules from the street; aerials from Tech Park)",
    "https://i.ibb.co/bLk4XNh/mba.png (SRM School of Management front, via https://jc8223.github.io/SrmExplorer/)",
    "https://newsitepreview.srmist.edu.in/?p=23972 (building list: M.B.A. Block plinth 1515 m2, MBA Annexure I/II)",
    "https://www.shiksha.com/college/srm-school-of-law-kattankulathur-chennai-225211/reviews (law block described as 5 floors)",
]

NOTE_COMMON = ("One continuous G+4 (~20 m roof, ~22 m parapet/frames) complex facing east onto the plaza in front of Tech Park; "
               "MBA (south) and Architecture (north) are identical modules: dark-grey ACP frame, central teal curtain wall with "
               "school name and yellow transom, flanking bays of white horizontal louvres over blue glass, white L-frame, "
               "white 6-column entrance portico, white parapet with yellow blocks, rooftop name board; side/rear walls SRM pink "
               "plaster with windows. Front from photos (high confidence); side/rear/roof details inferred from aerials (medium). ")

if __name__ == "__main__":
    only = os.environ.get("MBA_ONLY")
    noprev = os.environ.get("MBA_NOPREV")
    jobs = [(188582627, "School of Management", "mba_block", "MBA Block", [188582627],
             NOTE_COMMON + "OSM way 64399865 'SRM MBA Block' (123x15 m strip next to the University Building, ~250 m SW) is NOT "
             "replaced: every photo places the School of Management module at way 188582627 beside the Architecture module; "
             "64399865 is likely a mis-tagged/other building (possibly an MBA annexure/hostel) and could not be verified. "
             "The 2019 SRMIST doc also captions this module 'School of Law', so it may house Law too."),
            (188582615, "School of Architecture", "architecture_block", "Architecture Block", [188582615],
             NOTE_COMMON + "School of Architecture & Interior Design module; identical design to the MBA module (it is not a "
             "separately 'expressive' building — the photos show the shared modular facade).")]
    for wid, school, lid, name, rep, notes in jobs:
        if only and only != lid:
            continue
        reset()
        objs, anchor, col = build(wid, school, lid)
        export(objs, lid, name, anchor, col, replaces_osm_ids=rep, notes=notes, references=REFS)
        if not noprev:
            render_previews(lid, PREV, dist=70.0, target_z=9.0)
