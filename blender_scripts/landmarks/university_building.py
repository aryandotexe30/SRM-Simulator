"""SRM University Building ("UB"), SRM IST Kattankulathur — hand-built landmark.

Design brief (from reference photos, see source_assets/ref/university_building/):
  * 15-storey white neo-classical block (G+14, ~3.9 m floors -> ~59 m roof, ~62 m parapet), square plan with
    chamfered corners. Repainted white (~2023; earlier pink).
  * Base (G+2): tall blue-tinted glass strips with maroon mullions between white pilasters; "SRM Central Library /
    UNIVERSITY BUILDING" glass entrance on the main (south) face, checkered granite plaza in front.
  * Three upper tiers of tall round-arched blue glass windows (two groups of 5 per face + one per chamfer),
    separated by heavy white cornice bands; a blank central bay with relief medallions; SRM logo roundel near top.
  * Crowning cornice + balustrade parapet; rooftop steel-frame sign "SRM" over "UNIVERSITY"; lift/tank rooms.
  * Low G+2 white wings fill the rest of the OSM footprint; west wing has a columned portico with crenellated
    parapet and blue "UNIVERSITY BUILDING" board. Lawns, hedges, palms and a flagpole around.
Local frame: origin = OSM footprint centroid, +X along the long south edge (main facade faces local -Y).
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bpy
import numpy as np

LID = "university_building"
REF = os.path.join(GAME, "source_assets", "ref", LID)

# ---------------------------------------------------------------- scene reset
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

# ---------------------------------------------------------------- footprint / anchor
fp, tags = osm_way(718914045)
pts = fp[:-1] if fp[0] == fp[-1] else fp
A = cx = cy = 0.0
for i in range(len(pts)):
    x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % len(pts)]
    c = x0 * y1 - x1 * y0; A += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
A /= 2; AX, AY = cx / (6 * A), cy / (6 * A)
ROT = math.atan2(pts[2][1] - pts[1][1], pts[2][0] - pts[1][0])   # long south edge
LOC = to_local(pts, AX, AY, ROT)
print("anchor", AX, AY, ROT, "local fp", [(round(a, 1), round(b, 1)) for a, b in LOC])

# ---------------------------------------------------------------- procedural textures
rng = np.random.default_rng(7)


def fbm(h, w, octaves=5, seed=0):
    r = np.random.default_rng(seed); out = np.zeros((h, w))
    for o in range(octaves):
        s = 2 ** (o + 2)
        g = r.random((s + 1, s + 1))
        yy = np.linspace(0, s, h, endpoint=False); xx = np.linspace(0, s, w, endpoint=False)
        y0 = yy.astype(int); x0 = xx.astype(int); fy = (yy - y0)[:, None]; fx = (xx - x0)[None, :]
        fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
        a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
        out += ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy) / 2 ** o
    return out / out.max()


def tex_wall():
    h = w = 512
    n = fbm(h, w, 6, 1)
    base = np.array([0.90, 0.895, 0.87])
    img = base[None, None, :] * (0.95 + 0.06 * n[..., None])
    # faint panel joints every 1 m (tile = 4 m)
    yy = np.arange(h)[:, None]; xx = np.arange(w)[None, :]
    joint = ((yy % 128) < 2) | ((xx % 256) < 2)
    img[joint] *= 0.93
    # light rain streaking
    streak = fbm(8, w, 3, 2)[0][None, :] * (0.4 + 0.6 * (yy / h))
    img *= (1 - 0.04 * streak[..., None])
    return img


def tex_glass(frame=(0.55, 0.58, 0.62), panes=1, w=128, h=256):
    # one bay of glass (u 0..1 across window, v 0..1 = one 3.9 m floor)
    yy = np.linspace(0, 1, h)[:, None]; xx = np.linspace(0, 1, w)[None, :]
    g = np.zeros((h, w, 3))
    g[...] = np.array([0.02, 0.11, 0.26])
    g += (0.07 * yy)[..., None] * np.array([0.5, 0.8, 1.0])          # sky reflection towards top
    g += (0.05 * fbm(h, w, 3, 5))[..., None]
    fr = np.array(frame)
    m = (yy < 0.025) | (yy > 0.985) | (np.abs(yy - 0.72) < 0.008) | (xx < 0.03) | (xx > 0.97)
    for k in range(1, panes):
        m = m | (np.abs(xx - k / panes) < 0.025)
    g[np.broadcast_to(m, (h, w))] = fr
    return g


def tex_paving():
    h = w = 512
    yy, xx = np.mgrid[0:h, 0:w] / 512.0 * 4.0       # 4 m tile
    n = fbm(h, w, 5, 9)
    img = np.ones((h, w, 3)) * np.array([0.38, 0.38, 0.39])[None, None] * (0.8 + 0.4 * n[..., None])
    speck = rng.random((h, w)) > 0.85
    img[speck] *= 1.35
    # diagonal light slabs (rotated checker)
    a = (xx + yy) / 1.41; b = (xx - yy) / 1.41
    cell = ((np.floor(a / 1.41) + np.floor(b / 1.41)) % 2 == 0)
    fa = (a / 1.41) % 1; fb = (b / 1.41) % 1
    inner = cell & (fa > 0.08) & (fa < 0.92) & (fb > 0.08) & (fb < 0.92)
    img[inner] = np.array([0.86, 0.85, 0.82]) * (0.95 + 0.08 * n[inner][:, None])
    return img


def tex_green(c1, c2, seed):
    n = fbm(256, 256, 6, seed)[..., None]
    return np.array(c1)[None, None] * (1 - n) + np.array(c2)[None, None] * n


def tex_concrete():
    n = fbm(256, 256, 6, 11)[..., None]
    return np.array([0.55, 0.55, 0.53])[None, None] * (0.8 + 0.3 * n)


def tex_balustrade():
    # 1 m wide x 1.2 m tall tile: rails + vase balusters (painted, opaque)
    h, w = 128, 128
    yy, xx = np.mgrid[0:h, 0:w] / np.array([h, w])[:, None, None]
    img = np.ones((h, w, 3)) * 0.33
    img[(yy < 0.14) | (yy > 0.84)] = 0.93
    for c in (0.125, 0.375, 0.625, 0.875):
        prof = 0.055 + 0.035 * np.sin(np.clip((yy - 0.14) / 0.70, 0, 1) * math.pi) ** 2
        img[(np.abs(xx - c) < prof) & (yy >= 0.14) & (yy <= 0.84)] = 0.88
    return img


def tex_logo():
    s = 512
    yy, xx = (np.mgrid[0:s, 0:s] + 0.5) / s * 2 - 1
    r = np.hypot(xx, yy)
    img = np.ones((s, s, 3)) * 0.96
    blue = np.array([0.08, 0.20, 0.55]); gold = np.array([0.85, 0.66, 0.20])
    img[(r > 0.80) & (r < 0.98)] = blue
    img[(r > 0.97)] = gold
    ang = np.arctan2(yy, xx)
    dots = (r > 0.84) & (r < 0.94) & ((np.degrees(ang) % 12) < 6) & (yy > -0.3)
    img[dots] = 0.95                                             # stand-in for ring lettering
    # tree: trunk + crown blobs
    img[(np.abs(xx) < 0.07) & (yy > -0.55) & (yy < 0.0)] = blue
    for bx, by, br in ((0, 0.25, 0.38), (-0.3, 0.1, 0.25), (0.3, 0.1, 0.25), (0, 0.45, 0.25)):
        img[np.hypot(xx - bx, yy - by) < br] = blue
    img[(yy < -0.55) & (yy > -0.62) & (np.abs(xx) < 0.45)] = blue
    return img


def tex_flag():
    h, w = 64, 96
    img = np.ones((h, w, 3))
    img[: h // 3] = (0.07, 0.53, 0.03)
    img[2 * h // 3:] = (1.0, 0.6, 0.2)
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(yy - h / 2, xx - w / 2)
    img[(r < 9) & (r > 7)] = (0.0, 0.0, 0.5)
    return img


wall_img = make_image("ub_wall", tex_wall())
M = {}
M["wall"] = pbr("ub_wall", (1, 1, 1), 0.75, image=wall_img)
M["trim"] = pbr("ub_trim", (0.95, 0.94, 0.91), 0.6)
M["shadow"] = pbr("ub_reveal", (0.55, 0.56, 0.58), 0.8)
M["glass"] = pbr("ub_glass", (1, 1, 1), 0.06, 0.35, image=make_image("ub_glass", tex_glass()))
M["glass_pod"] = pbr("ub_glass_podium", (1, 1, 1), 0.06, 0.35,
                     image=make_image("ub_glass_podium", tex_glass((0.42, 0.10, 0.08), panes=2)))
M["storefront"] = pbr("ub_storefront", (0.30, 0.40, 0.45), 0.05, 0.7)
M["roof"] = pbr("ub_roof", (1, 1, 1), 0.9, image=make_image("ub_roof", tex_concrete()))
M["paving"] = pbr("ub_paving", (1, 1, 1), 0.8, image=make_image("ub_paving", tex_paving()))
M["lawn"] = pbr("ub_lawn", (1, 1, 1), 0.95, image=make_image("ub_lawn", tex_green((0.16, 0.36, 0.08), (0.30, 0.50, 0.12), 3)))
M["hedge"] = pbr("ub_hedge", (1, 1, 1), 0.95, image=make_image("ub_hedge", tex_green((0.05, 0.20, 0.04), (0.18, 0.36, 0.08), 4)))
M["balus"] = pbr("ub_balustrade", (1, 1, 1), 0.7, image=make_image("ub_balustrade", tex_balustrade()))
M["logo"] = pbr("ub_logo", (1, 1, 1), 0.5, image=make_image("ub_logo", tex_logo()))
M["flag"] = pbr("ub_flag", (1, 1, 1), 0.8, image=make_image("ub_flag", tex_flag()))
M["steel"] = pbr("ub_steel", (0.55, 0.57, 0.6), 0.4, 0.8)
M["signblue"] = pbr("ub_sign_blue", (0.05, 0.16, 0.50), 0.4, emit=(0.01, 0.03, 0.10))
M["signwhite"] = pbr("ub_sign_white", (0.95, 0.95, 0.95), 0.4, emit=(0.15, 0.15, 0.15))
M["kerb"] = pbr("ub_kerb", (0.85, 0.85, 0.82), 0.8)
M["granite"] = pbr("ub_granite", (0.16, 0.16, 0.17), 0.35)
M["trunk"] = pbr("ub_trunk", (0.40, 0.33, 0.25), 0.9)
M["frond"] = pbr("ub_frond", (0.12, 0.35, 0.08), 0.8)
M["maroon"] = pbr("ub_maroon", (0.45, 0.12, 0.10), 0.6)
UVS = {"wall": 4.0, "trim": 4.0, "roof": 6.0, "paving": 4.0, "lawn": 6.0, "hedge": 2.0, "balus": 1.0}


# ---------------------------------------------------------------- mesh builder
class MB:
    def __init__(self):
        self.v, self.f, self.uv, self.mi = [], [], [], []
        self.names = list(M.keys())

    def poly(self, P, mat, uvs=None):
        if uvs is None:
            s = UVS.get(mat, 4.0)
            nx = ny = nz = 0.0
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                nx += (a[1] - b[1]) * (a[2] + b[2]); ny += (a[2] - b[2]) * (a[0] + b[0]); nz += (a[0] - b[0]) * (a[1] + b[1])
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
            nx, ny, nz = nx / ln, ny / ln, nz / ln
            if abs(nz) > 0.7:
                uvs = [(p[0] / s, p[1] / s) for p in P]
            else:
                hl = math.hypot(nx, ny) or 1; tx, ty = -ny / hl, nx / hl
                uvs = [((p[0] * tx + p[1] * ty) / s, p[2] / s) for p in P]
        base = len(self.v)
        self.v += [tuple(p) for p in P]; self.uv += list(uvs)
        self.f.append(list(range(base, base + len(P)))); self.mi.append(self.names.index(mat))

    def prism(self, poly, z0, z1, mat, cap=None, bottom=False):
        ar = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
        if ar < 0:
            poly = poly[::-1]
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            self.poly([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], mat)
        if cap is not False:
            self.poly([(p[0], p[1], z1) for p in poly], cap or mat)
        if bottom:
            self.poly([(p[0], p[1], z0) for p in poly[::-1]], cap or mat)

    def box(self, cx, cy, z0, hx, hy, h, mat, rot=0.0, cap=None):
        c, s = math.cos(rot), math.sin(rot)
        P = [(cx + c * x - s * y, cy + s * x + c * y) for x, y in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
        self.prism(P, z0, z0 + h, mat, cap)

    def cyl(self, cx, cy, z0, r, h, mat, seg=8, r2=None):
        r2 = r if r2 is None else r2
        for i in range(seg):
            a0 = 2 * math.pi * i / seg; a1 = 2 * math.pi * (i + 1) / seg
            self.poly([(cx + r * math.cos(a0), cy + r * math.sin(a0), z0), (cx + r * math.cos(a1), cy + r * math.sin(a1), z0),
                       (cx + r2 * math.cos(a1), cy + r2 * math.sin(a1), z0 + h), (cx + r2 * math.cos(a0), cy + r2 * math.sin(a0), z0 + h)], mat)
        self.poly([(cx + r2 * math.cos(2 * math.pi * i / seg), cy + r2 * math.sin(2 * math.pi * i / seg), z0 + h) for i in range(seg)], mat)

    def build(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for k in self.names:
            me.materials.append(M[k])
        me.polygons.foreach_set("material_index", self.mi)
        uvl = me.uv_layers.new(name="UVMap")
        loop_uv = []
        for f in self.f:
            for vi in f:
                loop_uv.extend(self.uv[vi])
        uvl.data.foreach_set("uv", loop_uv)
        me.validate(); me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        # drop unused material slots
        used = sorted(set(self.mi))
        return ob


class Face:
    """vertical facade frame along edge a->b of a CCW polygon; n points outward."""
    def __init__(self, a, b):
        self.a = a; dx, dy = b[0] - a[0], b[1] - a[1]
        self.L = math.hypot(dx, dy); self.t = (dx / self.L, dy / self.L); self.n = (self.t[1], -self.t[0])

    def P(self, u, z, d=0.0):
        return (self.a[0] + self.t[0] * u + self.n[0] * d, self.a[1] + self.t[1] * u + self.n[1] * d, z)

    def P2(self, u, d):
        p = self.P(u, 0, d); return (p[0], p[1])

    def quad(self, mb, u0, u1, z0, z1, d, mat, uvs=None):
        mb.poly([self.P(u0, z0, d), self.P(u1, z0, d), self.P(u1, z1, d), self.P(u0, z1, d)], mat, uvs)

    def box(self, mb, u0, u1, z0, z1, d0, d1, mat, cap=None):
        mb.prism([self.P2(u0, d0), self.P2(u1, d0), self.P2(u1, d1), self.P2(u0, d1)], z0, z1, mat, cap)

    def arch(self, mb, uc, w, z0, zs, d, mat, seg=7, floor_h=3.9):
        r = w / 2; u0 = uc - r
        pts = [(uc - r, z0), (uc + r, z0), (uc + r, zs)]
        pts += [(uc + r * math.cos(math.pi * k / seg), zs + r * math.sin(math.pi * k / seg)) for k in range(1, seg)]
        pts += [(uc - r, zs)]
        mb.poly([self.P(u, z, d) for u, z in pts], mat, [((u - u0) / w, (z - z0) / floor_h) for u, z in pts])


def octagon(cx, cy, hx, hy, ch):
    return [(cx - hx + ch, cy - hy), (cx + hx - ch, cy - hy), (cx + hx, cy - hy + ch), (cx + hx, cy + hy - ch),
            (cx + hx - ch, cy + hy), (cx - hx + ch, cy + hy), (cx - hx, cy + hy - ch), (cx - hx, cy - hy + ch)]


def make_text(body, size, loc, rot_z, mat, extrude=0.08, align="CENTER", font_bold=True):
    cu = bpy.data.curves.new("txt_" + body[:10], "FONT")
    cu.body = body; cu.size = size; cu.extrude = extrude; cu.align_x = align; cu.align_y = "BOTTOM"
    cu.resolution_u = 3; cu.offset_x = 0
    ob = bpy.data.objects.new("txt_" + body[:10], cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = (math.radians(90), 0, rot_z)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    me.materials.clear(); me.materials.append(M[mat])
    mo = bpy.data.objects.new(ob.name + "_m", me)
    bpy.context.scene.collection.objects.link(mo)
    mo.location = ob.location; mo.rotation_euler = ob.rotation_euler
    bpy.data.objects.remove(ob, do_unlink=True)
    return mo


# ---------------------------------------------------------------- dimensions
FL = 3.9                       # floor height
NF = 15                        # G + 14
H_ROOF = NF * FL               # 58.5
TCX, TCY, THX, THY, TCH = -2.0, 0.0, 27.0, 27.0, 7.0
TIERS = [(12.0, 27.6), (27.6, 43.2), (43.2, 58.5)]   # arched-window tiers (4 floors each)

mb = MB()
tower = octagon(TCX, TCY, THX, THY, TCH)

# --- core walls
mb.prism(tower, 0.0, H_ROOF, "wall", cap="roof")
# plinth
mb.prism(octagon(TCX, TCY, THX + 0.4, THY + 0.4, TCH + 0.17), 0.0, 0.7, "granite", cap="granite")

# --- cornices (stepped bands) at podium top, between tiers, crown
def band(z, h, d, mat="trim"):
    mb.prism(octagon(TCX, TCY, THX + d, THY + d, TCH + d * 0.414), z, z + h, mat)

for z in (11.4, 27.0, 42.6):
    band(z, 0.35, 0.35); band(z + 0.35, 0.5, 0.65); band(z + 0.85, 0.25, 0.4)
band(H_ROOF - 1.4, 0.5, 0.4); band(H_ROOF - 0.9, 0.9, 0.9)               # crown cornice
# parapet with balustrade + solid pedestals
par = octagon(TCX, TCY, THX + 0.5, THY + 0.5, TCH + 0.2)
for i in range(8):
    f = Face(par[i], par[(i + 1) % 8])
    f.quad(mb, 0, f.L, H_ROOF, H_ROOF + 1.4, 0.0, "balus", [(0, 0), (f.L, 0), (f.L, 1), (0, 1)])
    f.quad(mb, f.L, 0, H_ROOF, H_ROOF + 1.4, -0.25, "trim")                 # inner face
    f.box(mb, -0.1, f.L + 0.1, H_ROOF + 1.4, H_ROOF + 1.7, 0.1, -0.35, "trim")
    nped = max(1, int(f.L // 6))
    for k in range(nped + 1):
        u = f.L * k / nped
        f.box(mb, u - 0.35, u + 0.35, H_ROOF, H_ROOF + 1.85, 0.12, -0.3, "trim")

# --- facades
logo_spots = []
for i in range(8):
    a, b = tower[i], tower[(i + 1) % 8]
    f = Face(a, b)
    main = f.L > 20
    # podium: tall glass strips between pilasters
    if main:
        ws, pitch = 2.4, 4.0
        nstr = int((f.L - 2) // pitch)
        u_start = (f.L - nstr * pitch) / 2
        for k in range(nstr):
            uc = u_start + pitch * (k + 0.5)
            if i == 0 and abs(uc - f.L / 2) < 8:      # entrance zone on south face
                continue
            f.quad(mb, uc - ws / 2, uc + ws / 2, 1.0, 11.0, 0.03, "glass_pod",
                   [(0, 1.0 / FL), (1, 1.0 / FL), (1, 11.0 / FL), (0, 11.0 / FL)])
            f.box(mb, uc - ws / 2 - 0.15, uc + ws / 2 + 0.15, 0.7, 1.0, 0.0, 0.25, "trim")
        for k in range(nstr + 1):
            u = u_start + pitch * k
            f.box(mb, u - 0.45, u + 0.45, 0.7, 11.4, 0.0, 0.35, "wall")
    else:
        f.quad(mb, f.L / 2 - 1.2, f.L / 2 + 1.2, 1.0, 11.0, 0.03, "glass_pod",
               [(0, 1.0 / FL), (1, 1.0 / FL), (1, 11.0 / FL), (0, 11.0 / FL)])
    # arched tiers
    for (z0, z1) in TIERS:
        zb = z0 + 1.3
        zt = z1 - 1.0
        if main:
            w, pitch = 1.7, 3.1
            for g in (-1, 1):
                gc = f.L / 2 + g * 12.0
                for k in range(5):
                    uc = gc + (k - 2) * pitch
                    r = w / 2
                    f.arch(mb, uc, w + 0.36, zb - 0.1, zt - r, 0.015, "shadow")
                    f.arch(mb, uc, w, zb, zt - r, 0.03, "glass")
                    f.box(mb, uc - r - 0.12, uc + r + 0.12, zb - 0.45, zb, 0.0, 0.3, "trim")   # sill
                    f.box(mb, uc - 0.25, uc + 0.25, zt - 0.05, zt + 0.35, 0.0, 0.22, "trim")    # keystone
                for k in range(6):                                                           # pilasters
                    u = gc + (k - 2.5) * pitch
                    f.box(mb, u - 0.32, u + 0.32, z0 + 0.6, z1 - 0.6, 0.0, 0.3, "wall")
                    f.box(mb, u - 0.42, u + 0.42, z1 - 1.0, z1 - 0.6, 0.0, 0.38, "trim")      # capital
            # blank central bay: relief roundel + framing panel
            f.box(mb, f.L / 2 - 4.0, f.L / 2 + 4.0, z0 + 1.5, z0 + 1.8, 0.0, 0.12, "trim")
            f.box(mb, f.L / 2 - 4.0, f.L / 2 + 4.0, z1 - 1.8, z1 - 1.5, 0.0, 0.12, "trim")
            if z0 < 40:
                cz = (z0 + z1) / 2
                pr = [f.P(f.L / 2 + 1.6 * math.cos(2 * math.pi * k / 12), cz + 1.6 * math.sin(2 * math.pi * k / 12), 0.1) for k in range(12)]
                mb.poly(pr, "trim")
                pr = [f.P(f.L / 2 + 1.1 * math.cos(2 * math.pi * k / 12), cz + 1.1 * math.sin(2 * math.pi * k / 12), 0.16) for k in range(12)]
                mb.poly(pr, "shadow")
            else:
                logo_spots.append((f, (z0 + z1) / 2 + 0.5))
        else:
            r = 0.9
            f.arch(mb, f.L / 2, 2.16, zb - 0.1, zt - r, 0.015, "shadow")
            f.arch(mb, f.L / 2, 1.8, zb, zt - r, 0.03, "glass")
            f.box(mb, f.L / 2 - 1.05, f.L / 2 + 1.05, zb - 0.45, zb, 0.0, 0.3, "trim")
            for u in (0.6, f.L - 0.6):
                f.box(mb, u - 0.5, u + 0.5, z0 + 0.6, z1 - 0.6, 0.0, 0.35, "wall")

# SRM logo roundels on the top tier of each main face
for f, cz in logo_spots:
    seg = 20; R = 2.6
    ring = [f.P(f.L / 2 + R * math.cos(2 * math.pi * k / seg), cz + R * math.sin(2 * math.pi * k / seg), 0.18) for k in range(seg)]
    mb.poly(ring, "logo", [(0.5 + 0.5 * math.cos(2 * math.pi * k / seg), 0.5 + 0.5 * math.sin(2 * math.pi * k / seg)) for k in range(seg)])
    ring2 = [f.P(f.L / 2 + (R + 0.3) * math.cos(2 * math.pi * k / seg), cz + (R + 0.3) * math.sin(2 * math.pi * k / seg), 0.12) for k in range(seg)]
    mb.poly(ring2, "trim")

# --- main entrance (south face, edge 0): glass box + signage fascia + canopy + steps
fs = Face(tower[0], tower[1])
uc = fs.L / 2
fs.box(mb, uc - 7.5, uc + 7.5, 0.0, 6.0, 0.0, 3.0, "storefront", cap="trim")      # glass lobby
fs.box(mb, uc - 7.8, uc + 7.8, 6.0, 8.6, 0.0, 3.4, "trim", cap="roof")            # white fascia band
for k in range(7):                                                                 # mullions
    u = uc - 7.5 + 2.5 * k
    fs.box(mb, u - 0.08, u + 0.08, 0.0, 6.0, 2.98, 3.08, "steel")
fs.box(mb, uc - 2.2, uc + 2.2, 0.0, 3.0, 3.06, 3.1, "granite")                     # doors
for s in range(3):                                                                 # steps
    fs.box(mb, uc - 9.0 + s * 0.4, uc + 9.0 - s * 0.4, 0.0, 0.18 * (s + 1), 3.0, 6.2 - s * 0.9, "granite")
ent_text = []
p = fs.P(uc + 1.2, 7.55, 3.45)
ent_text.append(make_text("SRM Central Library", 1.05, p, 0.0, "signblue"))
p = fs.P(uc + 1.2, 6.55, 3.45)
ent_text.append(make_text("UNIVERSITY BUILDING", 0.6, p, 0.0, "signblue"))
lg = fs.P(uc - 6.0, 7.3, 3.42)
seg = 16
mb.poly([fs.P(uc - 6.0 + 1.0 * math.cos(2 * math.pi * k / seg), 7.3 + 1.0 * math.sin(2 * math.pi * k / seg), 3.42) for k in range(seg)],
        "logo", [(0.5 + 0.5 * math.cos(2 * math.pi * k / seg), 0.5 + 0.5 * math.sin(2 * math.pi * k / seg)) for k in range(seg)])

# --- rooftop: machine rooms, tanks, sign frame "SRM / UNIVERSITY"
mb.box(TCX - 8, TCY + 6, H_ROOF, 5.0, 4.0, 4.5, "wall", cap="roof")
mb.box(TCX + 9, TCY + 6, H_ROOF, 4.0, 3.5, 4.5, "wall", cap="roof")
mb.box(TCX, TCY - 2, H_ROOF, 9.0, 7.0, 1.2, "trim", cap="roof")                    # skylight curb (atrium)
mb.poly([(TCX - 8.5, TCY - 8.5, H_ROOF + 1.6), (TCX + 8.5, TCY - 8.5, H_ROOF + 1.6), (TCX + 8.5, TCY + 4.5, H_ROOF + 1.6),
         (TCX - 8.5, TCY + 4.5, H_ROOF + 1.6)], "glass", [(0, 0), (4, 0), (4, 3), (0, 3)])
for k in range(3):
    mb.cyl(TCX + 14 + k * 3.2, TCY + 16, H_ROOF, 1.3, 2.4, "maroon", 8)
SX, SY, SZ = TCX - 4.0, TCY - THY + 3.0, H_ROOF + 1.7                               # sign near south edge
for x in (-8.0, -3.0, 3.0, 8.0):
    mb.box(SX + x, SY + 0.6, SZ - 1.7, 0.12, 0.12, 9.2, "steel")
    mb.box(SX + x, SY + 2.5, SZ - 1.7, 0.1, 0.1, 7.0, "steel")
mb.box(SX, SY + 0.6, SZ + 2.6, 8.4, 0.1, 0.15, "steel"); mb.box(SX, SY + 0.6, SZ + 6.8, 8.4, 0.1, 0.15, "steel")
mb.box(SX, SY + 0.35, SZ + 0.2, 9.0, 0.12, 2.3, "signwhite")                       # UNIVERSITY board
sign_text = [make_text("UNIVERSITY", 2.0, (SX, SY + 0.18, SZ + 0.45), 0.0, "signblue", 0.12),
             make_text("SRM", 5.0, (SX, SY + 0.45, SZ + 2.8), 0.0, "signblue", 0.35)]

# --- low G+2 wings filling the rest of the OSM footprint
WH = 12.6
west = [(LOC[1][0] + 0.8, LOC[1][1] + 0.8), (TCX - THX, LOC[1][1] + 0.8), (TCX - THX, 10.0), (LOC[0][0] + 0.8, 8.0)]
se_x_top = 26.5
se = [(TCX + THX, LOC[2][1] + 0.8), (LOC[2][0] - 2.0, LOC[2][1] + 0.8), (se_x_top, 16.0), (TCX + THX, 16.0)]
for poly in (west, se):
    mb.prism(poly, 0.0, WH, "wall", cap="roof")
    if sum(poly[i][0] * poly[(i + 1) % 4][1] - poly[(i + 1) % 4][0] * poly[i][1] for i in range(4)) < 0:
        poly = poly[::-1]
    for i in range(4):
        f = Face(poly[i], poly[(i + 1) % 4])
        if f.L < 3:
            continue
        # balustrade parapet + cornice
        f.box(mb, 0, f.L, WH - 0.6, WH - 0.2, 0.0, 0.45, "trim")
        f.quad(mb, 0, f.L, WH, WH + 1.1, 0.0, "balus", [(0, 0), (f.L, 0), (f.L, 1), (0, 1)])
        f.box(mb, 0, f.L, WH + 1.1, WH + 1.35, 0.1, -0.25, "trim")
        # two floors of windows (glass bands with piers)
        n = int(f.L // 3.4)
        if n < 1:
            continue
        u0 = (f.L - n * 3.4) / 2
        for k in range(n):
            u = u0 + 3.4 * (k + 0.5)
            for zz in (0.9, 4.8, 8.7):
                f.quad(mb, u - 1.1, u + 1.1, zz, zz + 2.4, 0.03, "glass_pod", [(0, 0), (1, 0), (1, 0.62), (0, 0.62)])
                f.box(mb, u - 1.25, u + 1.25, zz - 0.25, zz, 0.0, 0.2, "trim")
        for zz in (4.1, 8.0):
            f.box(mb, 0, f.L, zz, zz + 0.3, 0.0, 0.25, "trim")

# west portico (faces local -X) with crenellated parapet and blue "UNIVERSITY BUILDING" board
PX = west[0][0]
PY = -10.0
for yy in (-4.5, -1.5, 1.5, 4.5):
    mb.cyl(PX - 4.2, PY + yy, 0.3, 0.35, 5.4, "trim", 10)
    mb.box(PX - 4.2, PY + yy, 0.0, 0.5, 0.5, 0.3, "trim")
mb.box(PX - 2.2, PY, 5.7, 2.4, 6.2, 1.0, "trim", cap="roof")
for k in range(9):
    mb.box(PX - 4.45, PY - 5.6 + k * 1.4, 6.7, 0.18, 0.35, 0.6, "trim")
mb.box(PX - 2.2, PY, 0.0, 2.4, 5.8, 0.3, "granite")
mb.box(PX - 4.0, PY, 7.4, 0.06, 4.8, 1.3, "signblue")
for yy in (-3.5, 3.5):
    mb.box(PX - 3.9, PY + yy, 6.7, 0.06, 0.06, 0.8, "steel")
ent_text.append(make_text("UNIVERSITY BUILDING", 0.85, (PX - 4.08, PY, 7.62), -math.pi / 2, "signwhite", 0.04))

# ---------------------------------------------------------------- landscaping (within ~15 m)
SY0 = TCY - THY                     # south facade line
# plaza: checkered granite paving in front of the south face
mb.poly([(-42, SY0 - 16, 0.04), (42, SY0 - 16, 0.04), (42, SY0, 0.04), (-42, SY0, 0.04)], "paving")
# perimeter apron around the rest
mb.prism([(-48, SY0 - 16), (48, SY0 - 16), (48, 44), (-48, 44)], -0.02, 0.02, "lawn", cap="lawn")
mb.poly([(-48, SY0 + 0.0, 0.03), (-36.0, SY0, 0.03), (-36.0, 26, 0.03), (-48, 26, 0.03)], "paving")
# hedge planters on the plaza (low kerbed boxes)
for x0 in (-34, -22, 14, 26):
    mb.box(x0 + 4, SY0 - 9, 0.0, 4.5, 1.2, 0.45, "kerb", cap="hedge")
    mb.box(x0 + 4, SY0 - 9, 0.45, 4.2, 0.9, 0.5, "hedge")
for x0 in (-40, 40):
    mb.box(x0, SY0 - 5, 0.0, 1.5, 4.0, 0.45, "kerb", cap="hedge")
# foundation hedges along facade
for x0, x1 in ((-29, -14), (10, 25)):
    mb.box((x0 + x1) / 2 + TCX, SY0 - 1.2, 0.0, (x1 - x0) / 2, 0.8, 0.9, "hedge")
# flagpole on the plaza
FX, FY = TCX - 14.0, SY0 - 12.0
mb.cyl(FX, FY, 0.0, 1.2, 0.5, "granite", 8)
mb.cyl(FX, FY, 0.5, 0.09, 13.0, "steel", 6, 0.05)
mb.poly([(FX, FY, 12.9), (FX + 3.0, FY, 12.9), (FX + 3.0, FY, 14.9), (FX, FY, 14.9)], "flag", [(0, 0), (1, 0), (1, 1), (0, 1)])
mb.poly([(FX, FY, 12.9), (FX, FY, 14.9), (FX + 3.0, FY, 14.9), (FX + 3.0, FY, 12.9)], "flag", [(0, 0), (0, 1), (1, 1), (1, 0)])

# palms
def palm(x, y, h):
    mb.cyl(x, y, 0.0, 0.25, h, "trunk", 6, 0.18)
    for k in range(7):
        a = 2 * math.pi * k / 7 + 0.3
        ca, sa = math.cos(a), math.sin(a); L = 3.0
        tip = (x + ca * L, y + sa * L, h - 1.2); mid = (x + ca * L * 0.5, y + sa * L * 0.5, h + 0.4)
        px, py = -sa * 0.45, ca * 0.45
        base = (x, y, h)
        mb.poly([base, (mid[0] + px, mid[1] + py, mid[2]), tip, (mid[0] - px, mid[1] - py, mid[2])], "frond")
        mb.poly([base, (mid[0] - px, mid[1] - py, mid[2]), tip, (mid[0] + px, mid[1] + py, mid[2])], "frond")

for x in (-44, -30, 22, 36, 44):
    palm(x, SY0 - 14, 9.0 + (x % 3))
for y in (-15, 0, 15, 30):
    palm(-45, y, 9.5)
    palm(44, y + 6, 10.0)

main_ob = mb.build("ub_main")
objs = [main_ob] + ent_text + sign_text

tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
print("TRIS", tris)

colliders = [
    [TCX, TCY, 0.0, THX + 0.5, THY + 0.5, H_ROOF + 1.8],
    [sum(p[0] for p in west) / 4, sum(p[1] for p in west) / 4, 0.0,
     (max(p[0] for p in west) - min(p[0] for p in west)) / 2, (max(p[1] for p in west) - min(p[1] for p in west)) / 2, WH + 1.3],
    [(TCX + THX + LOC[2][0] - 2.0) / 2 - 2.0, (LOC[2][1] + 16) / 2, 0.0, (LOC[2][0] - 2.0 - TCX - THX) / 2 - 2.0, (16 - LOC[2][1]) / 2, WH + 1.3],
    [TCX, SY0 - 1.5, 0.0, 9.0, 1.6, 8.6],                 # entrance lobby
    [PX - 2.5, PY, 0.0, 2.3, 6.0, 7.0],                   # west portico
]

if "--nopreview" not in sys.argv:
    render_previews(LID, os.path.join(REF, "previews"), dist=120.0, target_z=24.0)

export(objs, LID, "SRM University Building", anchor=(AX, AY, ROT), colliders=colliders,
       replaces_osm_ids=[718914045],
       notes=("G+14 (15 floors x 3.9 m = 58.5 m roof, ~62 m parapet, ~68 m to top of rooftop SRM sign). White chamfered "
              "square tower with 3 tiers of arched blue-glass windows, glass-strip podium, south entrance plaza "
              "('SRM Central Library'), low G+2 wings filling OSM footprint, west portico. Main facade = local -Y (south)."),
       references=["https://commons.wikimedia.org/wiki/File:SRMIST_University_Block.jpg",
                   "https://www.youtube.com/watch?v=UPKvoNaDONk", "https://www.youtube.com/watch?v=O4PQIIFtnh4",
                   "https://www.youtube.com/watch?v=qK89BA22eWM", "https://www.youtube.com/watch?v=loO74CXsF6E",
                   "https://www.youtube.com/watch?v=FouOfdGPMVY",
                   "https://newsitepreview.srmist.edu.in/library"])
