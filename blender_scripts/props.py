"""
Street props modelled procedurally in Blender: 3 tree species, street lamp, traffic signal, car, bench.
Usage: Blender --background --python props.py -- <game_dir>
Writes blender/props.blend and web/assets/props.glb (one root object per prop, origin at ground).
"""
import bpy, bmesh, sys, os, math, random
from mathutils import Vector, Matrix, Euler

GAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Documents/Game")
TEX = os.path.join(GAME, "web", "assets", "tex")
R = random.Random(7)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)


def mat(name, color=(0.5, 0.5, 0.5), rough=0.6, metal=0.0, emit=None, tex=None, alpha=False):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 2.0
    if tex:
        img = bpy.data.images.load(os.path.join(TEX, tex), check_existing=True)
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if alpha:
            nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    return m


def new_obj(name, bm, mats):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def cyl(bm, p0, p1, r0, r1, seg, mi, cap=True, uvscale=1.0):
    """Tapered cylinder between two points with UVs (u around, v along)."""
    p0, p1 = Vector(p0), Vector(p1)
    axis = (p1 - p0)
    L = axis.length
    z = axis.normalized()
    x = z.orthogonal().normalized()
    y = z.cross(x)
    uvl = bm.loops.layers.uv.verify()
    ring0, ring1 = [], []
    for k in range(seg + 1):
        a = k / seg * 2 * math.pi
        d = x * math.cos(a) + y * math.sin(a)
        ring0.append(bm.verts.new(p0 + d * r0))
        ring1.append(bm.verts.new(p1 + d * r1))
    for k in range(seg):
        f = bm.faces.new((ring0[k], ring0[k + 1], ring1[k + 1], ring1[k]))
        f.material_index = mi
        f.smooth = True
        for lp, (u, v) in zip(f.loops, ((k / seg, 0), ((k + 1) / seg, 0), ((k + 1) / seg, L * uvscale), (k / seg, L * uvscale))):
            lp[uvl].uv = (u * uvscale * 2, v)
    if cap:
        f = bm.faces.new(list(reversed(ring1[:-1])) if False else ring1[:-1])
        f.material_index = mi
    return ring1


def box(bm, c, s, mi, rot=None):
    m = Matrix.Translation(Vector(c))
    if rot:
        m = m @ Euler(rot).to_matrix().to_4x4()
    m = m @ Matrix.Diagonal((*s, 1))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mi
    uvl = bm.loops.layers.uv.verify()
    for v in ret["verts"]:
        for f in v.link_faces:
            n = f.normal
            for lp in f.loops:
                co = lp.vert.co
                if abs(n.z) > 0.5:
                    lp[uvl].uv = (co.x, co.y)
                elif abs(n.x) > 0.5:
                    lp[uvl].uv = (co.y, co.z)
                else:
                    lp[uvl].uv = (co.x, co.z)


# --------------------------------------------------------------------------- trees
M_BARK = mat("bark", (0.25, 0.2, 0.16), 0.95, tex="bark_albedo.jpg")


def leaf_card(bm, center, size, normal_dir, mi):
    """Two crossed quads at random orientation; custom normals point away from crown centre."""
    uvl = bm.loops.layers.uv.verify()
    rot = Euler((R.uniform(0, math.pi), R.uniform(0, math.pi), R.uniform(0, math.pi))).to_matrix()
    faces = []
    for k in range(2):
        ax = rot @ (Vector((1, 0, 0)) if k == 0 else Vector((0, 1, 0)))
        ay = rot @ Vector((0, 0, 1))
        c = Vector(center)
        h = size / 2
        vs = [bm.verts.new(c - ax * h - ay * h), bm.verts.new(c + ax * h - ay * h),
              bm.verts.new(c + ax * h + ay * h), bm.verts.new(c - ax * h + ay * h)]
        f = bm.faces.new(vs)
        f.material_index = mi
        f.smooth = True
        for lp, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            lp[uvl].uv = uv
        faces.append(f)
    return faces


def deciduous(name, leaf_tex, height, crown_r, n_cards, seed):
    R.seed(seed)
    bm = bmesh.new()
    trunk_h = height * 0.42
    lean = Vector((R.uniform(-0.2, 0.2), R.uniform(-0.2, 0.2), 0))
    cyl(bm, (0, 0, -0.2), Vector((0, 0, trunk_h)) + lean, 0.24, 0.16, 10, 0, uvscale=0.5)
    top = Vector((0, 0, trunk_h)) + lean
    crown_c = Vector((0, 0, trunk_h + crown_r * 0.85)) + lean
    # main branches
    for k in range(5):
        a = k / 5 * 2 * math.pi + R.uniform(-0.3, 0.3)
        tip = crown_c + Vector((math.cos(a) * crown_r * 0.7, math.sin(a) * crown_r * 0.7, R.uniform(-0.6, 1.4)))
        cyl(bm, top, tip, 0.12, 0.04, 6, 0, uvscale=0.5)
    cyl(bm, top, crown_c + Vector((0, 0, crown_r * 0.8)), 0.12, 0.04, 6, 0, uvscale=0.5)
    card_faces = []
    for _ in range(n_cards):
        # sample point in a squashed ellipsoid, biased to the outer shell
        while True:
            p = Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(-1, 1)))
            if p.length < 1:
                break
        p = p.normalized() * (p.length ** 0.35)
        pos = crown_c + Vector((p.x * crown_r, p.y * crown_r, p.z * crown_r * 0.8))
        card_faces += leaf_card(bm, pos, R.uniform(1.6, 2.4), None, 1)
    ob = new_obj(name, bm, [M_BARK, mat(leaf_tex, (0.2, 0.3, 0.1), 0.8, tex=f"{leaf_tex}_albedo.png", alpha=True)])
    set_crown_normals(ob, crown_c, 1)
    return ob


def conifer(name, height, seed):
    R.seed(seed)
    bm = bmesh.new()
    cyl(bm, (0, 0, -0.2), (0, 0, height), 0.22, 0.03, 8, 0, uvscale=0.5)
    layers = 9
    for l in range(layers):
        t = l / (layers - 1)
        z = height * (0.22 + 0.75 * t)
        rad = (1 - t) * height * 0.24 + 0.4
        n = int(10 * (1 - t) + 4)
        for k in range(n):
            a = k / n * 2 * math.pi + R.uniform(0, 0.4)
            pos = Vector((math.cos(a) * rad * 0.55, math.sin(a) * rad * 0.55, z - rad * 0.15))
            leaf_card(bm, pos, rad * 1.1 + 0.6, None, 1)
    ob = new_obj(name, bm, [M_BARK, mat("leaves_pine", (0.1, 0.2, 0.09), 0.85, tex="leaves_pine_albedo.png", alpha=True)])
    set_crown_normals(ob, Vector((0, 0, height * 0.45)), 1, vertical_axis=True)
    return ob


def set_crown_normals(ob, centre, leaf_mi, vertical_axis=False):
    me = ob.data
    normals = []
    for lp in me.loops:
        normals.append(None)
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if p.material_index == leaf_mi:
                d = co - centre
                if vertical_axis:
                    d = Vector((d.x, d.y, d.z * 0.3 + 0.6))
                n = d.normalized() if d.length > 1e-4 else Vector((0, 0, 1))
                n = (n + Vector((0, 0, 0.35))).normalized()
            else:
                n = None
            normals[li] = n
    # keep auto normals for bark
    me.shade_smooth()
    auto = [tuple(cn.vector) for cn in me.corner_normals]
    final = [tuple(n) if n is not None else auto[i] for i, n in enumerate(normals)]
    me.normals_split_custom_set(final)


def palm(name, height, seed):
    """Coconut palm: slender curved ringed trunk + crown of arching fronds + coconut cluster."""
    R.seed(seed)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    lean = Vector((R.uniform(-1, 1), R.uniform(-1, 1), 0)).normalized() * R.uniform(0.6, 1.6)
    n = 8
    prev = Vector((0, 0, -0.2))
    for k in range(1, n + 1):
        t = k / n
        p = Vector((0, 0, height * t)) + lean * (t ** 1.7)
        cyl(bm, prev, p, 0.19 - 0.06 * (k - 1) / n, 0.19 - 0.06 * k / n, 8, 0, cap=(k == n), uvscale=0.5)
        prev = p
    top = prev
    fm = 1
    for k in range(16):
        a = k / 16 * 2 * math.pi + R.uniform(-0.15, 0.15)
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        L = R.uniform(3.2, 4.2)
        lift = R.uniform(0.5, 1.1)
        segs = 6
        pts = []
        for j in range(segs + 1):
            t = j / segs
            pts.append(top + d * (L * t) + Vector((0, 0, lift * math.sin(t * math.pi * 0.7) - 1.6 * t * t)))
        verts = []
        for j, p in enumerate(pts):
            wdt = 0.55 * math.sin(math.pi * min(1, j / segs * 0.95 + 0.05))
            verts.append((bm.verts.new(p - side * wdt), bm.verts.new(p + side * wdt)))
        for j in range(segs):
            f = bm.faces.new((verts[j][0], verts[j + 1][0], verts[j + 1][1], verts[j][1]))
            f.material_index = fm
            f.smooth = True
            for lp, uv in zip(f.loops, ((j / segs, 0), ((j + 1) / segs, 0), ((j + 1) / segs, 1), (j / segs, 1))):
                lp[uvl].uv = uv
    for k in range(6):  # coconuts
        a = k / 6 * 2 * math.pi
        c = top + Vector((math.cos(a) * 0.22, math.sin(a) * 0.22, -0.25))
        box(bm, tuple(c), (0.22, 0.22, 0.24), 2)
    ob = new_obj(name, bm, [mat("palm_trunk", (0.42, 0.36, 0.28), 0.9, tex="bark_albedo.jpg"),
                            mat("leaves_palm", (0.2, 0.34, 0.1), 0.8, tex="leaves_palm_albedo.png", alpha=True),
                            mat("coconut", (0.35, 0.40, 0.12), 0.7)])
    set_crown_normals(ob, top, 1)
    return ob


# --------------------------------------------------------------------------- street furniture
M_POLE = mat("metal_dark", (0.12, 0.13, 0.14), 0.45, 0.85)
M_GLOW = mat("lamp_glow", (1.0, 0.92, 0.75), 0.3, emit=(1.0, 0.85, 0.6))
M_RED = mat("signal_red", (0.6, 0.05, 0.03), 0.2, emit=(1, 0.1, 0.05))
M_YEL = mat("signal_yellow", (0.6, 0.45, 0.05), 0.2, emit=(1, 0.7, 0.1))
M_GRN = mat("signal_green", (0.05, 0.5, 0.25), 0.2, emit=(0.1, 1, 0.5))
M_HOUSING = mat("signal_housing", (0.05, 0.05, 0.05), 0.5, 0.3)
M_WOOD = mat("wood", (0.38, 0.24, 0.13), 0.7)


def streetlamp():
    bm = bmesh.new()
    cyl(bm, (0, 0, 0), (0, 0, 0.6), 0.16, 0.13, 10, 0)
    cyl(bm, (0, 0, 0.6), (0, 0, 8.0), 0.09, 0.065, 10, 0)
    # curved arm toward +X (road side)
    pts = [Vector((0, 0, 7.6)), Vector((0.5, 0, 8.25)), Vector((1.2, 0, 8.45)), Vector((2.0, 0, 8.45))]
    for a, b in zip(pts, pts[1:]):
        cyl(bm, a, b, 0.055, 0.05, 8, 0)
    box(bm, (2.05, 0, 8.35), (0.75, 0.32, 0.14), 0)
    box(bm, (2.05, 0, 8.27), (0.62, 0.24, 0.02), 1)
    return new_obj("streetlamp", bm, [M_POLE, M_GLOW])


def traffic_light():
    bm = bmesh.new()
    cyl(bm, (0, 0, 0), (0, 0, 6.2), 0.12, 0.1, 10, 0)
    cyl(bm, (0, 0, 5.9), (0, 6.0, 5.9), 0.07, 0.05, 8, 0)
    for (px, py, pz) in ((0, 5.8, 5.1), (0, 2.8, 5.1), (-0.25, 0, 2.6)):
        box(bm, (px, py, pz), (0.36, 0.34, 1.05), 1)
        for k, mi in enumerate((2, 3, 4)):
            cz = pz + 0.33 - k * 0.33
            box(bm, (px - 0.19, py, cz), (0.02, 0.2, 0.2), mi)
            box(bm, (px - 0.27, py, cz + 0.12), (0.16, 0.26, 0.03), 1)
    cyl(bm, (0, 2.8, 5.9), (0, 2.8, 5.65), 0.03, 0.03, 6, 0)
    cyl(bm, (0, 5.8, 5.9), (0, 5.8, 5.65), 0.03, 0.03, 6, 0)
    # street name sign
    box(bm, (0, 1.2, 6.05), (0.02, 1.6, 0.3), 5)
    return new_obj("traffic_light", bm, [M_POLE, M_HOUSING, M_RED, M_YEL, M_GRN,
                                          mat("sign_green", (0.02, 0.3, 0.12), 0.4)])


def bench():
    bm = bmesh.new()
    for k in range(4):
        box(bm, (0, -0.2 + k * 0.13, 0.45), (1.8, 0.1, 0.035), 1)
    for k in range(3):
        box(bm, (0, 0.3, 0.6 + k * 0.13), (1.8, 0.03, 0.09), 1, rot=(math.radians(-12), 0, 0))
    for x in (-0.75, 0.75):
        box(bm, (x, 0.0, 0.22), (0.06, 0.6, 0.44), 0)
        box(bm, (x, 0.33, 0.62), (0.06, 0.04, 0.5), 0)
    return new_obj("bench", bm, [M_POLE, M_WOOD])


def epole():
    """Tamil Nadu concrete electric pole: tapered square post, steel cross-arm, porcelain insulators."""
    bm = bmesh.new()
    for k in range(8):
        z0, z1 = k * 1.15, (k + 1) * 1.15
        s0, s1 = 0.22 - 0.012 * k, 0.22 - 0.012 * (k + 1)
        box(bm, (0, 0, (z0 + z1) / 2), (s0, s0 * 0.8, z1 - z0), 0)
    box(bm, (0, 0, 8.3), (0.08, 1.6, 0.08), 1)                    # cross-arm
    for y in (-0.7, 0.0, 0.7):
        cyl(bm, (0, y, 8.34 if y else 8.95), (0, y, 8.5 if y else 9.1), 0.05, 0.035, 8, 2)
    cyl(bm, (0, 0, 9.0), (0, 0, 9.25), 0.03, 0.02, 6, 1)
    box(bm, (0.13, 0, 2.6), (0.04, 0.18, 0.28), 3)                # little meter / notice board
    return new_obj("epole", bm, [mat("pole_concrete", (0.62, 0.61, 0.58), 0.9), M_POLE,
                                 mat("insulator", (0.85, 0.85, 0.82), 0.25), mat("pole_board", (0.85, 0.75, 0.1), 0.6)])


def scooter(name, body_rgb):
    """Activa-style scooter on its side stand (length ~1.8 m)."""
    bm = bmesh.new()
    for x in (0.62, -0.58):
        cyl(bm, (x, -0.05, 0.25), (x, 0.05, 0.25), 0.25, 0.25, 14, 2, cap=True)
        cyl(bm, (x, 0.05, 0.25), (x, -0.05, 0.25), 0.25, 0.25, 14, 2, cap=True)
        cyl(bm, (x, 0.055, 0.25), (x, 0.06, 0.25), 0.13, 0.12, 12, 3, cap=True)
    box(bm, (-0.25, 0, 0.42), (0.75, 0.34, 0.32), 0)                # rear body / engine cover
    box(bm, (-0.25, 0, 0.66), (0.62, 0.28, 0.12), 1)                # seat
    box(bm, (0.15, 0, 0.30), (0.45, 0.30, 0.08), 1)                 # floorboard
    box(bm, (0.48, 0, 0.62), (0.16, 0.36, 0.72), 0, rot=(0, math.radians(-14), 0))   # front apron
    cyl(bm, (0.56, 0, 0.9), (0.62, 0, 1.08), 0.03, 0.03, 6, 3)
    box(bm, (0.62, 0, 1.1), (0.08, 0.62, 0.05), 1)                  # handlebar
    box(bm, (0.68, 0, 1.02), (0.08, 0.18, 0.1), 4)                  # headlamp
    box(bm, (-0.62, 0, 0.55), (0.06, 0.2, 0.06), 5)                 # tail lamp
    ob = new_obj(name, bm, [mat(name + "_body", body_rgb, 0.3, 0.3), mat("scooter_seat", (0.04, 0.04, 0.04), 0.7),
                            mat("car_tire", (0.03, 0.03, 0.03), 0.9), mat("car_chrome", (0.8, 0.8, 0.82), 0.15, 1.0),
                            mat("headlight", (0.95, 0.95, 0.9), 0.1, emit=(1, .95, .85)), mat("taillight", (0.55, 0.02, 0.02), 0.2, emit=(1, .05, .02))])
    ob.rotation_euler = (math.radians(6), 0, 0)   # leaning on the side stand
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.transform_apply(rotation=True)
    ob.select_set(False)
    return ob


def billboard_prop(name, tex_name):
    bm = bmesh.new()
    for y in (-2.2, 2.2):
        box(bm, (0, y, 3.0), (0.25, 0.25, 6.0), 0)
    box(bm, (0, 0, 7.3), (0.18, 6.4, 3.2), 0)                       # frame
    uvl = bm.loops.layers.uv.verify()
    vs = [bm.verts.new(p) for p in ((-0.1, 3.05, 5.85), (-0.1, -3.05, 5.85), (-0.1, -3.05, 8.75), (-0.1, 3.05, 8.75))]
    f = bm.faces.new(vs)
    f.material_index = 1
    for lp, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        lp[uvl].uv = uv
    return new_obj(name, bm, [M_POLE, mat(tex_name, (0.8, 0.8, 0.8), 0.5, tex=tex_name + "_albedo.jpg")])


# --------------------------------------------------------------------------- car
M_PAINT = mat("car_paint", (0.6, 0.6, 0.62), 0.25, 0.6)
M_GLASS = mat("car_glass", (0.03, 0.035, 0.04), 0.05, 0.3)
M_TIRE = mat("car_tire", (0.03, 0.03, 0.03), 0.9)
M_CHROME = mat("car_chrome", (0.8, 0.8, 0.82), 0.15, 1.0)
M_PLASTIC = mat("car_plastic", (0.05, 0.05, 0.055), 0.6)
M_HEAD = mat("headlight", (0.95, 0.95, 0.9), 0.1, emit=(1, 0.95, 0.85))
M_TAIL = mat("taillight", (0.55, 0.02, 0.02), 0.2, emit=(1, 0.05, 0.02))


def prism(bm, profile, y0, y1, mi_side, mi_cap):
    """Extrude an XZ profile (CCW seen from +Y) between y0..y1."""
    uvl = bm.loops.layers.uv.verify()
    a = [bm.verts.new((x, y0, z)) for x, z in profile]
    b = [bm.verts.new((x, y1, z)) for x, z in profile]
    n = len(profile)
    fa = bm.faces.new(a)
    fa.material_index = mi_cap
    fb = bm.faces.new(list(reversed(b)))
    fb.material_index = mi_cap
    for k in range(n):
        f = bm.faces.new((a[(k + 1) % n], a[k], b[k], b[(k + 1) % n]))
        f.material_index = mi_side
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        for lp in f.loops:
            lp[uvl].uv = (lp.vert.co.x, lp.vert.co.z)


def car():
    bm = bmesh.new()
    lower = [(-2.28, 0.32), (2.24, 0.32), (2.3, 0.55), (2.22, 0.82), (1.3, 0.98), (-1.75, 1.02), (-2.22, 0.98), (-2.32, 0.7)]
    prism(bm, lower, -0.9, 0.9, 0, 0)
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges], offset=0.06, segments=2, affect="EDGES", profile=0.6)
    obj_body = new_obj("car_body_tmp", bm, [M_PAINT])
    bm = bmesh.new()
    cabin = [(-1.72, 1.0), (1.25, 1.0), (0.38, 1.44), (-1.0, 1.46), (-1.62, 1.12)]
    prism(bm, cabin, -0.76, 0.76, 1, 1)
    # roof panel back to paint
    for f in bm.faces:
        if f.normal.z > 0.95:
            f.material_index = 0
    bmesh.ops.bevel(bm, geom=[e for e in bm.edges], offset=0.03, segments=1, affect="EDGES")
    for f in bm.faces:
        if f.normal.z > 0.9:
            f.material_index = 0
    # B-pillar
    box(bm, (-0.25, 0.0, 1.22), (0.1, 1.53, 0.46), 0)
    box(bm, (-1.58, 0.0, 1.06), (0.08, 1.56, 0.12), 0)
    # bumpers, grille, lights, mirrors, side skirts, handles
    box(bm, (2.29, 0, 0.45), (0.1, 1.82, 0.22), 2)
    box(bm, (-2.33, 0, 0.45), (0.1, 1.82, 0.22), 2)
    box(bm, (2.31, 0, 0.7), (0.04, 0.8, 0.14), 2)
    for s in (-1, 1):
        box(bm, (2.26, s * 0.65, 0.74), (0.08, 0.38, 0.1), 4)
        box(bm, (-2.3, s * 0.68, 0.82), (0.06, 0.34, 0.12), 5)
        box(bm, (1.05, s * 0.98, 1.03), (0.18, 0.16, 0.1), 0)
        box(bm, (0, s * 0.92, 0.36), (2.8, 0.06, 0.1), 2)
        for hx in (0.55, -0.85):
            box(bm, (hx, s * 0.915, 0.86), (0.18, 0.03, 0.035), 3)
    box(bm, (-2.36, 0, 0.6), (0.02, 0.5, 0.11), 6)  # plate
    obj_trim = new_obj("car_trim_tmp", bm, [M_PAINT, M_GLASS, M_PLASTIC, M_CHROME, M_HEAD, M_TAIL,
                                            mat("plate", (0.9, 0.9, 0.85), 0.5)])
    bm = bmesh.new()
    for wx in (1.42, -1.38):
        for s in (-1, 1):
            y0, y1 = s * 0.72, s * 0.95
            cyl(bm, (wx, y0, 0.34), (wx, y1, 0.34), 0.34, 0.34, 24, 0, cap=True)
            cyl(bm, (wx, y1, 0.34), (wx, y0, 0.34), 0.34, 0.34, 24, 0, cap=True)
            cyl(bm, (wx, y1, 0.34), (wx, y1 + s * 0.015, 0.34), 0.23, 0.21, 16, 1, cap=True)
            for k in range(5):  # spokes
                a = k / 5 * 2 * math.pi
                box(bm, (wx + math.cos(a) * 0.12, y1 + s * 0.02, 0.34 + math.sin(a) * 0.12), (0.05, 0.02, 0.2), 2,
                    rot=(0, a + math.pi / 2, 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    obj_wheels = new_obj("car_wheels_tmp", bm, [M_TIRE, M_CHROME, M_PLASTIC])
    for o in (obj_body, obj_trim, obj_wheels):
        o.select_set(True)
    bpy.context.view_layer.objects.active = obj_body
    bpy.ops.object.join()
    obj_body.name = "car"
    obj_body.data.name = "car"
    obj_body.data.shade_smooth()
    # recompute so flat panels stay crisp
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    except Exception:
        pass
    return obj_body


# --------------------------------------------------------------------------- build & export
objs = [
    deciduous("tree_oak", "leaves_oak", 11.0, 3.6, 70, 1),
    deciduous("tree_maple", "leaves_maple", 9.0, 3.0, 55, 2),
    conifer("tree_pine", 13.0, 3),
    palm("tree_palm", 9.5, 4),
    streetlamp(), traffic_light(), bench(), epole(), scooter("scooter_red", (0.55, 0.05, 0.05)),
    scooter("scooter_grey", (0.25, 0.27, 0.3)), billboard_prop("billboard_a", "billboard_0"), billboard_prop("billboard_b", "billboard_1"),   # cars now live in blender_scripts/cars/
]
for k, o in enumerate(objs):
    o.location = (k * 8.0, 0, 0)  # spread in the .blend for viewing; the game reads geometry only
os.makedirs(os.path.join(GAME, "blender"), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(GAME, "blender", "props.blend"))
for o in objs:
    o.location = (0, 0, 0)
bpy.ops.export_scene.gltf(filepath=os.path.join(GAME, "web", "assets", "props.glb"), export_format="GLB",
                          export_image_format="NONE", export_yup=True, export_apply=True,
                          export_materials="EXPORT", export_normals=True)
for o in objs:
    print("PROP", o.name, len(o.data.polygons), "faces")
print("PROPS DONE")
