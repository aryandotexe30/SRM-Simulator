"""
Chemistry Lab block (Department of Chemistry labs), SRM IST Kattankulathur  — landmark id: chemistry_lab

Evidence / location (see export notes):
  * SRM building register lists "Canteen Extension (Chemistry Lab)  G+2  1770 sq.m" (=> ~590 m2 per floor)
    and older lab lists put Chemistry Labs I-IV in the old-campus Main Block area.
  * OSM way 1429494686 (building=college, unnamed, 631 m2, 48.3 x 13.1 m) sits ~130 m west of the Main Block
    and matches that plinth almost exactly -> reused as footprint.
Design brief (evidence-based, typical SRM old-campus lab block):
  * G+2 RCC frame, 3.6 m floor-to-floor on a 0.6 m plinth, flat roof with 1 m parapet, stair "mumty" at east end
    carrying black water tanks.
  * Cream plaster walls, terracotta-red pilasters every 4 m, white slab bands, grey RCC sunshades (chajjas)
    over aluminium-framed windows; wall exhaust fans above lab windows.
  * Back (south) facade: grey PVC fume-hood exhaust ducts running up the wall to cowled stacks above the roof,
    AC outdoor units on brackets. Roof: mushroom exhaust fans, duct runs, AC condensers.
  * North (road) facade: central entrance porch with canopy on two columns, steps + ramp, navy signboard
    "DEPARTMENT OF CHEMISTRY", gas-cylinder cage at the west end.
"""
import os, sys, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bmesh

random.seed(7)
LID = "chemistry_lab"

# ---------------------------------------------------------------- clean scene
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()

# ---------------------------------------------------------------- procedural textures
def fbm(h, w, octaves=6, seed=0, base=4):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        g = rng.random((n, n))
        ys = np.linspace(0, n, h, endpoint=False); xs = np.linspace(0, n, w, endpoint=False)
        y0 = ys.astype(int); x0 = xs.astype(int); fy = (ys - y0)[:, None]; fx = (xs - x0)[None, :]
        fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
        y1 = (y0 + 1) % n; x1 = (x0 + 1) % n
        a = g[y0][:, x0]; b = g[y0][:, x1]; c = g[y1][:, x0]; d = g[y1][:, x1]
        out += amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy)
        tot += amp; amp *= 0.5
    return out / tot


def tint(base, n, k=0.25):
    return np.clip(np.array(base)[None, None, :] * (1 - k / 2 + k * n[..., None]), 0, 1)


S = 512
# plaster: cream with monsoon streaks (row 0 = bottom)
n = fbm(S, S, 6, 1)
streak = fbm(S, 64, 4, 2, base=2)
streak = np.repeat(streak, S // 64, axis=1)
streak = np.clip(streak * 1.6 - 0.75, 0, 1) * np.linspace(0.2, 1.0, S)[:, None] ** 0.5
plaster = tint((0.86, 0.80, 0.65), n, 0.22) * (1 - 0.22 * streak[..., None])
img_plaster = make_image("chem_plaster", plaster)

# terracotta cladding (brick tiles)
n = fbm(256, 256, 5, 3)
cl = tint((0.60, 0.30, 0.20), n, 0.3)
yy, xx = np.mgrid[0:256, 0:256]
row = yy // 32
mort = ((yy % 32) < 3) | (((xx + (row % 2) * 32) % 64) < 3)
cl[mort] = (0.78, 0.74, 0.68)
img_clad = make_image("chem_clad", cl)

# roof concrete
n = fbm(S, S, 6, 4); n2 = fbm(S, S, 3, 5, base=2)
roof = tint((0.60, 0.56, 0.50), n, 0.3) * (0.8 + 0.2 * n2[..., None])
img_roof = make_image("chem_roof", roof)

# window atlas 2x2 variants (each cell 256x256 ~ 2.6 x 1.5 m window)
W = np.zeros((512, 512, 3))
for ci in range(4):
    cy0, cx0 = (ci // 2) * 256, (ci % 2) * 256
    cell = np.zeros((256, 256, 3))
    gy = np.linspace(0, 1, 256)[:, None]
    glass = np.stack([0.18 + 0.20 * gy, 0.28 + 0.22 * gy, 0.30 + 0.25 * gy], -1) * np.ones((256, 256, 1))
    cell[:] = glass
    # interior: blinds / lab shelves in some panes
    panes = [(0, 85), (85, 170), (170, 256)]
    for pi, (a, b) in enumerate(panes):
        r = (ci * 3 + pi) % 4
        if r == 0:   # blinds
            cell[30:200, a:b] = np.where((np.arange(30, 200) % 8 < 5)[:, None, None], (0.75, 0.74, 0.70), (0.45, 0.45, 0.42))
        elif r == 1:  # interior lit
            cell[20:180, a:b] = cell[20:180, a:b] * 1.1 + np.array((0.05, 0.045, 0.02))
        elif r == 2:  # sliding open: dark
            cell[20:236, a:b] *= 0.45
    # top hopper vent strip
    cell[200:256] = (0.30, 0.38, 0.40)
    cell[200:256, :, :] *= np.where((np.arange(256) % 10 < 5)[None, :, None], 1.0, 0.7)
    # aluminium frame
    f = (0.72, 0.73, 0.74)
    cell[:7] = f; cell[-7:] = f; cell[:, :7] = f; cell[:, -7:] = f
    cell[196:204] = f
    for x in (85, 170):
        cell[:, x - 3:x + 3] = f
    W[cy0:cy0 + 256, cx0:cx0 + 256] = cell
img_win = make_image("chem_windows", W)

# louvre / jali for staircase & exhaust fans (256)
L = np.zeros((256, 256, 3))
L[:] = (0.80, 0.78, 0.72)
yy, xx = np.mgrid[0:256, 0:256]
holes = ((yy % 32) > 6) & ((xx % 32) > 6)
L[holes] = (0.12, 0.12, 0.13)
img_jali = make_image("chem_jali", L)

F = np.zeros((128, 128, 3)); F[:] = (0.55, 0.57, 0.58)
yy, xx = np.mgrid[0:128, 0:128]
r = np.hypot(yy - 64, xx - 64)
F[r < 54] = (0.15, 0.15, 0.16)
F[(r < 54) & ((yy % 10) < 3)] = (0.62, 0.63, 0.64)
F[r < 10] = (0.4, 0.4, 0.42)
img_fan = make_image("chem_fan", F)

# door (glass double door with steel frame)
D = np.zeros((256, 256, 3))
gy = np.linspace(0, 1, 256)[:, None]
D[:] = np.stack([0.15 + 0.15 * gy, 0.22 + 0.15 * gy, 0.25 + 0.2 * gy], -1) * np.ones((256, 256, 1))
fr = (0.35, 0.36, 0.38)
D[:10] = fr; D[-10:] = fr; D[:, :10] = fr; D[:, -10:] = fr; D[:, 123:133] = fr; D[110:120] = fr
img_door = make_image("chem_door", D)

# stone paving / steps
n = fbm(256, 256, 5, 9)
ST = tint((0.55, 0.53, 0.50), n, 0.35)
ST[(np.arange(256) % 64 < 2)] *= 0.6
ST[:, (np.arange(256) % 64 < 2)] *= 0.6
img_stone = make_image("chem_stone", ST)

M = dict(
    plaster=pbr("chem_plaster", rough=0.9, image=img_plaster),
    clad=pbr("chem_clad", rough=0.85, image=img_clad),
    band=pbr("chem_band", (0.90, 0.89, 0.85), 0.85),
    chajja=pbr("chem_chajja", (0.66, 0.65, 0.62), 0.9),
    roof=pbr("chem_roof", rough=0.95, image=img_roof),
    win=pbr("chem_win", rough=0.25, image=img_win),
    jali=pbr("chem_jali", rough=0.9, image=img_jali),
    fan=pbr("chem_fan", rough=0.5, metal=0.4, image=img_fan),
    door=pbr("chem_door", rough=0.3, image=img_door),
    stone=pbr("chem_stone", rough=0.9, image=img_stone),
    pvc=pbr("chem_pvc", (0.42, 0.44, 0.45), 0.5),
    galv=pbr("chem_galv", (0.70, 0.72, 0.74), 0.35, 0.8),
    tank=pbr("chem_tank", (0.05, 0.05, 0.05), 0.6),
    acunit=pbr("chem_ac", (0.80, 0.80, 0.78), 0.5),
    dark=pbr("chem_dark", (0.12, 0.12, 0.13), 0.7),
    sign=pbr("chem_sign", (0.02, 0.05, 0.20), 0.85),
    letters=pbr("chem_letters", (0.97, 0.97, 0.95), 0.4, emit=(0.25, 0.25, 0.25)),
    gold=pbr("chem_gold", (0.85, 0.65, 0.20), 0.35, 0.6),
    cyl_red=pbr("chem_cyl", (0.65, 0.08, 0.06), 0.45),
    cyl_blk=pbr("chem_cyl2", (0.08, 0.08, 0.08), 0.45),
    mesh=pbr("chem_mesh", (0.30, 0.42, 0.30), 0.6, 0.3),
    rail=pbr("chem_rail", (0.25, 0.25, 0.27), 0.5, 0.6),
)
MAT_LIST = list(M.values())
MI = {m.name: i for i, m in enumerate(MAT_LIST)}


# ---------------------------------------------------------------- mesh builder
class MB:
    def __init__(self):
        self.v, self.f, self.uv, self.mi = [], [], [], []

    def face(self, pts, uvs, mat):
        b = len(self.v)
        self.v += [tuple(p) for p in pts]
        self.f.append(tuple(range(b, b + len(pts))))
        self.uv.append([tuple(u) for u in uvs])
        self.mi.append(MI[M[mat].name])

    def quad(self, p0, p1, p2, p3, mat, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        self.face([p0, p1, p2, p3], uv, mat)

    def box(self, x0, y0, z0, x1, y1, z1, mat, tile=4.0, faces="xXyYzZ"):
        t = tile
        if "z" in faces: self.face([(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], [(x0/t, y0/t), (x0/t, y1/t), (x1/t, y1/t), (x1/t, y0/t)], mat)
        if "Z" in faces: self.face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [(x0/t, y0/t), (x1/t, y0/t), (x1/t, y1/t), (x0/t, y1/t)], mat)
        if "y" in faces: self.face([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], [(x0/t, z0/t), (x1/t, z0/t), (x1/t, z1/t), (x0/t, z1/t)], mat)
        if "Y" in faces: self.face([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], [(-x1/t, z0/t), (-x0/t, z0/t), (-x0/t, z1/t), (-x1/t, z1/t)], mat)
        if "x" in faces: self.face([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], [(-y1/t, z0/t), (-y0/t, z0/t), (-y0/t, z1/t), (-y1/t, z1/t)], mat)
        if "X" in faces: self.face([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], [(y0/t, z0/t), (y1/t, z0/t), (y1/t, z1/t), (y0/t, z1/t)], mat)

    def cyl(self, cx, cy, z0, z1, r, mat, n=12, caps=True, r1=None):
        r1 = r if r1 is None else r1
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p = lambda a, rr, z: (cx + rr * math.cos(a), cy + rr * math.sin(a), z)
            self.face([p(a0, r, z0), p(a1, r, z0), p(a1, r1, z1), p(a0, r1, z1)],
                      [(i / n, 0), ((i + 1) / n, 0), ((i + 1) / n, 1), (i / n, 1)], mat)
        if caps:
            top = [(cx + r1 * math.cos(2 * math.pi * i / n), cy + r1 * math.sin(2 * math.pi * i / n), z1) for i in range(n)]
            self.face(top, [(0.5 + 0.5 * math.cos(2 * math.pi * i / n), 0.5 + 0.5 * math.sin(2 * math.pi * i / n)) for i in range(n)], mat)

    def hcyl_x(self, x0, x1, cy, cz, r, mat, n=10):
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p = lambda a, x: (x, cy + r * math.cos(a), cz + r * math.sin(a))
            self.face([p(a0, x0), p(a0, x1), p(a1, x1), p(a1, x0)], [(0, 0), (1, 0), (1, 1), (0, 1)], mat)

    def build(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for m in MAT_LIST:
            me.materials.append(m)
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for poly, uvs, mi in zip(me.polygons, self.uv, self.mi):
            poly.material_index = mi
            for li, uv in zip(poly.loop_indices, uvs):
                uvl.data[li].uv = uv
        me.validate(); me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


mb = MB()
# ---------------------------------------------------------------- dimensions
LX, LY = 24.0, 6.5           # half extents of footprint (48 x 13 m)
PL = 0.6                      # plinth height
FH = 3.6                      # floor to floor
ROOF = PL + 3 * FH            # 11.4
PAR = ROOF + 1.0
BAY = 4.0
NB = 12
ENT = (5, 6)                  # entrance bays (x -4..4)
STAIR = 11                    # staircase bay (x 20..24)

# plinth (stone) + main wall shell
mb.box(-LX - 0.3, -LY - 0.3, 0, LX + 0.3, LY + 0.3, PL, "stone", 2.0, faces="xXyYZ")
mb.box(-LX, -LY, PL, LX, LY, ROOF, "plaster", 4.0, faces="xXyY")
mb.box(-LX, -LY, ROOF, LX, LY, ROOF + 0.02, "roof", 6.0, faces="Z")
# parapet (4 walls, 0.2 thick) with coping band
for (x0, y0, x1, y1) in [(-LX, -LY, LX, -LY + 0.2), (-LX, LY - 0.2, LX, LY), (-LX, -LY, -LX + 0.2, LY), (LX - 0.2, -LY, LX, LY)]:
    mb.box(x0, y0, ROOF, x1, y1, PAR, "plaster", 4.0)
for (x0, y0, x1, y1) in [(-LX - 0.08, -LY - 0.08, LX + 0.08, -LY + 0.25), (-LX - 0.08, LY - 0.25, LX + 0.08, LY + 0.08),
                         (-LX - 0.08, -LY - 0.08, -LX + 0.25, LY + 0.08), (LX - 0.25, -LY - 0.08, LX + 0.08, LY + 0.08)]:
    mb.box(x0, y0, PAR, x1, y1, PAR + 0.12, "band", 4.0, faces="xXyYZ")

# slab bands (floor lines) all round
for k in range(1, 4):
    z = PL + k * FH
    mb.box(-LX - 0.12, -LY - 0.12, z - 0.35, LX + 0.12, LY + 0.12, z, "band", 4.0, faces="xXyYz")

# pilasters (terracotta) on front & back every 4 m
for i in range(NB + 1):
    x = -LX + i * BAY
    for side in (-1, 1):
        y0 = LY if side > 0 else -LY - 0.28
        y1 = LY + 0.28 if side > 0 else -LY
        mb.box(x - 0.3, y0, PL, x + 0.3, y1, PAR + 0.1, "clad", 1.2, faces="xXyYZ")
# end-wall corner cladding
for xs in (-1, 1):
    x0 = LX if xs > 0 else -LX - 0.28
    for y in (-LY + 2.0, LY - 2.0):
        mb.box(x0, y - 0.3, PL, x0 + 0.28, y + 0.3, PAR + 0.1, "clad", 1.2, faces="xXyYZ")


def window(x0, x1, z0, z1, side, cell):
    """window quad on facade side (+1 front, -1 back) with chajja above and sill below."""
    cu, cv = (cell % 2) * 0.5, (cell // 2) * 0.5
    uv = [(cu, cv), (cu + 0.5, cv), (cu + 0.5, cv + 0.5), (cu, cv + 0.5)]
    if side > 0:
        y = LY + 0.02
        mb.quad((x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1), "win", uv)
        mb.box(x0 - 0.15, LY, z1 + 0.05, x1 + 0.15, LY + 0.6, z1 + 0.15, "chajja", 2.0)
        mb.box(x0 - 0.05, LY, z0 - 0.08, x1 + 0.05, LY + 0.12, z0, "band", 2.0)
    else:
        y = -LY - 0.02
        mb.quad((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), "win", uv)
        mb.box(x0 - 0.15, -LY - 0.6, z1 + 0.05, x1 + 0.15, -LY, z1 + 0.15, "chajja", 2.0)
        mb.box(x0 - 0.05, -LY - 0.12, z0 - 0.08, x1 + 0.05, -LY, z0, "band", 2.0)


def wallfan(xc, zc, side, s=0.55):
    y = (LY + 0.03) if side > 0 else (-LY - 0.03)
    h = s / 2
    if side > 0:
        mb.quad((xc + h, y, zc - h), (xc - h, y, zc - h), (xc - h, y, zc + h), (xc + h, y, zc + h), "fan")
    else:
        mb.quad((xc - h, y, zc - h), (xc + h, y, zc - h), (xc + h, y, zc + h), (xc - h, y, zc + h), "fan")


# windows
for fl in range(3):
    zf = PL + fl * FH
    for i in range(NB):
        xb = -LX + i * BAY
        for side in (1, -1):
            if side > 0 and i in ENT and fl == 0:
                continue
            if i == STAIR:
                if side > 0:
                    # staircase jali strip
                    y = LY + 0.02
                    mb.quad((xb + 3.2, y, zf + 0.6), (xb + 0.8, y, zf + 0.6), (xb + 0.8, y, zf + 3.0), (xb + 3.2, y, zf + 3.0), "jali",
                            ((0, 0), (2.4, 0), (2.4, 2.4), (0, 2.4)))
                    continue
            window(xb + 0.65, xb + 3.35, zf + 0.9, zf + 2.4, side, random.randrange(4))
            # wall exhaust fans above lab windows
            if (i + fl) % 2 == 0 and i not in ENT:
                wallfan(xb + 2.0, zf + 2.95, side)

# end walls: small windows + fans
for xs in (-1, 1):
    x = xs * (LX + 0.02)
    for fl in range(3):
        zf = PL + fl * FH
        for yc in (-3.2, 3.2):
            uv = [(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5)]
            if xs > 0:
                mb.quad((x, yc - 0.7, zf + 1.0), (x, yc + 0.7, zf + 1.0), (x, yc + 0.7, zf + 2.3), (x, yc - 0.7, zf + 2.3), "win", uv)
            else:
                mb.quad((x, yc + 0.7, zf + 1.0), (x, yc - 0.7, zf + 1.0), (x, yc - 0.7, zf + 2.3), (x, yc + 0.7, zf + 2.3), "win", uv)
            mb.box(min(x, x + xs * 0.5), yc - 0.85, zf + 2.35, max(x, x + xs * 0.5), yc + 0.85, zf + 2.45, "chajja", 2.0)

# ---------------------------------------------------------------- entrance porch (front, +Y)
ex0, ex1 = -4.0, 4.0
# recessed glass doors on GF
y = LY + 0.03
mb.quad((1.6, y, PL), (-1.6, y, PL), (-1.6, y, PL + 2.6), (1.6, y, PL + 2.6), "door")
for xo in (-3.4, 2.0):
    mb.quad((xo + 1.4, y, PL + 0.9), (xo, y, PL + 0.9), (xo, y, PL + 2.4), (xo + 1.4, y, PL + 2.4), "win", ((0.5, 0.5), (0.75, 0.5), (0.75, 1.0), (0.5, 1.0)))
# porch floor & steps (plinth 0.6 -> 3 steps of 0.15 + porch)
PD = 2.6  # porch depth beyond wall
mb.box(-3.2, LY, 0, 3.2, LY + PD - 0.9, PL, "stone", 2.0, faces="xXYZ")
for s in range(3):
    mb.box(-2.4, LY + PD - 0.9 + s * 0.3, 0, 2.4, LY + PD - 0.6 + s * 0.3, PL - (s + 1) * 0.15, "stone", 2.0, faces="xXYZ")
# ramp on the east side of the porch
mb.face([(3.2, LY, PL), (3.2, LY + 1.7, PL), (8.0, LY + 1.7, 0.0), (8.0, LY, 0.0)], [(0, 0), (1, 0), (1, 3), (0, 3)], "stone")
mb.face([(3.2, LY + 1.7, 0), (8.0, LY + 1.7, 0), (3.2, LY + 1.7, PL)], [(0, 0), (1, 0), (0, 1)], "stone")
for xr in (3.25, ):
    pass
# ramp handrail
for xr in (3.4, 5.0, 6.6, 7.9):
    zb = PL * (8.0 - xr) / 4.8
    mb.box(xr - 0.03, LY + 1.62, zb, xr + 0.03, LY + 1.68, zb + 0.9, "rail")
mb.face([(3.2, LY + 1.62, PL + 0.9), (8.0, LY + 1.62, 0.9), (8.0, LY + 1.68, 0.95), (3.2, LY + 1.68, PL + 0.95)], [(0, 0), (1, 0), (1, 1), (0, 1)], "rail")
# canopy slab on two round columns
CZ = PL + 3.0
mb.box(-3.6, LY, CZ, 3.6, LY + PD, CZ + 0.25, "band", 2.0)
mb.box(-3.65, LY + PD - 0.05, CZ + 0.25, 3.65, LY + PD + 0.05, CZ + 0.55, "clad", 1.2)  # fascia upstand
for xc in (-3.0, 3.0):
    mb.cyl(xc, LY + PD - 0.35, PL - 0.45 if False else 0.0, CZ, 0.18, "band", 12, caps=False)
# signboard above canopy (navy board) — letters added as text meshes below
SB_Z0, SB_Z1 = CZ + 0.75, CZ + 2.15
mb.box(-5.2, LY + 0.28, SB_Z0, 5.2, LY + 0.40, SB_Z1, "sign", 2.0)
mb.box(-5.3, LY + 0.26, SB_Z0 - 0.08, 5.3, LY + 0.42, SB_Z0, "gold", 2.0)
mb.box(-5.3, LY + 0.26, SB_Z1, 5.3, LY + 0.42, SB_Z1 + 0.08, "gold", 2.0)
# small name plaque on the canopy fascia
mb.box(-2.6, LY + PD + 0.05, CZ + 0.28, 2.6, LY + PD + 0.08, CZ + 0.52, "sign", 2.0)

# ---------------------------------------------------------------- back facade: fume hood exhaust ducts + AC units
DUCT_X = [-18.0, -10.0, -2.0, 6.0, 14.0]
for k, xd in enumerate(DUCT_X):
    yd = -LY - 0.45
    zs = PL + 2.6 + (k % 2) * FH  # starts from a lab window level
    mb.box(xd - 0.25, -LY - 0.02, zs - 0.25, xd + 0.25, -LY - 0.35, zs + 0.25, "pvc")  # wall penetration box
    mb.cyl(xd, yd, zs - 0.2, PAR + 2.6, 0.17, "pvc", 10, caps=False)
    for zc in np.arange(zs + 1.0, PAR, 1.6):  # clamps
        mb.box(xd - 0.22, -LY - 0.65, zc, xd + 0.22, -LY, zc + 0.08, "rail")
    # cowl / rain cap
    mb.cyl(xd, yd, PAR + 2.6, PAR + 2.85, 0.20, "galv", 10, caps=False)
    mb.cyl(xd, yd, PAR + 2.95, PAR + 3.25, 0.42, "galv", 10, caps=True, r1=0.04)
    # stay wire / bracket to parapet
    mb.box(xd - 0.04, -LY - 0.45, PAR + 1.2, xd + 0.04, -LY + 0.1, PAR + 1.28, "rail")

# split-AC outdoor units on brackets (back + a few front)
def acunit(xc, zc, side):
    y0 = -LY - 0.45 if side < 0 else LY
    y1 = -LY if side < 0 else LY + 0.45
    mb.box(xc - 0.42, y0, zc, xc + 0.42, y1, zc + 0.6, "acunit", 1.0)
    yf = y0 - 0.005 if side < 0 else y1 + 0.005
    if side < 0:
        mb.quad((xc - 0.32, yf, zc + 0.06), (xc + 0.12, yf, zc + 0.06), (xc + 0.12, yf, zc + 0.52), (xc - 0.32, yf, zc + 0.52), "fan")
    else:
        mb.quad((xc + 0.32, yf, zc + 0.06), (xc - 0.12, yf, zc + 0.06), (xc - 0.12, yf, zc + 0.52), (xc + 0.32, yf, zc + 0.52), "fan")
    mb.box(xc - 0.4, y0, zc - 0.06, xc + 0.4, y1, zc - 0.02, "rail")

for i in range(NB):
    for fl in range(3):
        if (i * 3 + fl) % 4 == 1:
            acunit(-LX + i * BAY + 2.0, PL + fl * FH + 0.2, -1)
for (i, fl) in [(2, 1), (8, 2), (9, 0), (3, 2)]:
    acunit(-LX + i * BAY + 2.0, PL + fl * FH + 0.2, 1)

# rain-water down pipes (back)
for xp in (-23.4, -6.0, 10.0, 23.4):
    mb.cyl(xp, -LY - 0.12, 0.2, PAR, 0.06, "dark", 6, caps=False)

# ---------------------------------------------------------------- roof: stair mumty, tanks, exhaust fans, AC condensers
MX0, MX1, MY0, MY1 = 18.0, 23.8, -6.3, 1.0
MZ = ROOF + 2.9
mb.box(MX0, MY0, ROOF, MX1, MY1, MZ, "plaster", 4.0, faces="xXyYZ")
mb.box(MX0 - 0.3, MY0 - 0.3, MZ, MX1 + 0.1, MY1 + 0.3, MZ + 0.15, "band", 4.0)
mb.quad((MX0 - 0.02, MY1 - 1.6, ROOF + 0.05), (MX0 - 0.02, MY1 - 0.4, ROOF + 0.05), (MX0 - 0.02, MY1 - 0.4, ROOF + 2.2), (MX0 - 0.02, MY1 - 1.6, ROOF + 2.2), "rail")  # steel door
# black PE water tanks on the mumty (Sintex-style) + one on stand
for (tx, ty) in [(19.6, -3.8), (22.2, -3.8), (20.9, -1.2)]:
    mb.cyl(tx, ty, MZ + 0.15, MZ + 1.45, 0.62, "tank", 14, caps=False)
    mb.cyl(tx, ty, MZ + 1.45, MZ + 1.62, 0.62, "tank", 14, caps=True, r1=0.25)
    mb.cyl(tx, ty, MZ + 1.62, MZ + 1.7, 0.25, "tank", 8, caps=True)
mb.box(MX0 - 0.2, MY0 + 0.2, MZ - 0.3, MX0, MY0 + 0.6, MZ + 0.15, "dark")
# vertical ladder to mumty top
for zz in np.arange(ROOF + 0.3, MZ + 0.1, 0.3):
    mb.box(MX0 - 0.25, MY1 - 2.6, zz, MX0 - 0.2, MY1 - 2.0, zz + 0.04, "rail")
for yy in (MY1 - 2.6, MY1 - 2.04):
    mb.box(MX0 - 0.25, yy, ROOF, MX0 - 0.2, yy + 0.04, MZ + 0.8, "rail")

# mushroom roof exhaust fans with curbs
for (fx, fy) in [(-19.0, 1.5), (-11.0, -1.5), (-3.0, 1.5), (5.0, -1.5), (12.0, 1.5)]:
    mb.box(fx - 0.6, fy - 0.6, ROOF, fx + 0.6, fy + 0.6, ROOF + 0.45, "plaster", 2.0, faces="xXyYZ")
    mb.cyl(fx, fy, ROOF + 0.45, ROOF + 0.95, 0.38, "galv", 12, caps=False)
    mb.cyl(fx, fy, ROOF + 0.95, ROOF + 1.25, 0.62, "galv", 12, caps=True, r1=0.1)
# roof duct run (rectangular GI duct) to a central scrubber/exhaust stack
mb.box(-16.0, 3.6, ROOF + 0.3, 8.0, 4.3, ROOF + 0.9, "galv", 2.0)
for xs_ in np.arange(-15.0, 8.0, 3.0):
    mb.box(xs_ - 0.05, 3.55, ROOF, xs_ + 0.05, 4.35, ROOF + 0.3, "rail")
mb.box(8.0, 3.2, ROOF, 10.0, 4.8, ROOF + 1.4, "galv", 2.0)        # blower housing
mb.box(10.0, 3.6, ROOF + 0.8, 10.6, 4.4, ROOF + 1.2, "dark")       # motor
mb.cyl(9.0, 4.0, ROOF + 1.4, ROOF + 5.2, 0.35, "galv", 12, caps=False)  # tall exhaust stack
mb.cyl(9.0, 4.0, ROOF + 5.2, ROOF + 5.4, 0.42, "galv", 12, caps=False)
# AC condenser units on the roof (row)
for xa in (-8.0, -6.6, -5.2, 14.0, 15.4):
    mb.box(xa - 0.5, -4.6, ROOF, xa + 0.5, -3.9, ROOF + 0.8, "acunit", 1.0)
    mb.quad((xa + 0.35, -3.89, ROOF + 0.1), (xa - 0.35, -3.89, ROOF + 0.1), (xa - 0.35, -3.89, ROOF + 0.7), (xa + 0.35, -3.89, ROOF + 0.7), "fan")
# solar water / roof light tank pipe bundle along parapet
mb.hcyl_x(-22.5, 16.0, -5.6, ROOF + 0.25, 0.08, "pvc", 6)
mb.hcyl_x(-22.5, 16.0, -5.3, ROOF + 0.25, 0.05, "dark", 6)

# ---------------------------------------------------------------- gas cylinder cage (west end, front corner)
GX0, GX1, GY0, GY1 = -LX - 3.0, -LX - 0.3, 1.0, 5.5
mb.box(GX0, GY0, 0, GX1, GY1, 0.15, "stone", 2.0)
mb.box(GX0 - 0.1, GY0 - 0.1, 2.3, GX1 + 0.1, GY1 + 0.1, 2.4, "galv", 2.0)  # sheet roof
for (x, yv) in [(GX0, GY0), (GX0, GY1), (GX1, GY0), (GX1, GY1), (GX0, (GY0 + GY1) / 2)]:
    mb.box(x - 0.04, yv - 0.04, 0, x + 0.04, yv + 0.04, 2.3, "rail")
# mesh panels (semi-open look: thin wire-coloured panels, low height)
mb.box(GX0 - 0.02, GY0, 0.15, GX0 + 0.02, GY1, 1.9, "jali", 1.5, faces="xX")
mb.box(GX0, GY1 - 0.02, 0.15, GX1, GY1 + 0.02, 1.9, "jali", 1.5, faces="yY")
mb.box(GX0, GY0 - 0.02, 0.15, GX1, GY0 + 0.02, 1.9, "jali", 1.5, faces="yY")
k = 0
for yc in np.arange(GY0 + 0.4, GY1 - 0.2, 0.45):
    for xc in (GX0 + 0.45, GX0 + 1.0):
        mat = "cyl_blk" if k % 3 == 0 else "cyl_red"
        mb.cyl(xc, yc, 0.15, 1.45, 0.17, mat, 8, caps=False)
        mb.cyl(xc, yc, 1.45, 1.6, 0.17, mat, 8, caps=True, r1=0.06)
        k += 1
# gas line from cage into the building
mb.box(GX1, 3.0, 2.0, -LX, 3.06, 2.06, "gold")

objs = [mb.build("chemistry_lab_body")]

# ---------------------------------------------------------------- signage text (mesh)
def text_mesh(body, size, x, y, z, mat, extrude=0.02, width=None):
    cu = bpy.data.curves.new("txt_" + body[:8], "FONT")
    cu.body = body; cu.size = size; cu.extrude = extrude; cu.align_x = "CENTER"; cu.align_y = "BOTTOM"
    cu.resolution_u = 2
    ob = bpy.data.objects.new("txt_" + body[:8], cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = (x, y, z); ob.rotation_euler = (math.pi / 2, 0, math.pi)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True)
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.active_object
    if width:
        dims = ob.dimensions.x
        if dims > width:
            ob.scale.x = width / dims
    ob.data.materials.clear(); ob.data.materials.append(M[mat])
    return ob

objs.append(text_mesh("DEPARTMENT OF CHEMISTRY", 0.62, 0, LY + 0.42, SB_Z0 + 0.62, "letters", width=9.6))
objs.append(text_mesh("SRM INSTITUTE OF SCIENCE AND TECHNOLOGY", 0.3, 0, LY + 0.42, SB_Z0 + 0.18, "gold", width=9.4))
objs.append(text_mesh("CHEMISTRY LABORATORIES", 0.17, 0, LY + PD + 0.09, CZ + 0.32, "letters", width=4.9))
# roof-top letters on mumty face (front)
objs.append(text_mesh("CHEMISTRY", 0.5, (MX0 + MX1) / 2, MY1 + 0.02, ROOF + 1.6, "sign", width=5.0))

for o in objs:
    o.data.update()

# ---------------------------------------------------------------- export / previews
ANCHOR = (-692.2, -300.6, -0.33746)
COLL = [[0, 0, 0, LX + 0.3, LY + 0.3, PAR],
        [0, LY + PD / 2, 0, 3.7, PD / 2, CZ + 0.5],
        [(GX0 + GX1) / 2, (GY0 + GY1) / 2, 0, (GX1 - GX0) / 2 + 0.1, (GY1 - GY0) / 2 + 0.1, 2.4]]
NOTES = ("Real name uncertain: SRM KTR's Department of Chemistry labs. SRM's building register lists "
         "'Canteen Extension (Chemistry Lab), G+2, 1770 sq.m' (~590 m2/floor); a 2012 lab list puts Chemistry Labs I-IV "
         "in the old-campus Main Block, and the 2018 research-facility list puts chemistry instrument/research rooms in the 'MCA Block'. "
         "No geotagged photo or campus map naming the building was found, so the footprint is OSM way 1429494686 "
         "(unnamed building=college, 631 m2, 48x13 m, ~130 m west of the OSM 'Main Block'), chosen because it matches the "
         "G+2 chemistry-lab plinth and sits in the old engineering-campus core. Appearance is evidence-based guesswork "
         "(typical SRM old-campus lab block: cream plaster, terracotta pilasters, chajjas, wall exhaust fans, fume-hood ducts, "
         "roof tanks). Main facade (entrance, signage) faces the residential road to the north (local +Y).")
REFS = ["https://www.srmist.edu.in/life-at-srm/facilities-and-operations/building-details/",
        "http://srm-university.blogspot.com/2012/05/srm-university-kattankulathur-campus.html",
        "http://srm-university.blogspot.com/2012/05/normal-0-false-false-false-en-us-x-none.html",
        "https://webstor.srmist.edu.in/web_assets/srm_mainsite/files/2018/research-facility-srmist.pdf",
        "https://www.srmist.edu.in/department/department-of-chemistry/",
        "https://www.openstreetmap.org/way/1429494686"]

if os.environ.get("NO_PREVIEW") != "1":
    pass
export(objs, LID, "Department of Chemistry Lab Block (Chemistry Lab), SRM KTR", ANCHOR, COLL,
       replaces_osm_ids=[1429494686], notes=NOTES, references=REFS)
if os.environ.get("PREVIEW", "1") == "1":
    bpy.context.scene.view_settings.exposure = -1.3
    render_previews(LID, os.path.join(GAME, "source_assets", "ref", LID, "previews"), dist=55.0, target_z=6.0)
