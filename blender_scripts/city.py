"""
Procedural 5 km x 5 km city generator for Blender.

Usage: Blender --background --python city.py -- <game_dir>
Outputs:
  <game_dir>/blender/city.blend          editable Blender scene
  <game_dir>/web/assets/city.glb         geometry for the game (materials by name, textures loaded by the game)
  <game_dir>/web/assets/city_data.json   collision boxes, prop placements, road network, spawn
Coordinates: Blender metres, Z up, city spans [-2500, 2500] on X and Y.
"""
import bpy, bmesh, sys, os, json, math, random
import numpy as np

GAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Documents/Game")
TEX = os.path.join(GAME, "web", "assets", "tex")
MANIFEST = json.load(open(os.path.join(TEX, "manifest.json")))

HALF = 2500.0
PITCH = 125.0
NL = 40                        # road lines 0..40 on each axis
CURB = 0.15
CHUNK = 625.0
R = random.Random(20261203)

LINES = [-HALF + i * PITCH for i in range(NL + 1)]
WID = [30.0 if i % 5 == 0 else 15.0 for i in range(NL + 1)]
SIDEWALK = [5.0 if i % 5 == 0 else 4.0 for i in range(NL + 1)]

DATA = dict(half=HALF, lines=LINES, widths=WID, buildings=[], trees=[], lamps=[], tlights=[], cars=[],
            benches=[], water=[], parks=[], spawn=None, districts=[])


# --------------------------------------------------------------------------- mesh builders
class MB:
    __slots__ = ("v", "f", "uv")

    def __init__(self):
        self.v, self.f, self.uv = [], [], []

    def poly(self, pts, uvs):
        n = len(self.v)
        self.v.extend(pts)
        self.f.append(tuple(range(n, n + len(pts))))
        self.uv.extend(uvs)


BUILDERS = {}


def mb(x, y, mat):
    cx = min(7, max(0, int((x + HALF) // CHUNK)))
    cy = min(7, max(0, int((y + HALF) // CHUNK)))
    key = (cx, cy, mat)
    b = BUILDERS.get(key)
    if b is None:
        b = BUILDERS[key] = MB()
    return b


def tile_of(mat):
    m = MANIFEST.get(mat, {})
    return m.get("tile", 6.0)


def hquad(x0, y0, x1, y1, z, mat, uvf=None, ref=None):
    """Horizontal quad facing up."""
    if x1 - x0 < 1e-3 or y1 - y0 < 1e-3:
        return
    t = tile_of(mat)
    if uvf is None:
        uvf = lambda x, y: (x / t, y / t)
    cx, cy = ref if ref else ((x0 + x1) / 2, (y0 + y1) / 2)
    pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    mb(cx, cy, mat).poly(pts, [uvf(p[0], p[1]) for p in pts])


def wall(p0, p1, z0, z1, mat, u0, u1, v0, v1, ref):
    pts = [(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)]
    mb(ref[0], ref[1], mat).poly(pts, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def world_wall(p0, p1, z0, z1, mat, ref):
    t = tile_of(mat)
    L = math.dist(p0, p1)
    off = (p0[0] + p0[1]) / t
    wall(p0, p1, z0, z1, mat, off, off + L / t, z0 / t, z1 / t, ref)


def corners(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # CCW from above -> outward walls


def plain_box(x0, y0, x1, y1, z0, z1, side_mat, top_mat):
    ref = ((x0 + x1) / 2, (y0 + y1) / 2)
    c = corners(x0, y0, x1, y1)
    for k in range(4):
        world_wall(c[k], c[(k + 1) % 4], z0, z1, side_mat, ref)
    hquad(x0, y0, x1, y1, z1, top_mat, ref=ref)


def building_box(x0, y0, x1, y1, z0, nfloors, mat, shop=False, parapet=True, roof="roof_flat"):
    """Facade box whose window grid aligns exactly with the wall length & floor count."""
    meta = MANIFEST[mat]
    bay, floor = meta["bay"], meta["floor"]
    ref = ((x0 + x1) / 2, (y0 + y1) / 2)
    c = corners(x0, y0, x1, y1)
    zs = z0
    if shop:
        zs = z0 + 5.0
        for k in range(4):
            p0, p1 = c[k], c[(k + 1) % 4]
            units = max(1, round(math.dist(p0, p1) / 6.0))
            wall(p0, p1, z0, zs, "storefront", 0, units / 4, 0, 1, ref)
    ztop = zs + nfloors * floor
    for k in range(4):
        p0, p1 = c[k], c[(k + 1) % 4]
        bays = max(1, round(math.dist(p0, p1) / bay))
        wall(p0, p1, zs, ztop, mat, 0, bays / 4, 0, nfloors / 4, ref)
    top = ztop
    if parapet:
        for k in range(4):
            world_wall(c[k], c[(k + 1) % 4], ztop, ztop + 1.0, "concrete", ref)
        top = ztop + 1.0
        # inner parapet faces + cap so the roof edge reads as a real wall
        i = 0.3
        ci = corners(x0 + i, y0 + i, x1 - i, y1 - i)
        for k in range(4):
            world_wall(ci[(k + 1) % 4], ci[k], ztop + 0.05, top, "concrete", ref)
        for (a0, b0, a1, b1) in ((x0, y0, x1, y0 + i), (x0, y1 - i, x1, y1), (x0, y0 + i, x0 + i, y1 - i),
                                 (x1 - i, y0 + i, x1, y1 - i)):
            hquad(a0, b0, a1, b1, top, "concrete", ref=ref)
        hquad(x0 + i, y0 + i, x1 - i, y1 - i, ztop + 0.05, roof, ref=ref)
    else:
        hquad(x0, y0, x1, y1, ztop, roof, ref=ref)
    return ztop, top


def rooftop_clutter(x0, y0, x1, y1, z, count):
    for _ in range(count):
        w = R.uniform(2, 6)
        d = R.uniform(2, 5)
        if x1 - x0 < w + 4 or y1 - y0 < d + 4:
            return
        ax = R.uniform(x0 + 2, x1 - 2 - w)
        ay = R.uniform(y0 + 2, y1 - 2 - d)
        plain_box(ax, ay, ax + w, ay + d, z, z + R.uniform(1.2, 3.5), "fac_metal_grey", "concrete")


def gable_house(x0, y0, x1, y1, z0, floors, wall_mat, roof_mat, ridge_along_x=True):
    meta = MANIFEST[wall_mat]
    floor = meta["floor"]
    ref = ((x0 + x1) / 2, (y0 + y1) / 2)
    ztop, _ = building_box(x0, y0, x1, y1, z0, floors, wall_mat, parapet=False, roof="roof_flat")
    rh = R.uniform(2.2, 3.4)
    ov = 0.45
    t = tile_of(roof_mat)
    if ridge_along_x:
        ym = (y0 + y1) / 2
        # slopes
        pts = [(x0 - ov, y0 - ov, ztop - 0.25), (x1 + ov, y0 - ov, ztop - 0.25), (x1 + ov, ym, ztop + rh), (x0 - ov, ym, ztop + rh)]
        sl = math.hypot(ym - y0 + ov, rh + 0.25)
        mb(*ref, roof_mat).poly(pts, [(pts[0][0] / t, 0), (pts[1][0] / t, 0), (pts[1][0] / t, sl / t), (pts[0][0] / t, sl / t)])
        pts = [(x1 + ov, y1 + ov, ztop - 0.25), (x0 - ov, y1 + ov, ztop - 0.25), (x0 - ov, ym, ztop + rh), (x1 + ov, ym, ztop + rh)]
        mb(*ref, roof_mat).poly(pts, [(-pts[0][0] / t, 0), (-pts[1][0] / t, 0), (-pts[1][0] / t, sl / t), (-pts[0][0] / t, sl / t)])
        # gables (window-free band of the siding texture)
        for (xa, ya, yb) in ((x0, y1, y0), (x1, y0, y1)):
            pts = [(xa, ya, ztop), (xa, yb, ztop), (xa, ym, ztop + rh)]
            L = abs(yb - ya)
            mb(*ref, wall_mat).poly(pts, [(0, 0), (L / 12, 0), (L / 24, 0.06)])
        # roof undersides so overhangs are not see-through
        hquad(x0 - ov, y0 - ov, x1 + ov, y0, ztop - 0.26, "concrete", ref=ref)
    else:
        xm = (x0 + x1) / 2
        sl = math.hypot(xm - x0 + ov, rh + 0.25)
        pts = [(x1 + ov, y0 - ov, ztop - 0.25), (x1 + ov, y1 + ov, ztop - 0.25), (xm, y1 + ov, ztop + rh), (xm, y0 - ov, ztop + rh)]
        mb(*ref, roof_mat).poly(pts, [(pts[0][1] / t, 0), (pts[1][1] / t, 0), (pts[1][1] / t, sl / t), (pts[0][1] / t, sl / t)])
        pts = [(x0 - ov, y1 + ov, ztop - 0.25), (x0 - ov, y0 - ov, ztop - 0.25), (xm, y0 - ov, ztop + rh), (xm, y1 + ov, ztop + rh)]
        mb(*ref, roof_mat).poly(pts, [(-pts[0][1] / t, 0), (-pts[1][1] / t, 0), (-pts[1][1] / t, sl / t), (-pts[0][1] / t, sl / t)])
        for (ya, xa, xb) in ((y0, x0, x1), (y1, x1, x0)):
            pts = [(xa, ya, ztop), (xb, ya, ztop), (xm, ya, ztop + rh)]
            L = abs(xb - xa)
            mb(*ref, wall_mat).poly(pts, [(0, 0), (L / 12, 0), (L / 24, 0.06)])
    # chimney
    if R.random() < 0.5:
        cx = R.uniform(x0 + 1, x1 - 2)
        cy = R.uniform(y0 + 1, y1 - 2)
        plain_box(cx, cy, cx + 0.8, cy + 0.8, ztop, ztop + rh + 0.9, "fac_brick_red", "concrete")
    return ztop + rh


def add_collider(x0, y0, x1, y1, top):
    DATA["buildings"].append([round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2), round(top, 1)])


# --------------------------------------------------------------------------- roads
def build_roads():
    # roads running along Y (vertical lines x = LINES[i])
    for i in range(NL + 1):
        cx, w = LINES[i], WID[i]
        mat = "road_arterial" if w > 20 else "road_local"
        for j in range(NL):
            ya = LINES[j] + WID[j] / 2
            yb = LINES[j + 1] - WID[j + 1] / 2
            xa, xb = cx - w / 2, cx + w / 2
            road_segment_y(xa, xb, ya, yb, mat, w)
    for j in range(NL + 1):
        cy, w = LINES[j], WID[j]
        mat = "road_arterial" if w > 20 else "road_local"
        for i in range(NL):
            xa = LINES[i] + WID[i] / 2
            xb = LINES[i + 1] - WID[i + 1] / 2
            ya, yb = cy - w / 2, cy + w / 2
            road_segment_x(xa, xb, ya, yb, mat, w)
    # intersections
    for i in range(NL + 1):
        for j in range(NL + 1):
            x, y = LINES[i], LINES[j]
            hquad(x - WID[i] / 2, y - WID[j] / 2, x + WID[i] / 2, y + WID[j] / 2, 0.0, "asphalt")


def road_segment_y(xa, xb, ya, yb, mat, w):
    cw = 4.0
    ref = ((xa + xb) / 2, (ya + yb) / 2)
    # crosswalk ends (u along road, v across width / 15m)
    for (s0, s1) in ((ya, ya + cw), (yb - cw, yb)):
        pts = [(xa, s0, 0.0), (xb, s0, 0.0), (xb, s1, 0.0), (xa, s1, 0.0)]
        mb(*ref, "crosswalk").poly(pts, [(0, 0), (0, w / 15), (1, w / 15), (1, 0)])
    pts = [(xa, ya + cw, 0.0), (xb, ya + cw, 0.0), (xb, yb - cw, 0.0), (xa, yb - cw, 0.0)]
    u0, u1 = (ya + cw) / 12, (yb - cw) / 12
    # split long segment into a few pieces so chunks stay local
    mb(*ref, mat).poly(pts, [(u0, 0), (u0, 1), (u1, 1), (u1, 0)])


def road_segment_x(xa, xb, ya, yb, mat, w):
    cw = 4.0
    ref = ((xa + xb) / 2, (ya + yb) / 2)
    for (s0, s1) in ((xa, xa + cw), (xb - cw, xb)):
        pts = [(s0, ya, 0.0), (s1, ya, 0.0), (s1, yb, 0.0), (s0, yb, 0.0)]
        mb(*ref, "crosswalk").poly(pts, [(0, 0), (1, 0), (1, w / 15), (0, w / 15)])
    pts = [(xa + cw, ya, 0.0), (xb - cw, ya, 0.0), (xb - cw, yb, 0.0), (xa + cw, yb, 0.0)]
    u0, u1 = (xa + cw) / 12, (xb - cw) / 12
    mb(*ref, mat).poly(pts, [(u0, 0), (u1, 0), (u1, 1), (u0, 1)])


# --------------------------------------------------------------------------- blocks
def block_base(x0, y0, x1, y1, sw, inner_mat):
    ref = ((x0 + x1) / 2, (y0 + y1) / 2)
    c = corners(x0, y0, x1, y1)
    for k in range(4):
        world_wall(c[k], c[(k + 1) % 4], 0.0, CURB, "concrete", ref)
    z = CURB
    hquad(x0, y0, x1, y0 + sw, z, "sidewalk", ref=ref)
    hquad(x0, y1 - sw, x1, y1, z, "sidewalk", ref=ref)
    hquad(x0, y0 + sw, x0 + sw, y1 - sw, z, "sidewalk", ref=ref)
    hquad(x1 - sw, y0 + sw, x1, y1 - sw, z, "sidewalk", ref=ref)
    hquad(x0 + sw, y0 + sw, x1 - sw, y1 - sw, z, inner_mat, ref=ref)


def street_furniture(x0, y0, x1, y1, tree_spacing, tree_kind):
    """Lamps + street trees along the block's curb."""
    edges = [((x0, y0), (x1, y0), (0, -1)), ((x1, y0), (x1, y1), (1, 0)),
             ((x1, y1), (x0, y1), (0, 1)), ((x0, y1), (x0, y0), (-1, 0))]
    for (a, b, n) in edges:
        L = math.dist(a, b)
        d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        # lamps every ~30 m, 0.6 m in from the curb, arm towards the road
        k = 12.0
        while k < L - 10:
            px = a[0] + d[0] * k - n[0] * 0.6
            py = a[1] + d[1] * k - n[1] * 0.6
            DATA["lamps"].append([round(px, 2), round(py, 2), round(math.atan2(n[1], n[0]), 3)])
            k += 30.0
        if tree_spacing:
            k = 18.0
            while k < L - 12:
                if abs((k - 12.0) % 30.0) > 3:
                    px = a[0] + d[0] * k - n[0] * 1.6
                    py = a[1] + d[1] * k - n[1] * 1.6
                    add_tree(px, py, tree_kind, R.uniform(0.75, 1.0))
                k += tree_spacing


def add_tree(x, y, kind=None, scale=None):
    if kind is None:
        kind = R.choice((0, 0, 1, 1, 2))
    if scale is None:
        scale = R.uniform(0.8, 1.35)
    DATA["trees"].append([round(x, 2), round(y, 2), kind, round(scale, 2), round(R.uniform(0, 6.283), 2)])


def split_lots(x0, y0, x1, y1, maxs, mins, depth=0):
    w, h = x1 - x0, y1 - y0
    if (w <= maxs and h <= maxs) or depth > 8:
        return [(x0, y0, x1, y1)]
    if w >= h:
        t = R.uniform(0.35, 0.65)
        xs = x0 + w * t
        if xs - x0 < mins or x1 - xs < mins:
            return [(x0, y0, x1, y1)]
        return split_lots(x0, y0, xs, y1, maxs, mins, depth + 1) + split_lots(xs, y0, x1, y1, maxs, mins, depth + 1)
    t = R.uniform(0.35, 0.65)
    ys = y0 + h * t
    if ys - y0 < mins or y1 - ys < mins:
        return [(x0, y0, x1, y1)]
    return split_lots(x0, y0, x1, ys, maxs, mins, depth + 1) + split_lots(x0, ys, x1, y1, maxs, mins, depth + 1)


GLASS = ["fac_glass_blue", "fac_glass_green", "fac_glass_dark", "fac_office_light", "fac_office_dark"]
GLASS_W = [0.28, 0.2, 0.22, 0.15, 0.15]
MID = ["fac_brick_red", "fac_brick_tan", "fac_brick_brown", "fac_plaster_cream", "fac_plaster_white",
       "fac_plaster_terracotta", "fac_office_light", "fac_glass_blue"]
MID_W = [0.2, 0.16, 0.12, 0.14, 0.14, 0.1, 0.09, 0.05]
SIDING = ["fac_siding_white", "fac_siding_blue", "fac_siding_yellow", "fac_siding_grey", "fac_brick_brown"]
SIDING_W = [0.3, 0.2, 0.15, 0.25, 0.1]


def pick(items, weights):
    return R.choices(items, weights)[0]


def downtown_block(bx0, by0, bx1, by1, sw, d):
    block_base(bx0, by0, bx1, by1, sw, "plaza")
    street_furniture(bx0, by0, bx1, by1, 18.0, 1)
    ix0, iy0, ix1, iy1 = bx0 + sw, by0 + sw, bx1 - sw, by1 - sw
    lots = split_lots(ix0, iy0, ix1, iy1, 60, 30)
    hmax = 330 * max(0.0, 1 - d / 700) + 70
    for (x0, y0, x1, y1) in lots:
        if R.random() < 0.1:
            # small plaza with trees and benches
            for _ in range(R.randint(3, 7)):
                add_tree(R.uniform(x0 + 4, x1 - 4), R.uniform(y0 + 4, y1 - 4), 1)
            DATA["benches"].append([round((x0 + x1) / 2, 2), round((y0 + y1) / 2, 2), 0.0])
            continue
        inset = R.uniform(2.0, 5.0)
        x0, y0, x1, y1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
        if x1 - x0 < 14 or y1 - y0 < 14:
            continue
        mat = pick(GLASS, GLASS_W)
        h = R.uniform(0.3, 1.0) ** 1.3 * hmax
        floor = MANIFEST[mat]["floor"]
        total = max(6, int(h / floor))
        z = CURB
        top = z
        shop = R.random() < 0.75
        # podium
        pod = min(total, R.randint(3, 7))
        ztop, top = building_box(x0, y0, x1, y1, z, pod, mat if R.random() < 0.6 else pick(MID[:3], [1, 1, 1]),
                                 shop=shop, parapet=(total == pod))
        add_collider(x0, y0, x1, y1, top)
        remaining = total - pod
        z = ztop
        tier = 0
        while remaining > 0:
            tier += 1
            s = R.uniform(0.08, 0.18)
            dx, dy = (x1 - x0) * s, (y1 - y0) * s
            if x1 - x0 - 2 * dx < 12 or y1 - y0 - 2 * dy < 12:
                dx = dy = 0
            x0, y0, x1, y1 = x0 + dx, y0 + dy, x1 - dx, y1 - dy
            n = remaining if (tier >= 2 or remaining < 12 or R.random() < 0.4) else int(remaining * R.uniform(0.45, 0.75))
            last = n == remaining
            ztop, top = building_box(x0, y0, x1, y1, z, n, mat, parapet=last)
            z = ztop
            remaining -= n
        rooftop_clutter(x0, y0, x1, y1, ztop + 0.05, R.randint(1, 4))
        if R.random() < 0.25 and total > 40:
            # spire / antenna
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            plain_box(cx - 0.4, cy - 0.4, cx + 0.4, cy + 0.4, top, top + R.uniform(15, 45), "concrete", "concrete")


def midtown_block(bx0, by0, bx1, by1, sw, d):
    block_base(bx0, by0, bx1, by1, sw, "concrete")
    street_furniture(bx0, by0, bx1, by1, 14.0, R.choice((0, 1)))
    ix0, iy0, ix1, iy1 = bx0 + sw, by0 + sw, bx1 - sw, by1 - sw
    lots = split_lots(ix0, iy0, ix1, iy1, 38, 14)
    maxf = max(4, int(22 - (d - 650) / 850 * 14))
    for (x0, y0, x1, y1) in lots:
        edge = min(x0 - ix0, ix1 - x1, y0 - iy0, iy1 - y1) < 0.5
        if not edge:
            # courtyard: a couple of trees
            if R.random() < 0.6:
                add_tree((x0 + x1) / 2, (y0 + y1) / 2, 0, R.uniform(0.7, 1.0))
            continue
        x0, y0, x1, y1 = x0 + 0.15, y0 + 0.15, x1 - 0.15, y1 - 0.15
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        mat = pick(MID, MID_W)
        floors = R.randint(3, maxf)
        shop = R.random() < 0.65
        ztop, top = building_box(x0, y0, x1, y1, CURB, floors, mat, shop=shop)
        add_collider(x0, y0, x1, y1, top)
        if R.random() < 0.5:
            rooftop_clutter(x0, y0, x1, y1, ztop + 0.05, R.randint(1, 2))


def residential_block(bx0, by0, bx1, by1, sw):
    block_base(bx0, by0, bx1, by1, sw, "grass")
    street_furniture(bx0, by0, bx1, by1, 13.0, R.choice((0, 1)))
    ix0, iy0, ix1, iy1 = bx0 + sw, by0 + sw, bx1 - sw, by1 - sw
    ym = (iy0 + iy1) / 2
    for row in (0, 1):
        x = ix0
        while x < ix1 - 14:
            fw = R.uniform(16, 24)
            if ix1 - (x + fw) < 14:
                fw = ix1 - x
            lot = (x, iy0, x + fw, ym) if row == 0 else (x, ym, x + fw, iy1)
            house_on_lot(lot, row)
            x += fw


def house_on_lot(lot, row):
    x0, y0, x1, y1 = lot
    fw = x1 - x0
    if R.random() < 0.08:
        # small walk-up apartment
        hx0, hx1 = x0 + 1.5, x1 - 1.5
        if row == 0:
            hy0, hy1 = y0 + 5, y0 + 5 + R.uniform(14, 20)
        else:
            hy1, hy0 = y1 - 5, y1 - 5 - R.uniform(14, 20)
        mat = pick(["fac_brick_red", "fac_plaster_cream", "fac_brick_tan"], [1, 1, 1])
        ztop, top = building_box(hx0, hy0, hx1, hy1, CURB, R.randint(3, 4), mat)
        add_collider(hx0, hy0, hx1, hy1, top)
        return
    w = min(fw - R.uniform(4, 7), R.uniform(9, 14))
    dpt = R.uniform(9, 13)
    setback = R.uniform(5, 8)
    hx0 = x0 + (fw - w) / 2 + R.uniform(-1, 1)
    hx1 = hx0 + w
    if row == 0:
        hy0, hy1 = y0 + setback, y0 + setback + dpt
    else:
        hy1, hy0 = y1 - setback, y1 - setback - dpt
    mat = pick(SIDING, SIDING_W)
    roof = R.choice(("roof_tiles_dark", "roof_tiles_dark", "roof_tiles_red"))
    top = gable_house(hx0, hy0, hx1, hy1, CURB, R.choice((1, 2, 2)), mat, roof, ridge_along_x=R.random() < 0.8)
    add_collider(hx0, hy0, hx1, hy1, top)
    # driveway
    if R.random() < 0.6:
        side = R.choice((-1, 1))
        dx0 = hx1 + 0.5 if side > 0 else hx0 - 3.5
        dx1 = dx0 + 3.0
        if dx0 > x0 + 0.3 and dx1 < x1 - 0.3:
            if row == 0:
                hquad(dx0, y0, dx1, hy0 + 6, CURB + 0.02, "concrete")
            else:
                hquad(dx0, hy1 - 6, dx1, y1, CURB + 0.02, "concrete")
    # yard trees
    for _ in range(R.randint(0, 2)):
        ty = R.uniform(hy1 + 3, y1 - 3) if row == 0 else R.uniform(y0 + 3, hy0 - 3)
        if abs(ty - (hy0 + hy1) / 2) > 4:
            add_tree(R.uniform(x0 + 2, x1 - 2), ty)


def industrial_block(bx0, by0, bx1, by1, sw):
    block_base(bx0, by0, bx1, by1, sw, "concrete")
    street_furniture(bx0, by0, bx1, by1, 0, 0)
    ix0, iy0, ix1, iy1 = bx0 + sw, by0 + sw, bx1 - sw, by1 - sw
    for (x0, y0, x1, y1) in split_lots(ix0, iy0, ix1, iy1, 70, 35):
        ins = R.uniform(5, 10)
        x0, y0, x1, y1 = x0 + ins, y0 + ins, x1 - ins, y1 - ins
        if x1 - x0 < 15 or y1 - y0 < 15:
            continue
        mat = R.choice(("fac_metal_grey", "fac_metal_blue", "fac_metal_grey", "fac_office_dark"))
        ztop, top = building_box(x0, y0, x1, y1, CURB, R.randint(2, 4), mat, parapet=R.random() < 0.5)
        add_collider(x0, y0, x1, y1, top)
        rooftop_clutter(x0, y0, x1, y1, ztop + 0.05, R.randint(0, 3))


def park_block(bx0, by0, bx1, by1, sw, pond=False):
    block_base(bx0, by0, bx1, by1, sw, "grass")
    street_furniture(bx0, by0, bx1, by1, 12.0, 0)
    ix0, iy0, ix1, iy1 = bx0 + sw, by0 + sw, bx1 - sw, by1 - sw
    cx, cy = (ix0 + ix1) / 2, (iy0 + iy1) / 2
    DATA["parks"].append([bx0, by0, bx1, by1])
    if pond:
        w0, w1 = ix0 + 12, ix1 - 12
        v0, v1 = iy0 + 12, iy1 - 12
        DATA["water"].append([w0, v0, w1, v1])
        # stone edge
        for (a0, b0, a1, b1) in ((w0 - 1.2, v0 - 1.2, w1 + 1.2, v0), (w0 - 1.2, v1, w1 + 1.2, v1 + 1.2),
                                 (w0 - 1.2, v0, w0, v1), (w1, v0, w1 + 1.2, v1)):
            plain_box(a0, b0, a1, b1, CURB, CURB + 0.35, "concrete", "concrete")
        for k in range(14):
            a = k / 14 * 6.283
            add_tree(cx + math.cos(a) * ((w1 - w0) / 2 + 6), cy + math.sin(a) * ((v1 - v0) / 2 + 6), 0)
        for (bx, by, rot) in ((cx, v0 - 4, 0), (cx, v1 + 4, math.pi), (w0 - 4, cy, -math.pi / 2), (w1 + 4, cy, math.pi / 2)):
            DATA["benches"].append([round(bx, 2), round(by, 2), rot])
        return
    # cross paths
    hquad(cx - 2, iy0, cx + 2, iy1, CURB + 0.02, "plaza")
    hquad(ix0, cy - 2, ix1, cy + 2, CURB + 0.02, "plaza")
    for (bx, by, rot) in ((cx + 3.2, cy + 12, math.pi / 2), (cx - 3.2, cy - 12, -math.pi / 2), (cx + 12, cy - 3.2, 0),
                          (cx - 12, cy + 3.2, math.pi)):
        DATA["benches"].append([round(bx, 2), round(by, 2), rot])
    for _ in range(R.randint(18, 34)):
        tx, ty = R.uniform(ix0 + 3, ix1 - 3), R.uniform(iy0 + 3, iy1 - 3)
        if abs(tx - cx) > 5 and abs(ty - cy) > 5:
            add_tree(tx, ty)


def build_blocks():
    for i in range(NL):
        for j in range(NL):
            bx0 = LINES[i] + WID[i] / 2
            bx1 = LINES[i + 1] - WID[i + 1] / 2
            by0 = LINES[j] + WID[j] / 2
            by1 = LINES[j + 1] - WID[j + 1] / 2
            sw = max(SIDEWALK[i], SIDEWALK[i + 1], SIDEWALK[j], SIDEWALK[j + 1]) - 1.0 + 1.0
            cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
            d = math.hypot(cx, cy) * (1 + 0.12 * math.sin(cx / 300.0) * math.cos(cy / 260.0))
            if -1000 < cx < -375 and 375 < cy < 1000:
                park_block(bx0, by0, bx1, by1, sw, pond=(abs(cx + 687.5) < 60 and abs(cy + -687.5) < 60))
                kind = "park"
            elif cx > 1300 and cy < -1200:
                industrial_block(bx0, by0, bx1, by1, sw)
                kind = "industrial"
            elif d < 650:
                if R.random() < 0.04:
                    park_block(bx0, by0, bx1, by1, sw)
                    kind = "park"
                else:
                    downtown_block(bx0, by0, bx1, by1, sw, d)
                    kind = "downtown"
            elif d < 1500:
                if R.random() < 0.05:
                    park_block(bx0, by0, bx1, by1, sw)
                    kind = "park"
                else:
                    midtown_block(bx0, by0, bx1, by1, sw, d)
                    kind = "midtown"
            else:
                if R.random() < 0.05:
                    park_block(bx0, by0, bx1, by1, sw)
                    kind = "park"
                else:
                    residential_block(bx0, by0, bx1, by1, sw)
                    kind = "residential"
            DATA["districts"].append([round(bx0, 1), round(by0, 1), round(bx1, 1), round(by1, 1), kind])


def build_traffic_and_cars():
    for i in range(NL + 1):
        for j in range(NL + 1):
            if WID[i] < 20 and WID[j] < 20:
                continue
            x, y = LINES[i], LINES[j]
            hx, hy = WID[i] / 2 + 1.2, WID[j] / 2 + 1.2
            # one signal per corner, arm pointing over the approaching lanes
            for (sx, sy, rot) in ((hx, -hy, math.pi / 2), (-hx, hy, -math.pi / 2), (-hx, -hy, 0.0), (hx, hy, math.pi)):
                if abs(x + sx) < HALF and abs(y + sy) < HALF:
                    DATA["tlights"].append([round(x + sx, 2), round(y + sy, 2), rot])
    # parked cars along local streets (parking lane next to curb)
    for i in range(NL + 1):
        if WID[i] > 20:
            continue
        for j in range(NL):
            ya = LINES[j] + WID[j] / 2 + 9
            yb = LINES[j + 1] - WID[j + 1] / 2 - 9
            for side in (-1, 1):
                x = LINES[i] + side * (WID[i] / 2 - 1.25)
                y = ya
                while y < yb:
                    if R.random() < 0.3:
                        rot = math.pi / 2 if side > 0 else -math.pi / 2
                        DATA["cars"].append([round(x, 2), round(y + R.uniform(-0.3, 0.3), 2), rot, R.randint(0, 11)])
                    y += 6.5
    for j in range(NL + 1):
        if WID[j] > 20:
            continue
        for i in range(NL):
            xa = LINES[i] + WID[i] / 2 + 9
            xb = LINES[i + 1] - WID[i + 1] / 2 - 9
            for side in (-1, 1):
                y = LINES[j] + side * (WID[j] / 2 - 1.25)
                x = xa
                while x < xb:
                    if R.random() < 0.3:
                        rot = math.pi if side > 0 else 0.0
                        DATA["cars"].append([round(x + R.uniform(-0.3, 0.3), 2), round(y, 2), rot, R.randint(0, 11)])
                    x += 6.5


# --------------------------------------------------------------------------- outskirts terrain
def build_terrain():
    """Rolling hills beyond the city limits so the horizon isn't a cliff."""
    n = 96
    size = 16000.0
    verts, faces, uvs = [], [], []
    rng = np.random.default_rng(5)
    ph = rng.uniform(0, 6.28, 8)
    for yi in range(n + 1):
        for xi in range(n + 1):
            x = -size / 2 + size * xi / n
            y = -size / 2 + size * yi / n
            edge = max(abs(x), abs(y)) - (HALF + 150)
            h = 0.0
            if edge > 0:
                f = min(1.0, edge / 2500)
                h = f * (120 + 90 * math.sin(x / 900 + ph[0]) * math.cos(y / 1100 + ph[1])
                         + 50 * math.sin(x / 400 + ph[2] + y / 700))
                h = max(h, 0.0) * f
            verts.append((x, y, h - 0.05))
    for yi in range(n):
        for xi in range(n):
            a = yi * (n + 1) + xi
            faces.append((a, a + 1, a + n + 2, a + n + 1))
    me = bpy.data.meshes.new("terrain")
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    co = np.array([verts[li] for f in faces for li in f])
    uv.data.foreach_set("uv", (co[:, :2] / 8.0).ravel())
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(get_mat("grass"))
    ob = bpy.data.objects.new("terrain", me)
    bpy.context.scene.collection.objects.link(ob)


# --------------------------------------------------------------------------- materials & assembly
MATS = {}


def get_mat(name):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    path = os.path.join(TEX, f"{name}_albedo.jpg")
    if os.path.exists(path):
        img = bpy.data.images.load(path, check_existing=True)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
        npath = os.path.join(TEX, f"{name}_normal.jpg")
        if os.path.exists(npath):
            ni = bpy.data.images.load(npath, check_existing=True)
            ni.colorspace_settings.name = "Non-Color"
            nn = nt.nodes.new("ShaderNodeTexImage")
            nn.image = ni
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(nn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        if name.startswith("fac_glass"):
            bsdf.inputs["Metallic"].default_value = 0.8
            bsdf.inputs["Roughness"].default_value = 0.1
        else:
            bsdf.inputs["Roughness"].default_value = 0.85
    MATS[name] = m
    return m


def assemble():
    col = bpy.data.collections.new("City")
    bpy.context.scene.collection.children.link(col)
    total_v = 0
    for (cx, cy, mat), b in BUILDERS.items():
        name = f"c{cx}{cy}_{mat}"
        me = bpy.data.meshes.new(name)
        me.from_pydata(b.v, [], b.f)
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.asarray(b.uv, dtype=np.float32).ravel())
        me.materials.append(get_mat(mat))
        me.validate(clean_customdata=False)
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        total_v += len(b.v)
    print("objects", len(BUILDERS), "verts", total_v)


def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    build_roads()
    build_blocks()
    build_traffic_and_cars()
    build_terrain()
    assemble()
    # water surfaces (separate object so the game can give it a water shader)
    for k, (x0, y0, x1, y1) in enumerate(DATA["water"]):
        me = bpy.data.meshes.new(f"water{k}")
        me.from_pydata([(x0, y0, 0.3), (x1, y0, 0.3), (x1, y1, 0.3), (x0, y1, 0.3)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", [x0 / 20, y0 / 20, x1 / 20, y0 / 20, x1 / 20, y1 / 20, x0 / 20, y1 / 20])
        wm = bpy.data.materials.get("water") or bpy.data.materials.new("water")
        wm.diffuse_color = (0.05, 0.12, 0.15, 1)
        me.materials.append(wm)
        ob = bpy.data.objects.new(f"water{k}", me)
        bpy.context.scene.collection.objects.link(ob)
    # spawn: sidewalk near city centre
    DATA["spawn"] = [LINES[20] + WID[20] / 2 + 2.0, LINES[20] + WID[20] / 2 + 2.0, CURB]
    os.makedirs(os.path.join(GAME, "blender"), exist_ok=True)
    os.makedirs(os.path.join(GAME, "web", "assets"), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(GAME, "blender", "city.blend"))
    bpy.ops.export_scene.gltf(filepath=os.path.join(GAME, "web", "assets", "city.glb"), export_format="GLB",
                              export_image_format="NONE", export_yup=True, export_apply=False,
                              export_texcoords=True, export_normals=True, export_materials="EXPORT",
                              export_cameras=False, export_lights=False)
    with open(os.path.join(GAME, "web", "assets", "city_data.json"), "w") as f:
        json.dump(DATA, f, separators=(",", ":"))
    print("CITY DONE buildings", len(DATA["buildings"]), "trees", len(DATA["trees"]), "lamps", len(DATA["lamps"]),
          "cars", len(DATA["cars"]), "tlights", len(DATA["tlights"]))


main()
