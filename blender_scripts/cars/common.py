"""
Shared car-modelling toolkit (Blender).  Each car module describes its body with a few profile curves;
this file turns them into a lofted, boolean-cut, detailed mesh.

Conventions: +X forward, +Y = car's left, Z up, origin = centre of wheelbase on the ground.
Shared material names (the game styles these by name):
  car_paint car_glass car_plastic car_tire car_hubcap car_chrome headlight taillight indicator plate
"""
import bpy, bmesh, math
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree


# ----------------------------------------------------------------------------- materials
def mat(name, color, rough=0.5, metal=0.0, emit=None, alpha=1.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    m.diffuse_color = (*color, 1)
    return m


def materials():
    return {
        "car_paint": mat("car_paint", (0.8, 0.8, 0.8), 0.3, 0.4),
        "car_glass": mat("car_glass", (0.02, 0.025, 0.03), 0.05, 0.2),
        "car_plastic": mat("car_plastic", (0.025, 0.025, 0.027), 0.7),
        "car_tire": mat("car_tire", (0.02, 0.02, 0.02), 0.9),
        "car_hubcap": mat("car_hubcap", (0.62, 0.63, 0.65), 0.35, 0.6),
        "car_chrome": mat("car_chrome", (0.85, 0.85, 0.87), 0.12, 1.0),
        "headlight": mat("headlight", (0.85, 0.87, 0.9), 0.08, 0.6, emit=(1, 0.95, 0.85)),
        "taillight": mat("taillight", (0.45, 0.02, 0.02), 0.15, emit=(1, 0.05, 0.02)),
        "indicator": mat("indicator", (0.85, 0.45, 0.05), 0.15, emit=(1, 0.5, 0.05)),
        "plate": mat("plate", (0.92, 0.92, 0.9), 0.5),
        "car_interior": mat("car_interior", (0.05, 0.05, 0.055), 0.85),
        "car_trim": mat("car_trim", (0.012, 0.012, 0.014), 0.18),   # glossy black (grilles, pillars)
    }


MAT_ORDER = ["car_paint", "car_glass", "car_plastic", "car_tire", "car_hubcap", "car_chrome", "headlight",
             "taillight", "indicator", "plate", "car_interior", "car_trim"]
MI = {n: i for i, n in enumerate(MAT_ORDER)}


def new_object(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    M = materials()
    for n in MAT_ORDER:
        me.materials.append(M[n])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------- curves
def pw(points):
    """Piecewise-linear function through (x, value) points (any x order)."""
    pts = sorted(points)

    def f(x):
        if x <= pts[0][0]:
            return pts[0][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x <= x1:
                t = (x - x0) / (x1 - x0)
                t = t * t * (3 - 2 * t) * 0.35 + t * 0.65  # slight easing = softer transitions
                return y0 + (y1 - y0) * t
        return pts[-1][1]
    return f


# ----------------------------------------------------------------------------- lofted body
def section(spec, x):
    """Half cross-section (y >= 0) from bottom centre round to top centre. 13 points."""
    zb, ztop, w = spec["zb"](x), spec["ztop"](x), spec["w"](x)
    zrail = min(spec["zrail"](x), ztop - 0.07)
    zbelt = min(spec["zbelt"](x), zrail - 0.025)
    wr = min(spec["wr"](x), w - 0.04)
    zlow = min(zb + 0.16, zbelt - 0.08)
    return [
        (0.0, zb),
        (w - 0.10, zb),
        (w - 0.03, zb + 0.035),
        (w - 0.002, zlow),
        (w + 0.006, (zlow + zbelt) / 2),
        (w - 0.006, zbelt - 0.03),
        (w - 0.035, zbelt),
        ((w - 0.035 + wr) / 2 + 0.006, (zbelt + zrail) / 2),
        (wr, zrail),
        (wr - 0.045, zrail + (ztop - zrail) * 0.62),
        (wr - 0.16, ztop - 0.006),
        (wr * 0.45, ztop),
        (0.0, ztop),
    ]


def loft_body(spec, stations, material_fn):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    rings = []
    for x in stations:
        half = section(spec, x)
        M = len(half)
        left = [(x, y, z) for (y, z) in half]                       # y >= 0
        right = [(x, -y, z) for (y, z) in reversed(half[1:-1])]     # mirrored, skip centres
        ring = [bm.verts.new(p) for p in left + right]
        rings.append(ring)
    n = len(rings[0])
    M = len(section(spec, stations[0]))
    for i in range(len(stations) - 1):
        xm = (stations[i] + stations[i + 1]) / 2
        a, b = rings[i], rings[i + 1]
        for k in range(n):
            k2 = (k + 1) % n
            f = bm.faces.new((a[k], a[k2], b[k2], b[k]))
            # row index on the half section (0..M-2), symmetric for the right side
            row = k if k < M - 1 else (n - 1 - k)
            f.material_index = MI[material_fn(xm, row)]
            f.smooth = True
    # end caps
    for ring, rev in ((rings[0], False), (rings[-1], True)):
        f = bm.faces.new(list(reversed(ring)) if rev else ring)
        f.material_index = MI["car_paint"]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return bm


def subdivide_and_cut(ob, spec, level):
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    if level > 0:
        m = ob.modifiers.new("sub", "SUBSURF")
        m.levels = level
        m.render_levels = level
        bpy.ops.object.modifier_apply(modifier="sub")
    # wheel arches: boolean-subtract cylinders
    r = spec["arch_r"]
    for ax in spec["axles"]:
        for side in (1, -1):
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=0.6,
                                                location=(ax, side * (spec["width"] / 2 + 0.05), spec["wheel_r"] + 0.01),
                                                rotation=(math.pi / 2, 0, 0))
            cutter = bpy.context.active_object
            bpy.context.view_layer.objects.active = ob
            mod = ob.modifiers.new("arch", "BOOLEAN")
            mod.operation = "DIFFERENCE"
            mod.solver = "EXACT"
            mod.object = cutter
            bpy.ops.object.modifier_apply(modifier="arch")
            bpy.data.objects.remove(cutter, do_unlink=True)


# ----------------------------------------------------------------------------- lathe (wheels)
def lathe(bm, profile, centre, side, segs, mat_fn):
    """Revolve (radius, axial) profile about the Y axis. side=+1 faces +Y (car's left)."""
    cx, cy, cz = centre
    rings = []
    for (r, a) in profile:
        ring = []
        for s in range(segs):
            t = s / segs * 2 * math.pi
            ring.append(bm.verts.new((cx + r * math.cos(t), cy + side * a, cz + r * math.sin(t))))
        rings.append(ring)
    for i in range(len(profile) - 1):
        for s in range(segs):
            s2 = (s + 1) % segs
            q = (rings[i][s], rings[i][s2], rings[i + 1][s2], rings[i + 1][s])
            if side < 0:
                q = tuple(reversed(q))
            f = bm.faces.new(q)
            f.material_index = MI[mat_fn(i, s)]
            f.smooth = True


def wheel(bm, x, y_side, r_tyre, width, rim_r, segs, style="cover", simple=False):
    side = 1 if y_side > 0 else -1
    cy = y_side
    hw = width / 2
    tyre = [(rim_r + 0.005, -hw + 0.005), (r_tyre - 0.03, -hw), (r_tyre - 0.008, -hw * 0.72), (r_tyre, -hw * 0.3),
            (r_tyre, hw * 0.3), (r_tyre - 0.008, hw * 0.72), (r_tyre - 0.03, hw), (rim_r + 0.005, hw - 0.005)]
    if simple:  # distant LOD: tread + flat cover only
        tyre = [(rim_r, -hw), (r_tyre, -hw * 0.8), (r_tyre, hw * 0.8), (rim_r, hw)]
        lathe(bm, tyre, (x, cy, r_tyre), side, segs, lambda i, s: "car_tire")
        lathe(bm, [(rim_r, hw), (0.001, hw + 0.02)], (x, cy, r_tyre), side, segs, lambda i, s: "car_hubcap")
        return
    lathe(bm, tyre, (x, cy, r_tyre), side, segs, lambda i, s: "car_tire")
    # outer face: steel rim lip + wheel cover with vent slots
    face = [(rim_r + 0.005, hw - 0.005), (rim_r, hw + 0.002), (rim_r * 0.93, hw + 0.012), (rim_r * 0.72, hw + 0.018),
            (rim_r * 0.45, hw + 0.016), (rim_r * 0.28, hw + 0.022), (rim_r * 0.12, hw + 0.026), (0.001, hw + 0.027)]

    def cover(i, s):
        if style == "steel":
            return "car_plastic" if i < 6 else "car_hubcap"
        if i == 3 and s % 3 == 0:
            return "car_plastic"  # vent slots
        if i == 0:
            return "car_plastic"
        return "car_hubcap"
    lathe(bm, face, (x, cy, r_tyre), side, segs, cover)
    # inner face (dark) so the wheel is closed
    inner = [(0.001, -hw - 0.005), (rim_r + 0.005, -hw + 0.005)]
    lathe(bm, inner, (x, cy, r_tyre), side, segs, lambda i, s: "car_plastic")


def arch_liners(bm, spec, segs):
    r = spec["arch_r"] - 0.004
    for ax in spec["axles"]:
        for side in (1, -1):
            y_out = spec["width"] / 2 - 0.01
            prof = [(r, 0.42), (r, y_out)]
            rings = []
            for (rr, a) in prof:
                ring = []
                for s in range(segs + 1):
                    t = s / segs * math.pi  # upper half only
                    ring.append(bm.verts.new((ax + rr * math.cos(t), side * a, spec["wheel_r"] + 0.01 + rr * math.sin(t))))
                rings.append(ring)
            for s in range(segs):
                q = (rings[0][s], rings[0][s + 1], rings[1][s + 1], rings[1][s])
                if side > 0:
                    q = tuple(reversed(q))
                f = bm.faces.new(q)
                f.material_index = MI["car_plastic"]


# ----------------------------------------------------------------------------- decals projected onto the body
class Projector:
    def __init__(self, ob):
        dg = bpy.context.evaluated_depsgraph_get()
        self.bvh = BVHTree.FromObject(ob, dg)

    def patch(self, bm, material, corners, direction, nu=6, nv=3, offset=0.004, mirror=True, inset=None):
        """Bilinear patch through 4 approximate surface points (ordered round the outline),
        ray-cast onto the body along `direction`, lifted `offset` along the surface normal."""
        d = Vector(direction).normalized()
        sides = [1, -1] if mirror else [1]
        for sg in sides:
            c = [Vector((p[0], p[1] * sg, p[2])) for p in corners]
            dd = Vector((d.x, d.y * sg, d.z))
            grid = []
            for j in range(nv + 1):
                row = []
                for i in range(nu + 1):
                    u, v = i / nu, j / nv
                    p = c[0].lerp(c[1], u).lerp(c[3].lerp(c[2], u), v)
                    hit = self.bvh.ray_cast(p - dd * 0.6, dd, 1.5)
                    if hit[0] is None:
                        row.append(None)
                        continue
                    n = hit[1]
                    row.append(bm.verts.new(hit[0] + n * offset))
                grid.append(row)
            for j in range(nv):
                for i in range(nu):
                    q = [grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]]
                    if any(v is None for v in q):
                        continue
                    if sg < 0:
                        q.reverse()
                    try:
                        f = bm.faces.new(q)
                    except ValueError:
                        continue
                    f.material_index = MI[material]
                    f.smooth = True
        return bm

    def strip(self, bm, material, p0, p1, width, direction, n=8, offset=0.003, mirror=True):
        """Thin line (door gap / moulding) between two approximate surface points."""
        a, b = Vector(p0), Vector(p1)
        t = (b - a).normalized()
        d = Vector(direction).normalized()
        side = t.cross(d).normalized() * (width / 2)
        corners = [a - side, b - side, b + side, a + side]
        return self.patch(bm, material, corners, direction, nu=n, nv=1, offset=offset, mirror=mirror)


def rounded_box(bm, centre, size, material, bevel=0.02):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Translation(Vector(centre)) @ Matrix.Diagonal((*size, 1)))
    bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel, segments=2, affect="EDGES", profile=0.5)
    vmap = {}
    for v in tmp.verts:
        vmap[v] = bm.verts.new(v.co)
    for f in tmp.faces:
        nf = bm.faces.new([vmap[v] for v in f.verts])
        nf.material_index = MI[material]
        nf.smooth = True
    tmp.free()


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = name
    ob.data.name = name
    # remove unused material slots' faces? keep slots consistent; drop empty trailing nothing
    bpy.ops.object.shade_auto_smooth(angle=math.radians(40))
    for mod in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return ob
