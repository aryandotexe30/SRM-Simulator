"""
Maruti Suzuki Alto 800 (2019 facelift, as sold 2019-2023).

Reference specs (Maruti / CarDekho):
  length 3445 mm, width 1515 mm, height 1475 mm, wheelbase 2360 mm, ground clearance 160 mm,
  tyres 145/80 R12 (tyre radius ~ 268 mm), track ~1295 mm.
Design cues (matched against front-3/4 press photos):
  tall rounded nose, short sloping bonnet; big teardrop headlamps with chrome bezel, clear reflector bowl
  and amber indicator at the outer end; full-width black slatted upper grille with centre emblem;
  deep bumper with the number plate on top and a large trapezoid honeycomb lower grille; small black
  fog-lamp slots in the bumper corners; amber repeater on the front fender; swage line rising along the
  doors; black B-pillar, door handles and mirrors; silver full wheel covers; tall vertical tail lamps.

Body = x-slices (constant-x cross sections) lofted from smooth (monotone-cubic) profile curves, with each
cross-section itself smoothed by centripetal Catmull-Rom.  Details are projected onto the body.
"""
import math, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import bpy
from . import common as C

ID = "alto800"
LABEL = "Maruti Suzuki Alto 800"
L, W, H = 3.445, 1.515, 1.475
WB = 2.36
FRONT_OH = 0.63
XF = WB / 2 + FRONT_OH                  # +1.81
XR = XF - L                             # -1.635
TYRE_R = 0.268
TRACK = 1.295
COLORS = {   # 2019-2023 palette, weighted roughly by how often you see them
    "Solid White": ("#eeeeea", 5), "Silky Silver": ("#b8babc", 5), "Granite Grey": ("#4a4c4f", 4),
    "Mojito Green": ("#8bb33a", 1), "Uptown Red": ("#a3191f", 2), "Cerulean Blue": ("#1f5aa0", 2),
}


# ----------------------------------------------------------------------------- smooth curves
def smooth(points):
    """Monotone cubic (Fritsch-Carlson) through (x, y) points: smooth, no overshoot."""
    pts = sorted(points)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    n = len(pts)
    d = [(ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k]) for k in range(n - 1)]
    m = [d[0]] + [0.0] * (n - 2) + [d[-1]]
    for k in range(1, n - 1):
        if d[k - 1] * d[k] <= 0:
            m[k] = 0.0
        else:
            h0, h1 = xs[k] - xs[k - 1], xs[k + 1] - xs[k]
            m[k] = 3 * (h0 + h1) / ((2 * h1 + h0) / d[k - 1] + (h1 + 2 * h0) / d[k])

    def f(x):
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        lo, hi = 0, n - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if xs[mid] <= x:
                lo = mid
            else:
                hi = mid
        h = xs[hi] - xs[lo]
        t = (x - xs[lo]) / h
        t2, t3 = t * t, t * t * t
        return ((2 * t3 - 3 * t2 + 1) * ys[lo] + (t3 - 2 * t2 + t) * h * m[lo]
                + (-2 * t3 + 3 * t2) * ys[hi] + (t3 - t2) * h * m[hi])
    return f


def catmull(p0, p1, p2, p3, t, alpha=0.5):
    """Centripetal Catmull-Rom point between p1 and p2 (2D/3D tuples)."""
    P = [Vector(p) for p in (p0, p1, p2, p3)]

    def tj(ti, a, b):
        return ti + max((b - a).length, 1e-5) ** alpha
    t0 = 0.0
    t1 = tj(t0, P[0], P[1])
    t2 = tj(t1, P[1], P[2])
    t3 = tj(t2, P[2], P[3])
    tt = t1 + (t2 - t1) * t
    A1 = P[0] * ((t1 - tt) / (t1 - t0)) + P[1] * ((tt - t0) / (t1 - t0))
    A2 = P[1] * ((t2 - tt) / (t2 - t1)) + P[2] * ((tt - t1) / (t2 - t1))
    A3 = P[2] * ((t3 - tt) / (t3 - t2)) + P[3] * ((tt - t2) / (t3 - t2))
    B1 = A1 * ((t2 - tt) / (t2 - t0)) + A2 * ((tt - t0) / (t2 - t0))
    B2 = A2 * ((t3 - tt) / (t3 - t1)) + A3 * ((tt - t1) / (t3 - t1))
    return B1 * ((t2 - tt) / (t2 - t1)) + B2 * ((tt - t1) / (t2 - t1))


def resample(pts, sub, closed=False, start_phantom=None, end_phantom=None):
    """Catmull-Rom resample a polyline: `sub` pieces per segment. Returns (points, segment index of each)."""
    n = len(pts)
    out, seg = [], []
    last = n if closed else n - 1
    for i in range(last):
        if closed:
            p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        else:
            p0 = pts[i - 1] if i > 0 else (start_phantom or tuple(2 * a - b for a, b in zip(pts[0], pts[1])))
            p1, p2 = pts[i], pts[i + 1]
            p3 = pts[i + 2] if i + 2 < n else (end_phantom or tuple(2 * a - b for a, b in zip(pts[-1], pts[-2])))
        for s in range(sub):
            out.append(tuple(catmull(p0, p1, p2, p3, s / sub)))
            seg.append(i)
    if not closed:
        out.append(tuple(pts[-1]))
        seg.append(n - 2)
    return out, seg


# ----------------------------------------------------------------------------- profiles (x forward)
P = {
    # roof / bonnet centreline
    "ztop": smooth([(XF, 0.640), (XF - 0.006, 0.690), (XF - 0.018, 0.728), (XF - 0.040, 0.758), (XF - 0.080, 0.782),
                    (1.62, 0.808), (1.45, 0.836), (1.25, 0.868), (1.10, 0.893), (1.03, 0.908), (0.97, 0.935),
                    (0.80, 1.035), (0.55, 1.185), (0.30, 1.325), (0.15, 1.395), (0.02, 1.435), (-0.25, 1.462),
                    (-0.55, 1.475), (-0.95, 1.462), (-1.18, 1.440), (-1.30, 1.412), (-1.38, 1.375),
                    (-1.45, 1.300), (-1.51, 1.200), (-1.555, 1.100), (-1.585, 1.020), (-1.605, 0.930), (-1.620, 0.820),
                    (-1.628, 0.720), (-1.633, 0.660), (XR, 0.630)]),
    "zb": smooth([(XF, 0.330), (XF - 0.02, 0.290), (XF - 0.06, 0.262), (1.62, 0.245), (1.45, 0.232),
                  (1.20, 0.222), (0.0, 0.215), (-1.20, 0.222), (-1.45, 0.240), (-1.56, 0.268), (-1.61, 0.300),
                  (XR, 0.335)]),
    # max half width (plan shape), rounded nose and tail
    "w": smooth([(XF, 0.420), (XF - 0.004, 0.500), (XF - 0.012, 0.560), (XF - 0.030, 0.620), (XF - 0.060, 0.668),
                 (XF - 0.110, 0.705), (1.55, 0.732), (1.35, 0.748), (1.0, 0.756), (-1.0, 0.757), (-1.35, 0.752),
                 (-1.50, 0.740), (-1.57, 0.722), (-1.605, 0.700), (-1.625, 0.665), (XR + 0.004, 0.610), (XR, 0.560)]),
    # fender top / window base line
    "zbelt": smooth([(XF, 0.600), (XF - 0.02, 0.690), (XF - 0.06, 0.745), (1.62, 0.775), (1.45, 0.805),
                     (1.25, 0.838), (1.05, 0.872), (0.95, 0.895), (0.60, 0.915), (0.0, 0.930), (-0.60, 0.945),
                     (-1.10, 0.962), (-1.35, 0.975), (-1.50, 0.970), (-1.57, 0.935), (-1.60, 0.860),
                     (-1.625, 0.720), (XR, 0.600)]),
    # side glass top / A-pillar / roof rail / D-pillar line
    "zrail": smooth([(1.00, 0.900), (0.93, 0.940), (0.75, 1.045), (0.50, 1.180), (0.25, 1.300), (0.08, 1.360),
                     (-0.20, 1.390), (-0.70, 1.395), (-1.05, 1.378), (-1.22, 1.352), (-1.33, 1.315), (-1.42, 1.250),
                     (-1.50, 1.165), (-1.555, 1.080), (-1.59, 0.960), (-1.61, 0.870)]),
    # half width at the glass top
    "wr": smooth([(1.00, 0.660), (0.80, 0.640), (0.50, 0.615), (0.20, 0.598), (0.0, 0.594), (-1.20, 0.594),
                  (-1.40, 0.585), (-1.52, 0.560), (-1.60, 0.520)]),
    # crease / swage line on the doors (rises toward the rear)
    "zsw": smooth([(XF, 0.52), (1.55, 0.60), (1.20, 0.64), (0.90, 0.665), (0.0, 0.705), (-0.90, 0.745),
                   (-1.30, 0.765), (-1.55, 0.74), (XR, 0.62)]),
}
# feature x positions
WS_BASE, WS_TOP = 0.975, 0.045          # windscreen (centreline)
A_BASE = 0.985                          # where the greenhouse starts
SG_FRONT, SG_REAR = 0.93, -1.17         # side glass extent
MIRROR_SAIL = (0.70, 0.95)              # black triangle the mirror mounts on
B_PILLAR = (-0.405, -0.315)
REAR_GLASS = (-1.560, -1.330)
GREEN_START, GREEN_FULL = 1.02, 0.90    # bonnet -> greenhouse blend


def greenhouse(x):
    if x >= GREEN_START:
        return 0.0
    if x <= GREEN_FULL:
        return 1.0
    t = (GREEN_START - x) / (GREEN_START - GREEN_FULL)
    return t * t * (3 - 2 * t)


def section(x):
    """Half cross-section control points (y, z), bottom centre -> top centre. Index = 'row'."""
    zb, ztop, w, zbelt = P["zb"](x), P["ztop"](x), P["w"](x), P["zbelt"](x)
    zbelt = min(zbelt, ztop - 0.012)
    wb = w - 0.05
    g = greenhouse(x)
    if x > XR + 0.03 and x < REAR_GLASS[0] + 0.03:
        g = min(g, max(0.0, (x - (XR + 0.03)) / (REAR_GLASS[0] + 0.03 - XR - 0.03)))
    # greenhouse values
    zr_g = min(P["zrail"](x), ztop - 0.03)
    wr_g = min(P["wr"](x), wb - 0.05)
    # bonnet values: "rail" sits just inboard of the fender top (bonnet shut line)
    zr_b = zbelt + 0.006
    wr_b = wb - 0.06
    zrail = zr_b + (zr_g - zr_b) * g
    wr = wr_b + (wr_g - wr_b) * g
    zrail = max(zrail, zbelt + 0.004)
    zsw = min(P["zsw"](x), zbelt - 0.06)
    zsill = min(zb + 0.12, zsw - 0.06)
    crown = ztop - zrail
    return [
        (0.0, zb),                                        # 0 under
        (w - 0.13, zb),                                   # 1 under -> sill
        (w - 0.030, zb + 0.030),                          # 2 bumper / sill
        (w - 0.002, zsill),                               # 3 lower door
        (w + 0.008, (zsill + zsw) / 2),                   # 4 lower door
        (w + 0.006, zsw),                                 # 5 swage line
        (w + 0.004, zsw + 0.018),                         # 6 upper door
        (w - 0.006, zbelt - 0.035),                       # 7 shoulder
        (wb, zbelt),                                      # 8 belt / fender top  (sharp)
        ((wb + wr) / 2 + 0.012 * g, (zbelt + zrail) / 2),  # 9 side glass
        (wr, zrail),                                      # 10 rail / A-pillar  (sharp)
        (wr - 0.04, zrail + crown * 0.55),                # 11 roof edge
        (wr * 0.55, ztop - crown * 0.05),                 # 12 roof
        (0.0, ztop),                                      # 13 centre
    ]


SHARP = (8, 10)


def fine_section(x, hi):
    """Smoothed half section: list of (y, z) and the control row each segment came from."""
    ctrl = section(x)
    if not hi:
        return ctrl, list(range(len(ctrl) - 1)) + [len(ctrl) - 2]
    runs = [(0, SHARP[0]), (SHARP[0], SHARP[1]), (SHARP[1], len(ctrl) - 1)]
    subs = (2, 1, 2)
    pts, rows = [], []
    for (a, b), sub in zip(runs, subs):
        run = ctrl[a:b + 1]
        sp = (-ctrl[1][0], ctrl[1][1]) if a == 0 else None
        ep = (-ctrl[-2][0], ctrl[-2][1]) if b == len(ctrl) - 1 else None
        rp, rs = resample(run, sub, start_phantom=sp, end_phantom=ep)
        if pts:
            rp, rs = rp[1:], rs[1:]
        pts += rp
        rows += [a + s for s in rs]
    return pts, rows


def face_material(x, row, z):
    if row == 0:
        return "car_plastic"
    if row in (8, 9):            # side glass band
        lo_rear = SG_REAR - 0.05 + (z - 0.96) * 0.38      # rear door glass: trailing edge slants forward
        if lo_rear <= x <= SG_FRONT:
            if B_PILLAR[0] <= x <= B_PILLAR[1]:
                return "car_trim"
            if MIRROR_SAIL[0] <= x and row == 8:
                return "car_trim"
            return "car_glass"
        return "car_paint"
    if row >= 11:
        if WS_TOP <= x <= WS_BASE:
            return "car_glass"
        if REAR_GLASS[0] <= x <= REAR_GLASS[1]:
            return "car_glass"
    return "car_paint"


def stations(hi):
    keys = [XF, XR, WS_BASE, WS_TOP, SG_FRONT, SG_REAR, SG_REAR - 0.05, SG_REAR + 0.02, MIRROR_SAIL[0],
            B_PILLAR[0], B_PILLAR[1], REAR_GLASS[0], REAR_GLASS[1], GREEN_START, GREEN_FULL]
    xs = set()
    for k in keys:
        xs.add(round(k, 4))
        if hi and XR < k < XF:
            xs.add(round(k - 0.006, 4))
            xs.add(round(k + 0.006, 4))
    x = XR
    while x < XF:
        xs.add(round(x, 4))
        near = min(x - XR, XF - x)
        if hi:
            step = 0.007 if near < 0.05 else 0.014 if near < 0.14 else 0.03 if near < 0.30 else 0.055
            if -1.235 < x < -1.03:
                step = 0.012          # slanted rear-door glass edge
        else:
            step = 0.03 if near < 0.08 else 0.07 if near < 0.25 else 0.2
        x += step
    xs = sorted(v for v in xs if XR <= v <= XF)
    out = [xs[0]]
    for v in xs[1:]:
        if v - out[-1] > 0.003:
            out.append(v)
    if out[-1] != XF:
        out[-1] = XF
    return out


def build_body(hi):
    bm = bmesh.new()
    bm.loops.layers.uv.verify()
    st = stations(hi)
    rings, rowsets = [], None
    for x in st:
        half, rows = fine_section(x, hi)
        left = [(x, y, z) for (y, z) in half]
        right = [(x, -y, z) for (y, z) in reversed(half[1:-1])]
        rings.append([bm.verts.new(p) for p in left + right])
        rowsets = rows
    n = len(rings[0])
    M = len(rowsets)                       # points on the half (incl. both centres)
    for i in range(len(st) - 1):
        xm = (st[i] + st[i + 1]) / 2
        a, b = rings[i], rings[i + 1]
        for k in range(n):
            k2 = (k + 1) % n
            f = bm.faces.new((a[k], a[k2], b[k2], b[k]))
            hk = k if k < M - 1 else n - 1 - k
            hk = min(max(hk, 0), M - 2)
            zc = (a[k].co.z + a[k2].co.z) / 2
            f.material_index = C.MI[face_material(xm, rowsets[hk], zc)]
            f.smooth = True
    for ring, rev in ((rings[0], False), (rings[-1], True)):
        f = bm.faces.new(list(reversed(ring)) if rev else ring)
        f.material_index = C.MI["car_paint"]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return bm


# ----------------------------------------------------------------------------- projected details
class Proj:
    def __init__(self, ob):
        self.bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())

    def hit(self, p, ref=None, direction=None, offset=0.004):
        p = Vector(p)
        if direction is not None:
            d = Vector(direction).normalized()          # pointing INTO the body
        else:
            d = (Vector(ref) - p).normalized()
        h = self.bvh.ray_cast(p - d * 0.35, d, 1.0)
        if h[0] is None:
            return None
        return h[0] + h[1] * offset

    def _orient(self, bm, faces, out_dir_fn):
        for f in faces:
            f.normal_update()
            if f.normal.dot(out_dir_fn(f.calc_center_median())) < 0:
                f.normal_flip()

    def poly(self, bm, mat, outline, ref=None, direction=None, offset=0.004, rings=3, sub=3, mirror=True,
             closed_smooth=True):
        """Star-convex outline (3D points roughly on the surface) filled with concentric rings, projected."""
        made = []
        for sg in ((1, -1) if mirror else (1,)):
            ol = [(p[0], p[1] * sg, p[2]) for p in outline]
            if closed_smooth:
                ol, _ = resample(ol, sub, closed=True)
            c = Vector((0, 0, 0))
            for p in ol:
                c += Vector(p)
            c /= len(ol)
            rf = None if ref is None else (ref[0], ref[1] * sg, ref[2])
            dr = None if direction is None else (direction[0], direction[1] * sg, direction[2])
            centre = self.hit(c, rf, dr, offset)
            grid = []
            for r in range(1, rings + 1):
                t = r / rings
                row = []
                for p in ol:
                    q = c.lerp(Vector(p), t)
                    row.append(self.hit(q, rf, dr, offset))
                grid.append(row)
            if centre is None:
                continue
            vc = bm.verts.new(centre)
            vgrid = [[bm.verts.new(p) if p is not None else None for p in row] for row in grid]
            m = len(ol)
            for i in range(m):
                a, b = vgrid[0][i], vgrid[0][(i + 1) % m]
                if a and b:
                    made.append(bm.faces.new((vc, a, b)))
            for r in range(rings - 1):
                for i in range(m):
                    q = [vgrid[r][i], vgrid[r][(i + 1) % m], vgrid[r + 1][(i + 1) % m], vgrid[r + 1][i]]
                    if all(q):
                        try:
                            made.append(bm.faces.new(q))
                        except ValueError:
                            pass
            for f in made[-(m * rings):]:
                f.material_index = C.MI[mat]
                f.smooth = True
        self._orient(bm, made, self._outward(ref, direction))
        return made

    def _outward(self, ref, direction):
        if direction is not None:
            d = Vector(direction).normalized()

            def fn(p):
                return Vector((-d.x, -d.y * (1 if p.y >= 0 else -1), -d.z))
            return fn

        def fn(p):
            r = Vector((ref[0], ref[1] * (1 if p.y >= 0 else -1), ref[2]))
            return p - r
        return fn

    def line(self, bm, mat, pts, width, ref=None, direction=None, offset=0.003, sub=4, mirror=True, smooth=True):
        """Thin projected strip along a polyline (shut lines, creases, frames)."""
        made = []
        for sg in ((1, -1) if mirror else (1,)):
            pl = [(p[0], p[1] * sg, p[2]) for p in pts]
            if smooth and len(pl) > 2:
                pl, _ = resample(pl, sub)
            rf = None if ref is None else (ref[0], ref[1] * sg, ref[2])
            dr = None if direction is None else (direction[0], direction[1] * sg, direction[2])
            pairs = []
            for i, p in enumerate(pl):
                a = Vector(pl[max(i - 1, 0)])
                b = Vector(pl[min(i + 1, len(pl) - 1)])
                t = (b - a).normalized()
                d = Vector(dr).normalized() if dr is not None else (Vector(rf) - Vector(p)).normalized()
                s = t.cross(d).normalized() * (width / 2)
                pa = self.hit(Vector(p) - s, rf, dr, offset)
                pb = self.hit(Vector(p) + s, rf, dr, offset)
                pairs.append((pa, pb))
            vs = [(bm.verts.new(a) if a else None, bm.verts.new(b) if b else None) for a, b in pairs]
            for i in range(len(vs) - 1):
                q = [vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]]
                if all(q):
                    f = bm.faces.new(q)
                    f.material_index = C.MI[mat]
                    f.smooth = True
                    made.append(f)
        self._orient(bm, made, self._outward(ref, direction))
        return made


def circle(c, r, axis_u, axis_v, n=16):
    c, u, v = Vector(c), Vector(axis_u).normalized(), Vector(axis_v).normalized()
    return [tuple(c + u * (r * math.cos(2 * math.pi * k / n)) + v * (r * math.sin(2 * math.pi * k / n))) for k in range(n)]


def inside(poly2, y, z):
    c = False
    for i in range(len(poly2)):
        (y1, z1), (y2, z2) = poly2[i], poly2[(i + 1) % len(poly2)]
        if (z1 > z) != (z2 > z) and y < (y2 - y1) * (z - z1) / (z2 - z1) + y1:
            c = not c
    return c


def clamp_in(poly2, y, z):
    """Point inside the polygon, or the nearest point on its boundary."""
    if inside(poly2, y, z):
        return y, z
    best, bd = (y, z), 1e9
    for i in range(len(poly2)):
        (y1, z1), (y2, z2) = poly2[i], poly2[(i + 1) % len(poly2)]
        dy, dz = y2 - y1, z2 - z1
        t = max(0.0, min(1.0, ((y - y1) * dy + (z - z1) * dz) / (dy * dy + dz * dz)))
        qy, qz = y1 + dy * t, z1 + dz * t
        d = (qy - y) ** 2 + (qz - z) ** 2
        if d < bd:
            best, bd = (qy, qz), d
    return best


def honeycomb(bm, pr, outline_yz, x_front, r, offset, mat="car_trim"):
    """Hexagon frame grid (glossy black honeycomb) inside a y-z outline, projected along -x."""
    dy, dz = r * math.sqrt(3), r * 1.5
    zs = [p[1] for p in outline_yz]
    ys = [p[0] for p in outline_yz]
    z = min(zs)
    j = 0
    made = []
    while z <= max(zs):
        y = min(ys) + (dy / 2 if j % 2 else 0)
        while y <= max(ys):
            outer = [(y + r * math.cos(math.pi / 6 + k * math.pi / 3), z + r * math.sin(math.pi / 6 + k * math.pi / 3)) for k in range(6)]
            if sum(inside(outline_yz, a, b) for a, b in outer) >= 2 or inside(outline_yz, y, z):
                inner = [(y + (a - y) * 0.68, z + (b - z) * 0.68) for a, b in outer]
                outer = [clamp_in(outline_yz, a, b) for a, b in outer]
                inner = [clamp_in(outline_yz, a, b) for a, b in inner]
                if True:
                    vo = [pr.hit((x_front, a, b), direction=(-1, 0, 0), offset=offset) for a, b in outer]
                    vi = [pr.hit((x_front, a, b), direction=(-1, 0, 0), offset=offset * 0.45) for a, b in inner]
                    if all(vo) and all(vi):
                        VO = [bm.verts.new(p) for p in vo]
                        VI = [bm.verts.new(p) for p in vi]
                        for k in range(6):
                            f = bm.faces.new((VO[k], VO[(k + 1) % 6], VI[(k + 1) % 6], VI[k]))
                            f.material_index = C.MI[mat]
                            made.append(f)
            y += dy
        z += dz
        j += 1
    for f in made:
        f.normal_update()
        if f.normal.x < 0:
            f.normal_flip()


def wheel(bm, x, y_side, hi):
    """145/80 R12 tyre + silver full wheel cover (5 twin-spoke pattern) like the factory covers."""
    side = 1 if y_side > 0 else -1
    R, hw, rim = TYRE_R, 0.145 / 2, 0.1524 + 0.012
    segs = 30 if hi else 10
    tyre = [(rim + 0.005, -hw + 0.008), (R - 0.035, -hw), (R - 0.010, -hw * 0.75), (R, -hw * 0.35), (R, hw * 0.35),
            (R - 0.010, hw * 0.75), (R - 0.035, hw), (rim + 0.005, hw - 0.008)]
    if not hi:
        tyre = [(rim, -hw), (R, -hw * 0.8), (R, hw * 0.8), (rim, hw)]
    C.lathe(bm, tyre, (x, y_side, R), side, segs, lambda i, s: "car_tire")
    if not hi:
        C.lathe(bm, [(rim, hw), (0.001, hw + 0.02)], (x, y_side, R), side, segs, lambda i, s: "car_hubcap")
        return
    face = [(rim + 0.005, hw - 0.008), (rim + 0.001, hw + 0.004), (rim * 0.95, hw + 0.014), (rim * 0.86, hw + 0.020),
            (rim * 0.70, hw + 0.024), (rim * 0.52, hw + 0.026), (rim * 0.36, hw + 0.030), (rim * 0.26, hw + 0.036),
            (rim * 0.16, hw + 0.040), (0.001, hw + 0.041)]

    def cover(i, s):
        if i == 0:
            return "car_tire"
        if i == 1:
            return "car_plastic"          # dark gap between cover and tyre bead
        # five twin spokes: slots between them on rings 3..5
        ph = s % 6
        if i in (3, 4, 5) and ph == 3:
            return "car_plastic"
        if i in (4,) and ph == 0:
            return "car_plastic"          # thin split inside each twin spoke
        if i == 6:
            return "car_chrome"           # centre cap ring
        return "car_hubcap"
    C.lathe(bm, face, (x, y_side, R), side, segs, cover)
    C.lathe(bm, [(0.001, -hw - 0.005), (rim + 0.005, -hw + 0.008)], (x, y_side, R), side, segs, lambda i, s: "car_plastic")


def build(detail="high"):
    hi = detail == "high"
    name = f"car_{ID}" + ("" if hi else "_lod1")
    body = C.new_object(name + "_body", build_body(hi))
    spec = dict(width=2 * 0.757, wheel_r=TYRE_R, arch_r=0.300, axles=(WB / 2, -WB / 2))
    C.subdivide_and_cut(body, spec, 0)
    # wheel-arch cut faces -> black (they read as a pale ring otherwise)
    for poly in body.data.polygons:
        c = poly.center
        for ax in (WB / 2, -WB / 2):
            if abs(c.y) > 0.55 and abs(math.hypot(c.x - ax, c.z - (TYRE_R + 0.01)) - 0.300) < 0.004:
                poly.material_index = C.MI["car_plastic"]
    pr = Proj(body)                   # projector sees the uncut bumper surface
    LG = [(-0.46, 0.300), (-0.28, 0.500), (-0.24, 0.512), (0.24, 0.512), (0.28, 0.500), (0.46, 0.300), (0.42, 0.283), (-0.42, 0.283)]
    if hi:   # real opening in the bumper for the lower grille
        cb = bmesh.new()
        f0 = [cb.verts.new((XF - 0.045, y, z)) for y, z in LG]
        f1 = [cb.verts.new((XF + 0.30, y, z)) for y, z in LG]
        cb.faces.new(f0)
        cb.faces.new(list(reversed(f1)))
        n = len(LG)
        for i in range(n):
            cb.faces.new((f0[i], f1[i], f1[(i + 1) % n], f0[(i + 1) % n]))
        bmesh.ops.recalc_face_normals(cb, faces=cb.faces[:])
        cutter = C.new_object("grille_cutter", cb)
        for poly in cutter.data.polygons:
            poly.material_index = C.MI["car_trim"]
        bpy.context.view_layer.objects.active = body
        mod = body.modifiers.new("grille", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
        mod.material_mode = "TRANSFER"
        bpy.ops.object.modifier_apply(modifier="grille")
        bpy.data.objects.remove(cutter, do_unlink=True)
    bm = bmesh.new()
    bm.loops.layers.uv.verify()
    NOSE = (1.05, 0.0, 0.62)          # radial projection centre for the front fascia
    TAIL = (-1.05, 0.0, 0.75)
    SIDE = (0, -1, 0)
    rg = 4 if hi else 1
    sb = 3 if hi else 1

    # --- headlamps: big teardrop, inner end low beside the grille, outer end sweeping up the fender
    lamp = [(XF - 0.008, 0.315, 0.700), (XF - 0.010, 0.345, 0.652), (XF - 0.026, 0.440, 0.638),
            (XF - 0.060, 0.550, 0.650), (1.665, 0.640, 0.682), (1.58, 0.695, 0.730), (1.50, 0.718, 0.776),
            (1.465, 0.722, 0.802), (1.52, 0.705, 0.812), (1.61, 0.645, 0.804), (1.69, 0.545, 0.792),
            (XF - 0.040, 0.430, 0.780), (XF - 0.020, 0.345, 0.758)]
    bezel = [((p[0] - 1.65) * 1.06 + 1.65, (p[1] - 0.50) * 1.07 + 0.50, (p[2] - 0.73) * 1.18 + 0.73) for p in lamp]
    pr.poly(bm, "car_trim", bezel, ref=NOSE, offset=0.004, rings=1 if not hi else 2, sub=sb)
    pr.poly(bm, "car_chrome" if hi else "headlight", lamp, ref=NOSE, offset=0.010, rings=rg, sub=sb)
    amber = [(1.60, 0.672, 0.735), (1.535, 0.705, 0.760), (1.49, 0.716, 0.790), (1.53, 0.700, 0.803),
             (1.605, 0.648, 0.795), (1.635, 0.630, 0.765)]
    pr.poly(bm, "indicator", amber, ref=NOSE, offset=0.0135, rings=2 if hi else 1, sub=sb)
    if hi:
        # chrome reflector bowls + dark projector lens + bulb
        bowl_c = Vector((XF - 0.036, 0.450, 0.712))
        pr.poly(bm, "headlight", circle(bowl_c, 0.060, (0, 1, 0), (0, 0, 1), 20), ref=NOSE, offset=0.0122, rings=3, closed_smooth=False)
        pr.poly(bm, "headlight", circle(bowl_c, 0.039, (0, 1, 0), (0, 0, 1), 16), ref=NOSE, offset=0.0138, rings=2, closed_smooth=False)
        pr.poly(bm, "car_chrome", circle(bowl_c, 0.012, (0, 1, 0), (0, 0, 1), 10), ref=NOSE, offset=0.0150, rings=1, closed_smooth=False)
        b2 = Vector((1.705, 0.580, 0.742))
        pr.poly(bm, "headlight", circle(b2, 0.030, (0, 1, 0), (0, 0, 1), 14), ref=NOSE, offset=0.0122, rings=2, closed_smooth=False)
        # bonnet / fender shut line running back from the lamp tip to the A-pillar base, and across the nose
        pr.line(bm, "car_trim", [(1.47, 0.705, 0.808), (1.30, 0.700, 0.842), (1.10, 0.690, 0.880), (0.99, 0.680, 0.898)],
                0.005, direction=(0, -0.35, -1), offset=0.0025)
        pr.line(bm, "car_trim", [(XF - 0.024, 0.0, 0.775), (XF - 0.026, 0.20, 0.773), (XF - 0.030, 0.31, 0.768)],
                0.005, direction=(-1, 0, -0.4), offset=0.0025)
        # side repeater on the front fender
        pr.poly(bm, "indicator", circle((1.10, 0.75, 0.80), 0.016, (1, 0, 0), (0, 0, 1), 10), direction=SIDE, offset=0.004,
                rings=1, closed_smooth=False)

    # --- upper grille: full-width black slot between the lamps, two body-colour slats, centre emblem
    ug = [(XF - 0.004, -0.31, 0.668), (XF - 0.004, 0.31, 0.668), (XF - 0.016, 0.31, 0.735), (XF - 0.016, -0.31, 0.735)]
    upper = [(XF - 0.004, 0.0, 0.666), (XF - 0.006, 0.30, 0.670), (XF - 0.020, 0.315, 0.738), (XF - 0.018, 0.0, 0.742)]
    pr.poly(bm, "car_trim", upper + [(p[0], -p[1], p[2]) for p in reversed(upper[1:3])], direction=(-1, 0, -0.35),
            offset=0.003, rings=2, sub=1, mirror=False, closed_smooth=False)
    if hi:
        for zz in (0.690, 0.714):
            pr.line(bm, "car_paint", [(XF, -0.29, zz), (XF, 0.0, zz + 0.002), (XF, 0.29, zz)], 0.009,
                    direction=(-1, 0, -0.35), offset=0.006, mirror=False)
        # chrome emblem: a stylised mark on a gloss-black slot (generic, no maker logo)
        e = []
        for k in range(17):
            t = k / 16
            e.append((XF, 0.028 * math.sin(t * 2 * math.pi) * (1 - abs(t - 0.5)), 0.735 - 0.048 * t))
        pr.line(bm, "car_chrome", e, 0.012, direction=(-1, 0, -0.35), offset=0.009, mirror=False, smooth=False)

    # --- number plate on top of the bumper (Indian private plate: white, 500 x 120 mm)
    pr.poly(bm, "plate", [(XF, -0.21, 0.530), (XF, 0.21, 0.530), (XF, 0.21, 0.640), (XF, -0.21, 0.640)],
            direction=(-1, 0, 0), offset=0.010, rings=1, sub=1, mirror=False, closed_smooth=False)
    if hi:
        pr.poly(bm, "car_trim", [(XF, -0.22, 0.522), (XF, 0.22, 0.522), (XF, 0.22, 0.648), (XF, -0.22, 0.648)],
                direction=(-1, 0, 0), offset=0.006, rings=1, sub=1, mirror=False, closed_smooth=False)

    # --- lower grille: big trapezoid, narrow top under the plate, wide bottom; honeycomb mesh
    lg = LG
    if hi:   # dark backing set back inside the opening
        bk = [bm.verts.new((XF - 0.040, y * 1.03, 0.29 + (z - 0.29) * 1.03)) for y, z in lg]
        f = bm.faces.new(list(reversed(bk)))
        f.material_index = C.MI["car_interior"]
    else:
        pr.poly(bm, "car_interior", [(XF, y, z) for y, z in lg], direction=(-1, 0, 0), offset=0.003, rings=1, sub=1,
                mirror=False, closed_smooth=False)
    if hi:
        frame = [(-0.475, 0.295), (-0.29, 0.508), (-0.24, 0.521), (0.24, 0.521), (0.29, 0.508), (0.475, 0.295),
                 (0.43, 0.274), (-0.43, 0.274)]
        pr.line(bm, "car_trim", [(XF, y, z) for y, z in frame + frame[:1]], 0.012, direction=(-1, 0, 0), offset=0.006,
                mirror=False, smooth=False)
        honeycomb(bm, pr, [(y * 0.97, 0.293 + (z - 0.293) * 0.95) for y, z in lg], XF + 0.1, 0.034, 0.009)
        # bumper lower lip (slightly darker grey plastic in the photos -> black trim)
        pr.line(bm, "car_trim", [(XF - 0.03, -0.46, 0.262), (XF - 0.01, 0.0, 0.256), (XF - 0.03, 0.46, 0.262)], 0.014,
                direction=(-1, 0, 0.6), offset=0.003, mirror=False)
    # --- fog-lamp slots in the bumper corners
    fog = [(XF - 0.050, 0.545, 0.455), (1.700, 0.640, 0.462), (1.680, 0.660, 0.435), (XF - 0.060, 0.550, 0.425)]
    pr.poly(bm, "car_trim", fog, ref=NOSE, offset=0.004, rings=1, sub=sb if hi else 1)

    # --- tail: tall vertical lamps at the hatch corners (red / amber / reverse), plate, reflectors
    tl = [(-1.618, 0.530, 0.760), (-1.585, 0.700, 0.745), (-1.570, 0.712, 0.860), (-1.565, 0.698, 1.000),
          (-1.585, 0.560, 1.015), (-1.610, 0.520, 0.900)]
    pr.poly(bm, "taillight", tl, ref=TAIL, offset=0.007, rings=rg, sub=sb)
    if hi:
        pr.poly(bm, "indicator", [(-1.620, 0.535, 0.785), (-1.588, 0.700, 0.775), (-1.585, 0.703, 0.825), (-1.617, 0.535, 0.832)],
                ref=TAIL, offset=0.0095, rings=1, sub=1, closed_smooth=False)
        pr.poly(bm, "headlight", [(-1.616, 0.535, 0.840), (-1.583, 0.703, 0.833), (-1.581, 0.705, 0.868), (-1.614, 0.537, 0.873)],
                ref=TAIL, offset=0.0095, rings=1, sub=1, closed_smooth=False)
        pr.poly(bm, "taillight", [(XR, 0.40, 0.425), (XR, 0.58, 0.425), (XR, 0.58, 0.450), (XR, 0.40, 0.450)],
                direction=(1, 0, 0), offset=0.005, rings=1, sub=1, closed_smooth=False)
        pr.line(bm, "car_trim", [(XR, -0.60, 0.470), (XR, 0.0, 0.468), (XR, 0.60, 0.470)], 0.006, direction=(1, 0, 0),
                offset=0.003, mirror=False)    # tailgate / bumper split
        pr.line(bm, "car_trim", [(-1.583, 0.565, 1.030), (-1.60, 0.540, 0.880), (-1.622, 0.52, 0.700),
                                 (-1.628, 0.40, 0.488)], 0.005, ref=TAIL, offset=0.003)       # tailgate side shut line
        # black rear spoiler lip over the hatch glass
        pr.line(bm, "car_trim", [(-1.395, -0.52, 1.43), (-1.395, 0.0, 1.435), (-1.395, 0.52, 1.43)], 0.02,
                direction=(0.4, 0, -1), offset=0.006, mirror=False)
    pr.poly(bm, "plate", [(XR, 0.25, 0.555), (XR, -0.25, 0.555), (XR, -0.25, 0.675), (XR, 0.25, 0.675)],
            direction=(1, 0, 0), offset=0.008, rings=1, sub=1, mirror=False, closed_smooth=False)

    if hi:
        g = 0.005
        # door shut lines
        pr.line(bm, "car_trim", [(0.93, 0.75, 0.890), (0.90, 0.76, 0.70), (0.86, 0.76, 0.48), (0.84, 0.755, 0.28)], g,
                direction=SIDE, offset=0.0025)                                                    # front door leading edge
        pr.line(bm, "car_trim", [(-0.36, 0.757, 0.935), (-0.36, 0.76, 0.60), (-0.36, 0.755, 0.24)], g,
                direction=SIDE, offset=0.0025, smooth=False)                                       # front / rear door split
        pr.line(bm, "car_trim", [(-1.215, 0.752, 0.955), (-1.14, 0.756, 0.80), (-1.04, 0.758, 0.66),
                                 (-0.93, 0.758, 0.56), (-0.86, 0.758, 0.42), (-0.85, 0.756, 0.26)], g,
                direction=SIDE, offset=0.0025)                                                    # rear door trailing edge
        pr.line(bm, "car_trim", [(0.84, 0.75, 0.265), (0.0, 0.752, 0.252), (-0.85, 0.75, 0.255)], g,
                direction=(0, -1, 0.5), offset=0.0025)                                             # sill line
        # window frames: thin black sash below the roof rail on both doors
        # door handles (black pull type)
        for hx in (-0.20, -1.00):
            pr.poly(bm, "car_trim", [(hx + 0.075, 0.76, 0.818), (hx - 0.075, 0.76, 0.818), (hx - 0.075, 0.76, 0.846),
                                     (hx + 0.075, 0.76, 0.846)], direction=SIDE, offset=0.011, rings=1, sub=2)
        # fuel lid (car's right rear quarter)
        pr.line(bm, "car_trim", circle((-1.33, -0.75, 0.80), 0.055, (1, 0, 0), (0, 0, 1), 16) +
                [tuple(circle((-1.33, -0.75, 0.80), 0.055, (1, 0, 0), (0, 0, 1), 16)[0])], 0.004, direction=(0, 1, 0),
                offset=0.0025, mirror=False, smooth=False)
        # wipers parked at the base of the windscreen
        for wy in (0.10, -0.46):
            pr.line(bm, "car_trim", [(0.955, wy, 0.97), (0.915, wy + 0.24, 0.99), (0.89, wy + 0.44, 1.00)], 0.016,
                    direction=(0, 0, -1), offset=0.012, mirror=False, smooth=False)
        # mirrors: black housing on an arm from the sail triangle, glass facing back
        for sg in (1, -1):
            C.rounded_box(bm, (0.80, sg * 0.850, 1.005), (0.100, 0.175, 0.120), "car_trim", 0.045)
            C.rounded_box(bm, (0.84, sg * 0.770, 0.972), (0.075, 0.07, 0.045), "car_trim", 0.015)
            C.rounded_box(bm, (0.747, sg * 0.855, 1.005), (0.012, 0.150, 0.095), "car_glass", 0.004)
        # roof antenna (front of the roof, slightly to the right)
        C.rounded_box(bm, (0.02, -0.10, 1.440), (0.06, 0.03, 0.025), "car_trim", 0.008)
        v0 = (0.02, -0.10, 1.445)
        for k in range(1):
            C.rounded_box(bm, (v0[0] - 0.09, v0[1], v0[2] + 0.13), (0.012, 0.008, 0.30), "car_trim", 0.003)
    # wheels + arch liners
    for ax in (WB / 2, -WB / 2):
        for sg in (1, -1):
            wheel(bm, ax, sg * (TRACK / 2), hi)
    if hi:
        C.arch_liners(bm, dict(arch_r=0.300, axles=(WB / 2, -WB / 2), width=2 * 0.757, wheel_r=TYRE_R), 14)
        from .builder import Car
        cab = Car.__new__(Car)
        cab.s = dict(W=W - 0.03, L=L, windscreen=(XF - WS_BASE, XF - 0.40))   # seat positions hang off this
        geo = dict(zb=P["zb"], zbelt=P["zbelt"])
        cab.XF, cab.XR, cab.geo = XF, XR, geo
        cab.interior(bm)
    v = [bm.verts.new(p) for p in ((XF - 0.30, 0.62, 0.225), (XR + 0.25, 0.62, 0.225), (XR + 0.25, -0.62, 0.225), (XF - 0.30, -0.62, 0.225))]
    f = bm.faces.new(v)
    f.material_index = C.MI["car_plastic"]
    details = C.new_object(name + "_details", bm)
    ob = C.join([body, details], name)
    ob["label"] = LABEL
    ob["dims"] = [L, W, H]
    ob["colors"] = [c for c, _ in COLORS.values()]
    ob["color_names"] = list(COLORS.keys())
    ob["color_weights"] = [w for _, w in COLORS.values()]
    ob["driver"] = [-0.30, -(W / 2 - 0.42), 0.62]
    return ob
