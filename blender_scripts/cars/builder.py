"""
Generic spec-driven car builder.  A car module only provides SPEC (dimensions, side-profile curves,
glass/pillar layout, lights, grille, wheels...) — everything measured as s = metres back from the front
bumper tip, y = metres to the car's left, z = metres up.  This builds a lofted body with real wheel arches,
projected lamps / grilles / trims, alloy or steel wheels, flares, roof rails, a visible interior with a
right-hand-drive steering wheel, and a LOD1.
"""
import bpy, bmesh, math
from mathutils import Vector, Matrix
from . import common as C
from .common import pw

DIRS = {
    "F": (-1.0, 0.0, -0.05), "FS": (-0.62, -0.62, -0.48), "FT": (-0.6, -0.2, -0.75),
    "R": (1.0, 0.0, 0.0), "RS": (0.75, -0.62, -0.1), "S": (0.0, -1.0, 0.0), "T": (0.0, 0.0, -1.0),
}


def C_mat_interior():
    return C.mat("car_interior", (0.05, 0.05, 0.055), 0.85)


class Car:
    def __init__(self, spec):
        self.s = spec
        L, WB, FOH = spec["L"], spec["WB"], spec["FOH"]
        self.XF = WB / 2 + FOH
        self.XR = self.XF - L
        X = lambda pts: [(self.XF - s, v) for s, v in pts]
        self.geo = dict(
            length=L, width=spec["W"], height=spec["H"], wheel_r=spec["tyre_r"], arch_r=spec["tyre_r"] + spec.get("arch_gap", 0.035),
            axles=(WB / 2, -WB / 2),
            ztop=pw(X(spec["top"])), zb=pw(X(spec["bottom"])), zbelt=pw(X(spec["belt"])),
            zrail=pw(X(spec["rail"])), w=pw(X(spec["w"])), wr=pw(X(spec["wr"])),
            lower_round=spec.get("lower_round", 0.10), roof_round=spec.get("roof_round", 0.16),
        )

    def x(self, s):
        return self.XF - s

    def p(self, s, y, z):
        return (self.XF - s, y, z)

    def in_ranges(self, x, ranges):
        s = self.XF - x
        return any(a <= s <= b for a, b in ranges)

    # ------------------------------------------------------------------ body materials by (x, row)
    def material(self, x, row):
        S = self.s
        s = self.XF - x
        if row == 0:
            return "car_plastic"
        if row in (1, 2) and S.get("cladding"):
            return "car_plastic"
        if row in (6, 7):
            if self.in_ranges(x, S.get("black", [])):
                return "car_plastic"
            if self.in_ranges(x, S["windows"]):
                return "car_glass"
            return "car_paint"
        if row == 8:
            if self.in_ranges(x, S.get("black", [])) or (S.get("roof_black_from") and s >= S["roof_black_from"]):
                return "car_plastic"
            return "car_paint"
        if row >= 9:
            a, b = S["windscreen"]
            if a + 0.02 <= s <= b - 0.02:
                return "car_glass"
            if S.get("rear_glass") and S["rear_glass"][0] <= s <= S["rear_glass"][1]:
                return "car_glass"
            if S.get("roof_black_from") and s >= S["roof_black_from"]:
                return "car_plastic"
        return "car_paint"

    def stations(self, detail):
        S = self.s
        step = 0.05 if detail == "high" else 0.2
        keys = [0.0, 0.03, S["windscreen"][0], S["windscreen"][0] + 0.02, S["windscreen"][1] - 0.02, S["windscreen"][1], S["L"] - 0.02, S["L"]]
        for a, b in S["windows"] + S.get("black", []):
            keys += [a, b]
        if S.get("rear_glass"):
            keys += list(S["rear_glass"])
        if S.get("roof_black_from"):
            keys.append(S["roof_black_from"])
        xs = set(round(self.XF - k, 4) for k in keys)
        x = self.XR
        while x < self.XF:
            xs.add(round(x, 4))
            x += step
        xs = sorted(v for v in xs if self.XR <= v <= self.XF)
        out = [xs[0]]
        for v in xs[1:]:
            if v - out[-1] > 0.008:
                out.append(v)
        return out

    # ------------------------------------------------------------------ build
    def build(self, detail="high"):
        S = self.s
        hi = detail == "high"
        name = f"car_{S['id']}" + ("" if hi else "_lod1")
        bm = C.loft_body(self.geo, self.stations(detail), self.material)
        body = C.new_object(name + "_body", bm)
        C.subdivide_and_cut(body, self.geo, 0)
        Pj = C.Projector(body)
        bm = bmesh.new()
        bm.loops.layers.uv.verify()
        nu = 8 if hi else 3
        P = lambda pts: [self.p(*q) for q in pts]

        for d in S.get("decals", []):
            mat, pts, dk = d[0], d[1], d[2]
            opts = d[3] if len(d) > 3 else {}
            if not hi and opts.get("hi_only"):
                continue
            Pj.patch(bm, mat, P(pts), DIRS[dk], opts.get("nu", nu) if hi else 3, opts.get("nv", max(2, nu // 3)) if hi else 2,
                     opts.get("off", 0.006), mirror=opts.get("mirror", True))
        for g in S.get("grilles", []):
            self.grille(Pj, bm, g, hi)
        for dsc in S.get("discs", []):
            self.disc(Pj, bm, *dsc, segs=16 if hi else 8)
        if hi:
            for (a, b, wdt, dk) in S.get("lines", []):
                Pj.strip(bm, "car_plastic", self.p(*a), self.p(*b), wdt, DIRS[dk], 10)
            for (s, z) in S.get("handles", []):
                y = self.geo["w"](self.x(s)) + 0.01
                Pj.patch(bm, S.get("handle_mat", "car_plastic"), [self.p(s - 0.07, y, z), self.p(s + 0.07, y, z), self.p(s + 0.07, y, z + 0.028), self.p(s - 0.07, y, z + 0.028)],
                         DIRS["S"], 2, 1, 0.012)
            ms, mz = S["mirror"]
            my = self.geo["w"](self.x(ms)) + 0.06
            for sg in (1, -1):
                C.rounded_box(bm, (self.x(ms), sg * (my + 0.03), mz), (0.15, 0.14, 0.12), S.get("mirror_mat", "car_plastic"), 0.03)
                C.rounded_box(bm, (self.x(ms) + 0.04, sg * (my - 0.04), mz - 0.03), (0.08, 0.07, 0.04), "car_plastic", 0.01)
            if S.get("roof_rails"):
                a, b = S["roof_rails"]
                for sg in (1, -1):
                    yy = self.geo["wr"](self.x((a + b) / 2)) - 0.12
                    zz = max(self.geo["ztop"](self.x(a)), self.geo["ztop"](self.x(b))) + 0.045
                    C.rounded_box(bm, ((self.x(a) + self.x(b)) / 2, sg * yy, zz), (b - a, 0.04, 0.03), "car_plastic", 0.012)
                    for t in (a + 0.04, b - 0.04):
                        C.rounded_box(bm, (self.x(t), sg * yy, zz - 0.03), (0.08, 0.05, 0.05), "car_plastic", 0.01)
            if S.get("spoiler"):
                s0, ln = S["spoiler"]
                z = self.geo["ztop"](self.x(s0)) + 0.01
                C.rounded_box(bm, (self.x(s0 + ln / 2), 0, z), (ln, self.geo["wr"](self.x(s0)) * 2 - 0.05, 0.035), "car_paint", 0.015)
            # wipers
            ws = S["windscreen"][0] + 0.04
            zz = self.geo["ztop"](self.x(ws)) + 0.01
            for wy in (0.05, -0.5):
                Pj.strip(bm, "car_plastic", self.p(ws, wy, zz), self.p(ws + 0.06, wy + 0.45, zz + 0.04), 0.02, DIRS["T"], 6, 0.012, mirror=False)
            self.interior(bm)
        if S.get("flares"):
            self.flares(bm, S["flares"], 24 if hi else 8)
        segs = 22 if hi else 8
        tr, tw, rr = S["tyre_r"], S["tyre_w"], S["rim_r"]
        for ax in self.geo["axles"]:
            for sg in (1, -1):
                self.wheel(bm, ax, sg * S["track"] / 2, segs, hi)
        if hi:
            C.arch_liners(bm, self.geo, 14)
        if S.get("spare"):
            self.spare(bm, S["spare"], segs)
        # underbody
        zb = min(S["bottom"][2][1], S["bottom"][3][1]) + 0.005
        v = [bm.verts.new(q) for q in ((self.XF - 0.15, 0.62, zb), (self.XR + 0.15, 0.62, zb), (self.XR + 0.15, -0.62, zb), (self.XF - 0.15, -0.62, zb))]
        bm.faces.new(v).material_index = C.MI["car_plastic"]
        details = C.new_object(name + "_details", bm)
        ob = C.join([body, details], name)
        ob["label"] = S["label"]
        ob["dims"] = [S["L"], S["W"], S["H"]]
        ob["colors"] = [c for c, _ in S["colors"].values()]
        ob["color_names"] = list(S["colors"].keys())
        ob["color_weights"] = [w for _, w in S["colors"].values()]
        seat_s = S["seat_s"][0] - 0.07 if S.get("seat_s") else S["windscreen"][1] + 0.55
        ob["driver"] = [self.x(seat_s), -(S["W"] / 2 - 0.42), self.geo["zb"](self.x(seat_s)) + 0.42]
        return ob

    # ------------------------------------------------------------------ parts
    def grille(self, Pj, bm, g, hi):
        c = [Vector(self.p(*q)) for q in g["corners"]]   # BL, BR, TR, TL (left->right seen from front? any consistent order)
        d = DIRS[g.get("dir", "F")]
        Pj.patch(bm, g.get("base", "car_plastic"), [tuple(v) for v in c], d, 8 if hi else 3, 3 if hi else 1, 0.005, mirror=False)
        if not hi:
            return
        style, n = g.get("style", "none"), g.get("n", 7)
        bar = g.get("bar", "car_chrome")
        lerp = lambda a, b, t: a.lerp(b, t)
        if style == "vslats":
            for k in range(n):
                u0 = (k + 0.5) / n - g.get("bw", 0.18) / n / 2
                u1 = u0 + g.get("bw", 0.18) / n
                q = [lerp(c[0], c[1], u0), lerp(c[0], c[1], u1), lerp(c[3], c[2], u1), lerp(c[3], c[2], u0)]
                Pj.patch(bm, bar, [tuple(v) for v in q], d, 1, 4, 0.009, mirror=False)
        elif style == "hslats":
            for k in range(n):
                v0 = (k + 0.5) / n - g.get("bw", 0.3) / n / 2
                v1 = v0 + g.get("bw", 0.3) / n
                q = [lerp(c[0], c[3], v0), lerp(c[1], c[2], v0), lerp(c[1], c[2], v1), lerp(c[0], c[3], v1)]
                Pj.patch(bm, bar, [tuple(v) for v in q], d, 6, 1, 0.009, mirror=False)
        elif style == "mesh":  # diamond / cascade mesh: staggered small bright cells
            rows, cols = g.get("rows", 4), g.get("cols", 12)
            for j in range(rows):
                for i in range(cols):
                    if (i + j) % 2:
                        continue
                    u0, u1 = i / cols + 0.15 / cols, (i + 1) / cols - 0.15 / cols
                    v0, v1 = j / rows + 0.2 / rows, (j + 1) / rows - 0.2 / rows
                    q = [lerp(lerp(c[0], c[1], u0), lerp(c[3], c[2], u0), v0), lerp(lerp(c[0], c[1], u1), lerp(c[3], c[2], u1), v0),
                         lerp(lerp(c[0], c[1], u1), lerp(c[3], c[2], u1), v1), lerp(lerp(c[0], c[1], u0), lerp(c[3], c[2], u0), v1)]
                    Pj.patch(bm, bar, [tuple(v) for v in q], d, 1, 1, 0.008, mirror=False)
        if g.get("frame"):
            # chrome surround
            for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
                Pj.strip(bm, g["frame"], tuple(c[a]), tuple(c[b]), 0.018, d, 6, 0.010, mirror=False)

    def disc(self, Pj, bm, mat, centre, radius, dk, off=0.008, mirror=True, segs=16):
        d = Vector(DIRS[dk]).normalized()
        sides = [1, -1] if mirror else [1]
        for sg in sides:
            cc = Vector(self.p(*centre)); cc.y *= sg
            dd = Vector((d.x, d.y * sg, d.z))
            u = dd.orthogonal().normalized()
            v = dd.cross(u).normalized()
            hit = Pj.bvh.ray_cast(cc - dd * 0.6, dd, 1.5)
            if hit[0] is None:
                continue
            ctr = bm.verts.new(hit[0] + hit[1] * off)
            ring = []
            for k in range(segs):
                a = k / segs * 2 * math.pi
                p = cc + (u * math.cos(a) + v * math.sin(a)) * radius
                h = Pj.bvh.ray_cast(p - dd * 0.6, dd, 1.5)
                ring.append(bm.verts.new((h[0] + h[1] * off) if h[0] is not None else p))
            for k in range(segs):
                q = [ctr, ring[k], ring[(k + 1) % segs]]
                if sg < 0:
                    q.reverse()
                try:
                    f = bm.faces.new(q)
                    f.material_index = C.MI[mat]
                    f.smooth = True
                except ValueError:
                    pass

    def wheel(self, bm, x, y, segs, hi):
        S = self.s
        style = S.get("wheel", "cover")
        tr, tw, rr = S["tyre_r"], S["tyre_w"], S["rim_r"]
        side = 1 if y > 0 else -1
        hw = tw / 2
        if not hi:
            C.wheel(bm, x, y, tr, tw, rr, segs, style="cover", simple=True)
            return
        tyre = [(rr + 0.005, -hw + 0.005), (tr - 0.035, -hw), (tr - 0.01, -hw * 0.75), (tr, -hw * 0.3),
                (tr, hw * 0.3), (tr - 0.01, hw * 0.75), (tr - 0.035, hw), (rr + 0.005, hw - 0.005)]
        C.lathe(bm, tyre, (x, y, tr), side, segs, lambda i, s: "car_tire")
        if style in ("cover", "steel"):
            C.wheel(bm, x, y, tr, tw, rr, segs, style=style)
            return
        nsp = 5 if style == "alloy5" else 10
        segs2 = nsp * 4
        # rim barrel (dark, recessed) and spoke face
        C.lathe(bm, [(rr + 0.004, hw - 0.004), (rr, hw - 0.03), (0.04, hw - 0.06), (0.001, hw - 0.06)], (x, y, tr), side, segs2,
                lambda i, s: "car_plastic")
        face = [(rr + 0.004, hw + 0.001), (rr * 0.96, hw + 0.006), (rr * 0.82, hw - 0.002), (rr * 0.30, hw + 0.012),
                (rr * 0.18, hw + 0.02), (0.001, hw + 0.022)]
        dark = "car_plastic"
        metal = "car_hubcap" if style != "offroad" else "car_plastic"

        def fn(i, s):
            if i == 0:
                return metal
            if i in (1, 2):  # spoke band: 2 of every 4 segments are spokes
                return metal if (s % 4) in (0, 1) else dark
            return metal
        C.lathe(bm, face, (x, y, tr), side, segs2, fn)

    def flares(self, bm, fw, segs):
        r0 = self.geo["arch_r"] - 0.005
        r1 = r0 + fw
        for ax in self.geo["axles"]:
            for side in (1, -1):
                yb = self.geo["w"](ax) - 0.02
                yo = yb + 0.035
                zc = self.geo["wheel_r"] + 0.01
                inner, outer, outer_o = [], [], []
                for k in range(segs + 1):
                    a = math.radians(-8) + k / segs * math.radians(196)
                    ca, sa = math.cos(a), math.sin(a)
                    inner.append(bm.verts.new((ax + r0 * ca, side * yo, zc + r0 * sa)))
                    outer.append(bm.verts.new((ax + r1 * ca, side * yo, zc + r1 * sa)))
                    outer_o.append(bm.verts.new((ax + r1 * ca, side * yb, zc + r1 * sa)))
                for k in range(segs):
                    for q in ((inner[k], outer[k], outer[k + 1], inner[k + 1]), (outer[k], outer_o[k], outer_o[k + 1], outer[k + 1])):
                        q = q if side < 0 else tuple(reversed(q))
                        f = bm.faces.new(q)
                        f.material_index = C.MI["car_plastic"]
                        f.smooth = True

    def spare(self, bm, sp, segs):
        tmp = bmesh.new()
        tmp.loops.layers.uv.verify()
        tr, tw = self.s["tyre_r"], self.s["tyre_w"]
        C.wheel(tmp, 0, 0, tr, tw, self.s["rim_r"], segs, style="cover")
        # tyre carcass
        hw = tw / 2
        C.lathe(tmp, [(self.s["rim_r"], -hw), (tr - 0.03, -hw), (tr, -hw * 0.3), (tr, hw * 0.3), (tr - 0.03, hw), (self.s["rim_r"], hw)],
                (0, 0, tr), 1, segs, lambda i, s: "car_tire")
        # rotate so the wheel faces backwards (-X) and sits on the tailgate
        bmesh.ops.translate(tmp, verts=tmp.verts, vec=(0, 0, -tr))
        bmesh.ops.rotate(tmp, verts=tmp.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, "Z"))
        bmesh.ops.translate(tmp, verts=tmp.verts, vec=(self.XR - hw - 0.02, 0, sp["z"]))
        mats = {}
        vm = {v: bm.verts.new(v.co) for v in tmp.verts}
        for f in tmp.faces:
            nf = bm.faces.new([vm[v] for v in f.verts])
            nf.material_index = f.material_index
            nf.smooth = True
        tmp.free()

    def interior(self, bm):
        S = self.s
        W = S["W"]
        ws_top = S["windscreen"][1]
        zfloor = self.geo["zb"](self.x(ws_top + 0.5)) + 0.12
        belt = self.geo["zbelt"](self.x(ws_top + 0.5))
        mat = "car_interior"
        # dashboard
        ds = S["windscreen"][0] + 0.18
        C.rounded_box(bm, (self.x(ds + 0.22), 0, belt - 0.08), (0.42, W - 0.30, 0.22), mat, 0.04)
        # steering wheel (right-hand drive) + column
        sy = -(W / 2 - 0.42)
        sx = self.x(ds + 0.48)
        sz = belt + 0.02
        segs = 14
        ring_o, ring_i = [], []
        tilt = math.radians(25)
        for k in range(segs):
            a = k / segs * 2 * math.pi
            for (rad, lst) in ((0.185, ring_o), (0.155, ring_i)):
                yy = math.cos(a) * rad
                zz = math.sin(a) * rad
                lst.append(bm.verts.new((sx + zz * math.sin(tilt), sy + yy, sz + zz * math.cos(tilt))))
        for k in range(segs):
            f = bm.faces.new((ring_o[k], ring_o[(k + 1) % segs], ring_i[(k + 1) % segs], ring_i[k]))
            f.material_index = C.MI[mat]
        C.rounded_box(bm, (sx + 0.12, sy, sz - 0.05), (0.25, 0.05, 0.05), mat, 0.01)
        # seats: two fronts + rear bench (+ third row for long SUVs)
        if S.get("seat_s"):          # explicit seat positions (front, rear) for cabins that don't follow the default
            fs, rs = S["seat_s"]
            rows = [(fs, [sy, -sy]), (rs, [0])]
        else:
            rows = [(ws_top + 0.62, [sy, -sy]), (ws_top + 1.45, [0])]
            if S["L"] > 4.4:
                rows.append((ws_top + 2.2, [0]))
        for (ss, ys) in rows:
            for yy in ys:
                wdt = 0.52 if yy != 0 else W - 0.42
                C.rounded_box(bm, (self.x(ss), yy, zfloor + 0.22), (0.5, wdt, 0.14), mat, 0.04)
                C.rounded_box(bm, (self.x(ss + 0.26), yy, zfloor + 0.55), (0.12, wdt, 0.62), mat, 0.05)
                if yy != 0 or True:
                    C.rounded_box(bm, (self.x(ss + 0.28), yy if yy else 0.3, zfloor + 0.95), (0.1, 0.24, 0.18), mat, 0.04)
        # rear parcel shelf / boot cover
        shelf = S.get("shelf_s", S["L"] - 0.35)
        C.rounded_box(bm, (self.x(shelf), 0, belt - 0.02), (0.3, W - 0.3, 0.03), mat, 0.01)
