"""
SRM Arch Gate (main entrance arch, SRM IST Kattankulathur, on GST Road at Potheri).

Run:  ~/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python blender_scripts/landmarks/arch_gate.py -- ~/Documents/Game [--previews]

Design brief (from reference video frames, scaled from people/cars):
  * Twin-arch triumphal gate, total width ~25 m (two 4 m towers + two 6.5 m vehicle arches + 4 m central pier), depth ~3 m.
  * Arches: semicircular, springing at ~5.2 m from white Corinthian columns on square pedestals, crown ~8.5 m,
    white archivolt mouldings with keystone consoles.
  * Central pier: paired columns with a small pedestrian passage, SRM crest medallion (blue/white tree seal) above.
  * Wall: salmon-pink plaster with rusticated block joints. White trim everywhere.
  * Frieze ~9-10 m with dark maroon serif "SRM UNIVERSITY"; dentil cornice; attic with white-framed diamond panels and
    roundels; white balustrade on top (~12.3 m); Tamil name lettering standing above the balustrade (front).
  * Side towers to ~13 m with triangular pediments (~14.6 m), corner pilasters, tall arched latticed window niche,
    small balcony, arched door at the base.
  * Around: low balustrade compound walls, white seated statue (front-left), golden standing statue (front-right),
    security cabin with blue roof behind the right arch (campus side), small yellow-roofed guard booth on the median,
    raised boom barriers, swung-open steel gate leaves on the campus side, wall lanterns.
Local frame: origin = centre of the gate on the ground, +X along the span, +Y = front face (towards GST Road).
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *
import bmesh
from mathutils import Vector, Matrix

LID = "arch_gate"
PREV = os.path.join(GAME, "source_assets", "ref", "arch_gate", "previews")

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

rng = np.random.default_rng(7)

# ----------------------------------------------------------------------------------------------------------------
# procedural textures
# ----------------------------------------------------------------------------------------------------------------
def noise(h, w, scale=8, octaves=4, seed=0):
    r = np.random.default_rng(seed)
    out = np.zeros((h, w))
    amp = 1.0
    for o in range(octaves):
        s = scale * 2 ** o
        g = r.random((s + 1, s + 1))
        yi = np.linspace(0, s, h, endpoint=False); xi = np.linspace(0, s, w, endpoint=False)
        y0 = yi.astype(int); x0 = xi.astype(int); fy = (yi - y0)[:, None]; fx = (xi - x0)[None, :]
        fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
        a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
        out += amp * (a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy)
        amp *= 0.5
    return out / out.max()


def srgb2lin(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


PINK = np.array([0.91, 0.66, 0.68])   # sRGB-ish base colour of the plaster
WHITE = np.array([0.95, 0.94, 0.91])


def tex_pink_blocks():
    """4.8 m x 4.5 m tile: 4 blocks (1.2 m) across, 10 courses (0.45 m), staggered, recessed light joints."""
    n = 1024
    h = w = n
    y, x = np.mgrid[0:h, 0:w]
    course = (y * 10 // h)
    off = (course % 2) * (w // 8)
    bx = ((x + off) % (w // 4))
    by = (y % (h // 10))
    jw = 6
    joint = (bx < jw) | (by < jw)
    nz = noise(h, w, 16, 4, 1)
    blockvar = rng.random((10, 9))[course, ((x + off) // (w // 4)) % 9]
    col = PINK[None, None, :] * (0.95 + 0.06 * blockvar[..., None] + 0.05 * (nz[..., None] - 0.5))
    # bevel shading: lighter on top edge of each block, darker on bottom edge
    edge_t = (by >= jw) & (by < jw + 5)
    edge_b = (by > h // 10 - 5)
    col = np.where(edge_b[..., None], col * 1.06, col)
    col = np.where(edge_t[..., None], col * 0.88, col)
    col = np.where(joint[..., None], np.array([0.86, 0.78, 0.78])[None, None] * (0.9 + 0.1 * nz[..., None]), col)
    # normal map
    hgt = np.where(joint, 0.0, 1.0)
    gy, gx = np.gradient(hgt.astype(float))
    nrm = np.stack([0.5 - gx * 1.5, 0.5 - gy * 1.5, np.ones_like(gx)], -1)
    nrm[..., 2] = 1.0
    nrm = nrm / np.linalg.norm(nrm - [0, 0, 0], axis=-1, keepdims=True)
    nrm = np.stack([np.clip(0.5 - gx * 0.6, 0, 1), np.clip(0.5 - gy * 0.6, 0, 1), np.ones_like(gx)], -1)
    return srgb2lin(col), nrm


def tex_white():
    n = 256
    nz = noise(n, n, 8, 4, 3)
    col = WHITE[None, None] * (0.93 + 0.07 * nz[..., None])
    return srgb2lin(col)


def tex_fluted():
    """column shaft: 24 flutes around (u = angle), v along height."""
    h, w = 64, 512
    x = np.arange(w)[None, :].repeat(h, 0)
    ph = (x % (w / 24)) / (w / 24)
    shade = 0.80 + 0.2 * np.sin(ph * math.pi)
    col = WHITE[None, None] * shade[..., None]
    gx = np.cos(ph * math.pi) * 0.35
    nrm = np.stack([0.5 + gx, np.full_like(gx, 0.5), np.ones_like(gx)], -1)
    return srgb2lin(col), np.clip(nrm, 0, 1)


def tex_capital():
    """Corinthian acanthus suggestion: rows of leaf tips."""
    h, w = 256, 512
    y, x = np.mgrid[0:h, 0:w] / np.array([h, w])[:, None, None]
    col = np.ones((h, w, 3)) * WHITE
    for row, (y0, y1, nleaf) in enumerate([(0.0, 0.45, 8), (0.25, 0.75, 8), (0.6, 1.0, 4)]):
        u = (x * nleaf + row * 0.5) % 1.0
        t = (y - y0) / (y1 - y0)
        inside = (t > 0) & (t < 1) & (np.abs(u - 0.5) < 0.45 * (1 - t ** 1.5))
        rib = np.abs(u - 0.5) < 0.04
        col = np.where(inside[..., None], col * (0.85 + 0.15 * t[..., None]), col)
        col = np.where((inside & rib)[..., None], col * 0.8, col)
        edge = (t > 0) & (t < 1) & (np.abs(np.abs(u - 0.5) - 0.45 * (1 - t ** 1.5)) < 0.02)
        col = np.where(edge[..., None], col * 0.7, col)
    return srgb2lin(col)


def tex_attic():
    """attic band (1 m tall, tile 2.4 m): white-framed pyramidal diamond panels alternating with roundels."""
    h, w = 128, 320
    y, x = np.mgrid[0:h, 0:w].astype(float)
    col = np.ones((h, w, 3)) * PINK * 0.97
    # square panel in the left half
    cx, cy, s = 80, 64, 42
    inpanel = (np.abs(x - cx) < s) & (np.abs(y - cy) < s)
    frame = inpanel & ((np.abs(x - cx) > s - 7) | (np.abs(y - cy) > s - 7))
    dx, dy = x - cx, y - cy
    pyr = inpanel & ~frame
    # pyramid faces shading
    face = np.where(np.abs(dx) > np.abs(dy), np.where(dx > 0, 0.80, 0.97), np.where(dy > 0, 1.05, 0.72))
    col = np.where(pyr[..., None], WHITE * 0.95 * face[..., None], col)
    col = np.where(frame[..., None], WHITE, col)
    # roundel in the right half
    r = np.hypot(x - 240, y - 64)
    col = np.where((r < 20)[..., None], WHITE * (0.82 + 0.18 * ((y - 64) / 20 + 1) / 2)[..., None], col)
    col = np.where(((r > 20) & (r < 25))[..., None], WHITE * 0.75, col)
    # top / bottom fillets
    col = np.where(((y < 6) | (y > h - 6))[..., None], WHITE, col)
    return srgb2lin(col)


def tex_frieze():
    """frieze band 1.1 m: pale cream-pink field with thin white borders and a row of small gold squares below."""
    h, w = 128, 512
    y, x = np.mgrid[0:h, 0:w].astype(float)
    col = np.ones((h, w, 3)) * np.array([0.97, 0.86, 0.84])
    col = np.where(((y < 22))[..., None], np.array([0.93, 0.76, 0.75]), col)
    sq = (y > 6) & (y < 17) & (((x % 32) > 10) & ((x % 32) < 22))
    col = np.where(sq[..., None], np.array([0.90, 0.74, 0.40]), col)
    col = np.where(((y < 4) | (y > h - 5) | ((y > 21) & (y < 25)))[..., None], WHITE, col)
    return srgb2lin(col * (0.97 + 0.03 * noise(h, w, 8, 3, 5)[..., None]))


def tex_dentil():
    h, w = 64, 256
    y, x = np.mgrid[0:h, 0:w].astype(float)
    col = np.ones((h, w, 3)) * WHITE
    d = (y < 30) & ((x % 32) > 20)
    col = np.where(d[..., None], WHITE * 0.62, col)
    col = np.where(((y > 30) & (y < 34))[..., None], WHITE * 0.75, col)
    return srgb2lin(col)


def tex_medallion():
    n = 512
    y, x = np.mgrid[0:n, 0:n].astype(float)
    cx = cy = n / 2
    r = np.hypot(x - cx, y - cy) / (n / 2)
    ang = np.arctan2(y - cy, x - cx)
    col = np.ones((n, n, 3)) * WHITE
    navy = np.array([0.10, 0.20, 0.52])
    gold = np.array([0.85, 0.68, 0.28])
    col = np.where((r > 0.93)[..., None], gold, col)
    ring = (r > 0.68) & (r < 0.93)
    col = np.where(ring[..., None], WHITE, col)
    # pseudo lettering around the ring
    letters = ring & (r > 0.74) & (r < 0.87) & (np.sin(ang * 46) > 0.2) & (np.sin(ang * 7) > -0.85)
    col = np.where(letters[..., None], navy, col)
    col = np.where(((r > 0.66) & (r < 0.69))[..., None], gold, col)
    inner = r < 0.66
    col = np.where(inner[..., None], navy, col)
    # banyan tree: trunk + crown blobs (rows: y up)
    yy = (y - cy) / (n / 2); xx = (x - cx) / (n / 2)
    trunk = (np.abs(xx) < 0.06 + 0.12 * np.clip(-(yy + 0.2), 0, 1)) & (yy > -0.48) & (yy < 0.05)
    crown = np.zeros_like(r, bool)
    for (bx, by, br) in [(0, 0.22, 0.26), (-0.25, 0.12, 0.2), (0.25, 0.12, 0.2), (-0.14, 0.33, 0.18), (0.14, 0.33, 0.18),
                         (-0.38, 0.02, 0.12), (0.38, 0.02, 0.12)]:
        crown |= np.hypot(xx - bx, yy - by) < br
    roots = (yy < 0.05) & (yy > -0.45) & (np.abs(np.abs(xx) - 0.3) < 0.015)
    tree = (trunk | crown | roots) & inner
    col = np.where(tree[..., None], WHITE, col)
    ground = inner & (yy < -0.45) & (yy > -0.52)
    col = np.where(ground[..., None], WHITE, col)
    return srgb2lin(col)


def tex_lattice():
    """tall window niche: dark rosewood diamond lattice over a dark interior."""
    h, w = 512, 128
    y, x = np.mgrid[0:h, 0:w].astype(float)
    p = 24
    a = ((x + y) % p) < 4
    b = ((x - y) % p) < 4
    col = np.ones((h, w, 3)) * np.array([0.16, 0.10, 0.10])
    col = np.where((a | b)[..., None], np.array([0.62, 0.42, 0.40]), col)
    col = np.where(((x % 64) < 5)[..., None], np.array([0.75, 0.55, 0.52]), col)
    return srgb2lin(col)


def tex_louver():
    h, w = 128, 128
    y, x = np.mgrid[0:h, 0:w].astype(float)
    col = np.ones((h, w, 3)) * 0.55
    col = col * (0.75 + 0.35 * ((y % 12) / 12.0))[..., None]
    col = np.where(((x < 6) | (x > w - 6) | (y < 6) | (y > h - 6))[..., None], 0.35, col)
    return srgb2lin(col * np.array([0.92, 0.95, 1.0]))


def tex_checker():
    """diagonal grey / white chequer paving (0.4 m tiles), 3.2 m tile."""
    n = 512
    y, x = np.mgrid[0:n, 0:n].astype(float)
    s = n / 8
    u = (x + y) / (s * 1.4142); v = (x - y) / (s * 1.4142)
    chk = ((np.floor(u) + np.floor(v)) % 2) == 0
    col = np.where(chk[..., None], np.array([0.80, 0.80, 0.78]), np.array([0.38, 0.38, 0.40]))
    col = col * (0.9 + 0.1 * noise(n, n, 16, 3, 9)[..., None])
    return srgb2lin(col)


def tex_tamil_free():
    return None


# ----------------------------------------------------------------------------------------------------------------
# materials
# ----------------------------------------------------------------------------------------------------------------
pc, pn = tex_pink_blocks()
M_PINK = pbr("ag_pink_blocks", rough=0.85, image=make_image("ag_pink_blocks", pc), normal_image=make_image("ag_pink_blocks_n", pn))
M_PINK_PLAIN = pbr("ag_pink_plain", tuple(srgb2lin(PINK * 0.97)), rough=0.85)
M_WHITE = pbr("ag_white", rough=0.6, image=make_image("ag_white", tex_white()))
fc, fn = tex_fluted()
M_FLUTE = pbr("ag_flute", rough=0.55, image=make_image("ag_flute", fc), normal_image=make_image("ag_flute_n", fn))
M_CAP = pbr("ag_capital", rough=0.6, image=make_image("ag_capital", tex_capital()))
M_ATTIC = pbr("ag_attic", rough=0.75, image=make_image("ag_attic", tex_attic()))
M_FRIEZE = pbr("ag_frieze", rough=0.7, image=make_image("ag_frieze", tex_frieze()))
M_DENTIL = pbr("ag_dentil", rough=0.6, image=make_image("ag_dentil", tex_dentil()))
M_MEDAL = pbr("ag_medallion", rough=0.4, image=make_image("ag_medallion", tex_medallion()))
M_LATTICE = pbr("ag_lattice", rough=0.7, image=make_image("ag_lattice", tex_lattice()))
M_LOUVER = pbr("ag_louver", rough=0.45, metal=0.6, image=make_image("ag_louver", tex_louver()))
M_CHECK = pbr("ag_checker", rough=0.8, image=make_image("ag_checker", tex_checker()))
M_LETTER = pbr("ag_letters", tuple(srgb2lin([0.36, 0.12, 0.28])), rough=0.5)
M_TAMIL = pbr("ag_tamil", tuple(srgb2lin([0.30, 0.10, 0.22])), rough=0.5)
M_GOLD = pbr("ag_gold", tuple(srgb2lin([0.86, 0.66, 0.25])), rough=0.3, metal=0.9)
M_MARBLE = pbr("ag_marble", tuple(srgb2lin([0.96, 0.95, 0.93])), rough=0.25)
M_CREAM = pbr("ag_cream", tuple(srgb2lin([0.93, 0.88, 0.76])), rough=0.8)
M_BLUEROOF = pbr("ag_blue_roof", tuple(srgb2lin([0.22, 0.36, 0.55])), rough=0.5, metal=0.4)
M_YELLOW = pbr("ag_yellow", tuple(srgb2lin([0.97, 0.75, 0.10])), rough=0.5)
M_RED = pbr("ag_red", tuple(srgb2lin([0.80, 0.08, 0.06])), rough=0.5)
M_DARK = pbr("ag_dark", (0.03, 0.03, 0.035), rough=0.4)
M_GLASS = pbr("ag_glass", (0.05, 0.07, 0.09), rough=0.1, metal=0.3)
M_METAL = pbr("ag_metal", (0.25, 0.26, 0.28), rough=0.4, metal=0.8)
M_LAMP = pbr("ag_lamp", (1.0, 0.85, 0.6), rough=0.3, emit=(1.0, 0.8, 0.5))
M_GREEN = pbr("ag_plants", tuple(srgb2lin([0.22, 0.42, 0.16])), rough=0.9)
M_POT = pbr("ag_pot", tuple(srgb2lin([0.70, 0.36, 0.22])), rough=0.9)
M_KERB = pbr("ag_kerb", tuple(srgb2lin([0.55, 0.55, 0.53])), rough=0.9)

TILE = {M_PINK.name: (4.8, 4.5), M_WHITE.name: (2.0, 2.0), M_CHECK.name: (3.2, 3.2), M_LOUVER.name: (1.2, 1.2),
        M_DENTIL.name: (0.6, 0.15)}

OBJS = []


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    OBJS.append(ob)
    return ob


def mesh_from_bm(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    return link(bpy.data.objects.new(name, me))


def box_uv(ob, tile=None, offset=(0, 0, 0)):
    """per-face planar projection on dominant axis (world coords, object at origin)."""
    me = ob.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv = me.uv_layers.active.data
    mats = me.materials
    for p in me.polygons:
        t = tile or TILE.get(mats[p.material_index].name if len(mats) else "", (2.0, 2.0))
        n = p.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co + Vector(offset)
            if ax == 2:
                u, v = co.x, co.y
            elif ax == 0:
                u, v = co.y * (1 if n.x > 0 else -1), co.z
            else:
                u, v = co.x * (-1 if n.y > 0 else 1), co.z
            uv[li].uv = (u / t[0], v / t[1])


def box(name, x0, x1, y0, y1, z0, z1, mat, uv=True, tile=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
        v.co.y = y0 + (v.co.y + 0.5) * (y1 - y0)
        v.co.z = z0 + (v.co.z + 0.5) * (z1 - z0)
    ob = mesh_from_bm(name, bm, mat)
    if uv:
        box_uv(ob, tile)
    return ob


def lathe(name, profile, seg, mat, cx=0.0, cy=0.0, uvmode="cyl", vscale=1.0, cap=True):
    """profile: list of (r, z) bottom -> top; revolved around a vertical axis at (cx, cy)."""
    bm = bmesh.new()
    rings = []
    for (r, z) in profile:
        ring = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)]
        rings.append(ring)
    uvl = bm.loops.layers.uv.new("UVMap")
    for k in range(len(rings) - 1):
        a, b = rings[k], rings[k + 1]
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((a[i], a[j], b[j], b[i]))
            for lp, (uu, vv) in zip(f.loops, [(i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)]):
                lp[uvl].uv = (uu / seg, profile[min(vv, len(profile) - 1)][1] * vscale)
    if cap:
        for ring, flip in ((rings[0], True), (rings[-1], False)):
            if ring[0].co.xy != Vector((cx, cy)):
                f = bm.faces.new(list(reversed(ring)) if flip else ring)
                for lp in f.loops:
                    lp[uvl].uv = (0.5 + (lp.vert.co.x - cx) * 0.5, 0.5 + (lp.vert.co.y - cy) * 0.5)
    return mesh_from_bm(name, bm, mat)


def prism_xz(name, pts, y0, y1, mat, tile=None):
    """extrude a 2D polygon given in the XZ plane between y0 and y1."""
    bm = bmesh.new()
    a = [bm.verts.new((x, y0, z)) for x, z in pts]
    b = [bm.verts.new((x, y1, z)) for x, z in pts]
    n = len(pts)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], b[i], b[j], a[j]))
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = mesh_from_bm(name, bm, mat)
    box_uv(ob, tile)
    return ob


def arch_band(name, cx, zc, r0, r1, y0, y1, mat, seg=24):
    """semicircular annulus (archivolt) in XZ plane, thickness along y."""
    bm = bmesh.new()
    vs = []
    for i in range(seg + 1):
        a = math.pi * i / seg
        c, s = math.cos(a), math.sin(a)
        vs.append([bm.verts.new((cx + r * c, y, zc + r * s)) for (r, y) in ((r0, y0), (r1, y0), (r1, y1), (r0, y1))])
    for i in range(seg):
        A, B = vs[i], vs[i + 1]
        for k in range(4):
            l = (k + 1) % 4
            bm.faces.new((A[k], A[l], B[l], B[k]))
    bm.faces.new(vs[0]); bm.faces.new(list(reversed(vs[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = mesh_from_bm(name, bm, mat)
    box_uv(ob)
    return ob


def arch_window_outline(cx, w, z0, zs, seg=12):
    """rectangle w wide from z0 to zs topped by a semicircle -> list of (x, z)."""
    r = w / 2
    pts = [(cx - r, z0), (cx + r, z0)]
    for i in range(seg + 1):
        a = math.pi * i / seg
        pts.append((cx + r * math.cos(a), zs + r * math.sin(a)))
    return pts


def plane_xz(name, pts, y, mat, facing, uvbox=None):
    """flat polygon in a plane y=const facing +Y (facing=1) or -Y; UV normalised to bbox."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z)) for x, z in pts]
    f = bm.faces.new(vs if facing < 0 else list(reversed(vs)))
    uvl = bm.loops.layers.uv.new("UVMap")
    xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
    bx0, bx1, bz0, bz1 = uvbox or (min(xs), max(xs), min(zs), max(zs))
    for lp in f.loops:
        u = (lp.vert.co.x - bx0) / (bx1 - bx0)
        if facing > 0:
            u = 1 - u
        lp[uvl].uv = (u, (lp.vert.co.z - bz0) / (bz1 - bz0))
    bm.normal_update()
    return mesh_from_bm(name, bm, mat)


def boolean_diff(ob, cutters):
    for c in cutters:
        m = ob.modifiers.new("b", "BOOLEAN"); m.operation = "DIFFERENCE"; m.solver = "EXACT"; m.object = c
    bpy.context.view_layer.objects.active = ob
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)
    for c in cutters:
        if c in OBJS:
            OBJS.remove(c)
        bpy.data.objects.remove(c, do_unlink=True)


def mirror_x(ob, name=None):
    me = ob.data.copy()
    me.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
    me.flip_normals()
    o2 = bpy.data.objects.new(name or ob.name + "_mx", me)
    link(o2)
    return o2


def mirror_y(ob, name=None):
    me = ob.data.copy()
    me.transform(Matrix.Scale(-1, 4, (0, 1, 0)))
    me.flip_normals()
    o2 = bpy.data.objects.new(name or ob.name + "_my", me)
    link(o2)
    return o2


def text_mesh(name, body, size, mat, font_path=None, extrude=0.03, facing=1, x=0.0, y=0.0, z=0.0, width=None):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x = "CENTER"
    cu.align_y = "BOTTOM"
    cu.resolution_u = 2
    if font_path and os.path.exists(font_path):
        try:
            cu.font = bpy.data.fonts.load(font_path, check_existing=True)
        except Exception as e:
            print("font load failed", e)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    if width:
        w = ob.dimensions.x
        if w > 0:
            s = width / w
            cu.size = size * s
            bpy.context.view_layer.update()
    ob.rotation_euler = (math.radians(90), 0, math.radians(180) if facing > 0 else 0)
    ob.location = (x, y, z)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ob.data.materials.clear(); ob.data.materials.append(mat)
    OBJS.append(ob)
    return ob


# ----------------------------------------------------------------------------------------------------------------
# dimensions
# ----------------------------------------------------------------------------------------------------------------
PIER = 2.0          # half width of central pier (jamb line)
ARCH_W = 6.5        # arch clear span (jamb to jamb)
TW = 4.0            # tower width
XJ = PIER + ARCH_W  # 8.5 outer jamb line
XT = XJ + TW        # 12.5 outer face of the towers
D = 1.5             # half depth of the arch body
DT = 1.9            # half depth of the towers
ZS = 5.2            # arch springing height
R = ARCH_W / 2      # 3.25
ZC = ZS + R         # crown 8.45
Z_ARCHI = 8.75      # architrave bottom
Z_FRZ0, Z_FRZ1 = 8.95, 10.05
Z_COR = 10.45
Z_ATT1 = 11.45
Z_TOPC = 11.65
Z_BAL = 12.4
Z_TOW = 13.0
Z_PED = 14.6

# ---------------- main body with two arches + pedestrian passage
body = box("ag_body", -XJ, XJ, -D, D, 0.0, Z_FRZ0, M_PINK)
cut = []
for s in (-1, 1):
    cx = s * (PIER + R)
    cut.append(box("cut_r", cx - R, cx + R, -D - 1, D + 1, -1, ZS, M_PINK, uv=False))
    c = lathe("cut_c", [(R, -D - 1), (R, D + 1)], 48, M_PINK)
    c.data.transform(Matrix.Translation((cx, 0, ZS)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Translation((0, 0, 0)))
    cut.append(c)
cut.append(box("cut_p", -1.05, 1.05, -D - 1, D + 1, -1, 3.6, M_PINK, uv=False))
boolean_diff(body, cut)
box_uv(body)

# frieze, cornice, attic, top cornice
box("ag_architrave", -XJ - 0.05, XJ + 0.05, -D - 0.1, D + 0.1, Z_ARCHI, Z_FRZ0, M_WHITE)
frz = box("ag_frieze", -XJ, XJ, -D - 0.06, D + 0.06, Z_FRZ0, Z_FRZ1, M_FRIEZE, tile=(4.0, Z_FRZ1 - Z_FRZ0))
for p in frz.data.polygons:  # re-map v to band height
    pass
me = frz.data
for p in me.polygons:
    for li in p.loop_indices:
        co = me.vertices[me.loops[li].vertex_index].co
        uvd = me.uv_layers.active.data[li]
        uvd.uv = (uvd.uv.x, (co.z - Z_FRZ0) / (Z_FRZ1 - Z_FRZ0))
box("ag_cornice_a", -XJ - 0.1, XJ + 0.1, -D - 0.22, D + 0.22, Z_FRZ1, Z_FRZ1 + 0.1, M_WHITE)
dent = box("ag_dentils", -XJ - 0.1, XJ + 0.1, -D - 0.3, D + 0.3, Z_FRZ1 + 0.1, Z_FRZ1 + 0.25, M_DENTIL)
box("ag_cornice_b", -XJ - 0.15, XJ + 0.15, -D - 0.42, D + 0.42, Z_FRZ1 + 0.25, Z_COR, M_WHITE)
att = box("ag_attic", -XJ, XJ, -D + 0.05, D - 0.05, Z_COR, Z_ATT1, M_ATTIC, tile=(2.4, Z_ATT1 - Z_COR))
me = att.data
for p in me.polygons:
    for li in p.loop_indices:
        co = me.vertices[me.loops[li].vertex_index].co
        uvd = me.uv_layers.active.data[li]
        uvd.uv = (uvd.uv.x + 0.5 * 0, (co.z - Z_COR) / (Z_ATT1 - Z_COR))
box("ag_topcornice", -XJ - 0.05, XJ + 0.05, -D - 0.15, D + 0.15, Z_ATT1, Z_TOPC, M_WHITE)

# balustrade on top (front and back runs + ends)
def balustrade(name, x0, x1, y, z0, h, pitch=0.32, seg=8, along="x"):
    obs = []
    L = abs(x1 - x0)
    n = max(2, int(L / pitch))
    rail = 0.14
    if along == "x":
        obs.append(box(name + "_base", min(x0, x1), max(x0, x1), y - 0.17, y + 0.17, z0, z0 + 0.12, M_WHITE))
        obs.append(box(name + "_rail", min(x0, x1), max(x0, x1), y - 0.19, y + 0.19, z0 + h - rail, z0 + h, M_WHITE))
    else:
        obs.append(box(name + "_base", y - 0.17, y + 0.17, min(x0, x1), max(x0, x1), z0, z0 + 0.12, M_WHITE))
        obs.append(box(name + "_rail", y - 0.19, y + 0.19, min(x0, x1), max(x0, x1), z0 + h - rail, z0 + h, M_WHITE))
    hb = h - rail - 0.12
    prof = [(0.06, 0), (0.06, 0.08), (0.10, 0.30), (0.075, 0.55), (0.045, 0.75), (0.06, 0.92), (0.06, 1.0)]
    for i in range(n):
        t = min(x0, x1) + (i + 0.5) * L / n
        cxy = (t, y) if along == "x" else (y, t)
        obs.append(lathe(name + "_b", [(r * h / 0.85, z0 + 0.12 + zz * hb) for r, zz in prof], seg, M_WHITE, cxy[0], cxy[1], cap=False))
    return obs

for s in (-1, 1):
    balustrade("ag_bal", -XJ, XJ, s * (D - 0.05), Z_TOPC, Z_BAL - Z_TOPC)

# ---------------- columns
def column(name, x, y):
    ob = []
    ob.append(box(name + "_ped", x - 0.6, x + 0.6, y - 0.6, y + 0.6, 0.0, 0.95, M_WHITE))
    ob.append(box(name + "_pedcap", x - 0.66, x + 0.66, y - 0.66, y + 0.66, 0.95, 1.08, M_WHITE))
    ob.append(lathe(name + "_base", [(0.56, 1.08), (0.56, 1.16), (0.5, 1.24), (0.46, 1.3), (0.44, 1.32)], 16, M_WHITE, x, y))
    ob.append(lathe(name + "_shaft", [(0.43, 1.32), (0.40, 3.0), (0.37, 4.4)], 16, M_FLUTE, x, y, vscale=0.3, cap=False))
    ob.append(lathe(name + "_neck", [(0.40, 4.4), (0.40, 4.48), (0.37, 4.5)], 16, M_WHITE, x, y, cap=False))
    ob.append(lathe(name + "_cap", [(0.37, 4.5), (0.42, 4.7), (0.52, 4.92), (0.58, 4.98)], 16, M_CAP, x, y, vscale=1.0))
    ob.append(box(name + "_abacus", x - 0.62, x + 0.62, y - 0.62, y + 0.62, 4.98, ZS, M_WHITE))
    for sx in (-1, 1):
        for sy in (-1, 1):
            ob.append(box(name + "_vol", x + sx * 0.5 - 0.08, x + sx * 0.5 + 0.08, y + sy * 0.5 - 0.08, y + sy * 0.5 + 0.08, 4.72, 4.98, M_WHITE))
    return ob

for sx in (-1, 1):
    for xj in (PIER, XJ):
        for sy in (-1, 1):
            column("ag_col", sx * xj, sy * (D + 0.12))

# impost / entablature blocks over the paired pier columns (lintel across passage)
for sy in (-1, 1):
    box("ag_lintel", -PIER - 0.62, PIER + 0.62, sy * D - 0.45, sy * D + 0.45 if sy > 0 else sy * D + 0.45, 4.98, ZS + 0.15, M_WHITE)

# archivolts + keystones + spandrel medallion
for sx in (-1, 1):
    cx = sx * (PIER + R)
    for sy in (-1, 1):
        y0, y1 = (D, D + 0.14) if sy > 0 else (-D - 0.14, -D)
        arch_band("ag_archivolt", cx, ZS, R, R + 0.45, y0, y1, M_WHITE)
        # keystone console
        prism_xz("ag_key", [(cx - 0.3, ZC - 0.1), (cx + 0.3, ZC - 0.1), (cx + 0.4, ZC + 0.6), (cx - 0.4, ZC + 0.6)],
                 sy * D, sy * (D + 0.32), M_WHITE)
    # soffit trim inside the arch
    arch_band("ag_soffit", cx, ZS, R - 0.02, R + 0.0, -D, D, M_WHITE, seg=24)

for sy in (-1, 1):
    y0 = sy * (D + 0.02)
    # medallion disc + white rim
    rim = lathe("ag_medal_rim", [(1.22, 0), (1.22, 0.12), (0.0, 0.12)], 32, M_WHITE, cap=True)
    rim.data.transform(Matrix.Translation((0, y0, 7.55)) @ Matrix.Rotation(math.radians(-90 * sy), 4, "X"))
    pts = [(1.1 * math.cos(2 * math.pi * i / 32), 7.55 + 1.1 * math.sin(2 * math.pi * i / 32)) for i in range(32)]
    plane_xz("ag_medal", pts, sy * (D + 0.15), M_MEDAL, sy)
    # lanterns on pier faces
    for sx in (-1, 1):
        box("ag_lantern_arm", sx * 0.75 - 0.04, sx * 0.75 + 0.04, sy * D, sy * (D + 0.35), 4.35, 4.42, M_METAL)
        lathe("ag_lantern", [(0.0, 4.0), (0.14, 4.08), (0.16, 4.3), (0.12, 4.42), (0.0, 4.5)], 8, M_LAMP, sx * 0.75, sy * (D + 0.35))

# lettering on frieze
TIMES = "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"
UNI = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
for sy in (-1, 1):
    text_mesh("ag_txt_srm", "SRM UNIVERSITY", 0.72, M_LETTER, TIMES, extrude=0.035, facing=sy,
              y=sy * (D + 0.06 + 0.035), z=Z_FRZ0 + 0.27, width=10.5)
# Tamil name standing on the front parapet (OSM name:ta of the institute)
text_mesh("ag_txt_ta", "திரு. இராமசாமி நினைவுப் பல்கலைக்கழகம்", 0.6, M_TAMIL, UNI, extrude=0.05, facing=1,
          y=D - 0.05, z=Z_BAL - 0.02, width=13.0)

# ---------------- towers
def tower(sx):
    x0, x1 = sorted((sx * XJ, sx * XT))
    xc = (x0 + x1) / 2
    box("ag_tower_plinth", x0 - 0.05, x1 + 0.05, -DT - 0.1, DT + 0.1, 0.0, 0.6, M_WHITE)
    box("ag_tower", x0, x1, -DT, DT, 0.6, Z_TOW - 0.5, M_PINK)
    # corner pilasters (front/back/outer)
    for px in (x0 + 0.25, x1 - 0.25):
        for sy in (-1, 1):
            box("ag_pil", px - 0.27, px + 0.27, sy * DT - 0.1, sy * DT + 0.1, 0.6, Z_TOW - 0.5, M_WHITE)
    for sy in (-1, 1):
        box("ag_pil_side", sx * XT - 0.1, sx * XT + 0.1, sy * (DT - 0.27) - 0.27, sy * (DT - 0.27) + 0.27, 0.6, Z_TOW - 0.5, M_WHITE)
    # band courses
    for zb in (3.2, Z_FRZ0, Z_COR - 0.1):
        box("ag_tband", x0 - 0.08, x1 + 0.08, -DT - 0.14, DT + 0.14, zb - 0.12, zb + 0.08, M_WHITE)
    # tower entablature + cornice
    box("ag_tfrieze", x0 - 0.05, x1 + 0.05, -DT - 0.05, DT + 0.05, Z_TOW - 0.5, Z_TOW - 0.2, M_WHITE)
    box("ag_tcornice", x0 - 0.25, x1 + 0.25, -DT - 0.3, DT + 0.3, Z_TOW - 0.2, Z_TOW, M_WHITE)
    # gabled roof with pediments front/back (ridge along Y)
    ped = [(x0 - 0.15, Z_TOW), (x1 + 0.15, Z_TOW), (xc, Z_PED)]
    roof = bmesh.new()
    a = [roof.verts.new((x, -DT - 0.15, z)) for x, z in ped]
    b = [roof.verts.new((x, DT + 0.15, z)) for x, z in ped]
    roof.faces.new(a); roof.faces.new(list(reversed(b)))
    for i in range(3):
        j = (i + 1) % 3
        roof.faces.new((a[i], b[i], b[j], a[j]))
    bmesh.ops.recalc_face_normals(roof, faces=roof.faces)
    r = mesh_from_bm("ag_troof", roof, M_PINK_PLAIN); box_uv(r)
    for sy in (-1, 1):
        # raking cornices of the pediment
        for (xa, za, xb, zb) in ((x0 - 0.3, Z_TOW, xc, Z_PED + 0.15), (x1 + 0.3, Z_TOW, xc, Z_PED + 0.15)):
            dx, dz = xb - xa, zb - za
            L = math.hypot(dx, dz); nx, nz = -dz / L * 0.2, dx / L * 0.2
            if xa > xc:
                nx, nz = -nx, -nz
            prism_xz("ag_rake", [(xa, za), (xb, zb), (xb + nx, zb + nz), (xa + nx, za + nz)], sy * (DT + 0.05), sy * (DT + 0.35), M_WHITE)
        # tympanum disc
        pts = [(xc + 0.35 * math.cos(2 * math.pi * i / 16), Z_TOW + 0.55 + 0.35 * math.sin(2 * math.pi * i / 16)) for i in range(16)]
        prism_xz("ag_tymp", pts, sy * (DT + 0.15), sy * (DT + 0.25), M_WHITE)
        # finial
        lathe("ag_finial", [(0.18, Z_PED), (0.12, Z_PED + 0.3), (0.16, Z_PED + 0.5), (0.0, Z_PED + 0.8)], 8, M_WHITE, xc, sy * (DT - 0.1))
        # tall arched window niche with lattice
        win = arch_window_outline(xc, 1.6, 4.0, 9.4)
        plane_xz("ag_twin", win, sy * (DT + 0.02), M_LATTICE, sy)
        # niche frame (archivolt + jambs)
        arch_band("ag_twframe", xc, 9.4, 0.8, 1.02, *((DT, DT + 0.12) if sy > 0 else (-DT - 0.12, -DT)), M_WHITE, seg=12)
        for jx in (xc - 0.91, xc + 0.91):
            box("ag_twjamb", jx - 0.11, jx + 0.11, *((DT, DT + 0.12) if sy > 0 else (-DT - 0.12, -DT)), 3.9, 9.4, M_WHITE)
        box("ag_twsill", xc - 1.1, xc + 1.1, *((DT, DT + 0.2) if sy > 0 else (-DT - 0.2, -DT)), 3.8, 4.0, M_WHITE)
        # balcony (front only has statue plinth below; both sides have a balcony)
        yb0, yb1 = (DT, DT + 0.75) if sy > 0 else (-DT - 0.75, -DT)
        box("ag_balc_slab", xc - 1.25, xc + 1.25, yb0, yb1, 3.05, 3.25, M_WHITE)
        for k in range(3):
            box("ag_balc_brk", xc - 1.0 + k * 1.0 - 0.08, xc - 1.0 + k * 1.0 + 0.08, yb0, yb1, 2.7, 3.05, M_WHITE)
        yo = sy * (DT + 0.68)
        balustrade("ag_bbal", xc - 1.2, xc + 1.2, yo, 3.25, 0.85, pitch=0.3, seg=6)
        for xx in (xc - 1.2, xc + 1.2):
            balustrade("ag_bbals", sy * DT, yo, xx, 3.25, 0.85, pitch=0.3, seg=6, along="y")
        # arched door at base
        door = arch_window_outline(xc, 1.3, 0.6, 1.95)
        plane_xz("ag_tdoor", door, sy * (DT + 0.02), M_LOUVER, sy)
        arch_band("ag_tdframe", xc, 1.95, 0.65, 0.8, *((DT, DT + 0.1) if sy > 0 else (-DT - 0.1, -DT)), M_WHITE, seg=10)
        # wall lantern
        lathe("ag_tlamp", [(0.0, 5.0), (0.15, 5.1), (0.17, 5.35), (0.12, 5.45), (0.0, 5.55)], 8, M_LAMP, xc, sy * (DT + 0.25))
    # outer side: tall narrow niche
    side = [(y, z) for (y, z) in arch_window_outline(0.0, 1.2, 4.5, 9.0)]
    bm = bmesh.new()
    vs = [bm.verts.new((sx * (XT + 0.02), y, z)) for y, z in side]
    f = bm.faces.new(vs if sx > 0 else list(reversed(vs)))
    uvl = bm.loops.layers.uv.new("UVMap")
    for lp in f.loops:
        lp[uvl].uv = ((lp.vert.co.y + 0.6) / 1.2, (lp.vert.co.z - 4.5) / 5.1)
    bm.normal_update()
    mesh_from_bm("ag_tside_win", bm, M_LATTICE)

for sx in (-1, 1):
    tower(sx)

# ---------------- surroundings
# median island through the gate (between in / out lanes), chequer top
box("ag_median_kerb", -PIER - 0.2, PIER + 0.2, -10.0, 8.0, 0.0, 0.16, M_KERB)
box("ag_median_top", -PIER - 0.05, PIER + 0.05, -9.85, 7.85, 0.16, 0.18, M_CHECK)
# paved aprons in front of towers / side walls
for sx in (-1, 1):
    x0, x1 = sorted((sx * (XJ + 0.6), sx * 24.0))
    box("ag_apron", x0, x1, -3.0, 9.0, 0.0, 0.05, M_CHECK)

# compound walls with balustrade, pillars and potted plants
for sx in (-1, 1):
    x0, x1 = sorted((sx * XT, sx * 23.0))
    box("ag_cwall", x0, x1, -0.3, 0.3, 0.05, 0.6, M_PINK_PLAIN)
    balustrade("ag_cbal", x0, x1, 0.0, 0.6, 0.75, pitch=0.3, seg=6)
    for k in range(4):
        px = sx * (XT + 0.4 + k * (23.0 - XT - 0.4) / 3)
        box("ag_cpier", px - 0.3, px + 0.3, -0.35, 0.35, 0.05, 1.6, M_WHITE)
        box("ag_cpcap", px - 0.38, px + 0.38, -0.43, 0.43, 1.6, 1.72, M_WHITE)
        lathe("ag_pot", [(0.12, 1.72), (0.2, 1.85), (0.2, 1.95)], 8, M_POT, px, 0)
        lathe("ag_plant", [(0.0, 1.9), (0.3, 2.05), (0.32, 2.3), (0.0, 2.55)], 8, M_GREEN, px, 0)
    for k in range(3):  # plant pots along the apron front
        px = sx * (14.5 + k * 3.0)
        lathe("ag_pot2", [(0.18, 0.05), (0.28, 0.45), (0.3, 0.55)], 8, M_POT, px, 2.0)
        lathe("ag_plant2", [(0.0, 0.5), (0.4, 0.7), (0.45, 1.0), (0.0, 1.3)], 8, M_GREEN, px, 2.0)

# white seated statue (front-left) on a pedestal
sx, sy = 15.0, 4.5
box("ag_stat1_ped", sx - 0.9, sx + 0.9, sy - 0.9, sy + 0.9, 0.05, 1.2, M_WHITE)
box("ag_stat1_ped2", sx - 1.0, sx + 1.0, sy - 1.0, sy + 1.0, 1.2, 1.35, M_WHITE)
box("ag_stat1_seat", sx - 0.45, sx + 0.45, sy - 0.4, sy + 0.3, 1.35, 1.85, M_MARBLE)
lathe("ag_stat1_body", [(0.0, 1.85), (0.36, 1.9), (0.3, 2.4), (0.24, 2.75), (0.12, 2.85), (0.0, 2.86)], 10, M_MARBLE, sx, sy - 0.05)
lathe("ag_stat1_head", [(0.0, 2.85), (0.12, 2.9), (0.14, 3.02), (0.1, 3.14), (0.0, 3.18)], 8, M_MARBLE, sx, sy - 0.05)
box("ag_stat1_lap", sx - 0.32, sx + 0.32, sy - 0.05, sy + 0.55, 1.85, 2.05, M_MARBLE)
box("ag_stat1_veena", sx - 0.5, sx + 0.35, sy + 0.25, sy + 0.4, 2.1, 2.25, M_MARBLE)

# golden standing statue (front-right, in the garden) on a pedestal
sx, sy = -17.0, 5.5
box("ag_stat2_ped", sx - 0.8, sx + 0.8, sy - 0.8, sy + 0.8, 0.05, 1.6, M_WHITE)
box("ag_stat2_ped2", sx - 0.9, sx + 0.9, sy - 0.9, sy + 0.9, 1.6, 1.75, M_WHITE)
lathe("ag_stat2_body", [(0.0, 1.75), (0.32, 1.78), (0.26, 2.7), (0.3, 3.2), (0.24, 3.5), (0.1, 3.6), (0.0, 3.62)], 10, M_GOLD, sx, sy)
lathe("ag_stat2_head", [(0.0, 3.6), (0.12, 3.65), (0.14, 3.78), (0.1, 3.9), (0.0, 3.94)], 8, M_GOLD, sx, sy)
box("ag_stat2_arm", sx - 0.32, sx - 0.2, sy - 0.08, sy + 0.08, 3.1, 3.75, M_GOLD)

# guard booth with yellow canopy on the median, in front of the pier
bx, by = 0.0, 4.6
box("ag_booth", bx - 0.75, bx + 0.75, by - 0.75, by + 0.75, 0.18, 2.3, M_CREAM)
box("ag_booth_win", bx - 0.77, bx + 0.77, by - 0.6, by + 0.6, 1.1, 1.9, M_GLASS)
box("ag_booth_win2", bx - 0.6, bx + 0.6, by - 0.77, by + 0.77, 1.1, 1.9, M_GLASS)
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=1.35, radius2=0.05, depth=0.6)
for v in bm.verts:
    v.co = Matrix.Rotation(math.radians(45), 3, "Z") @ v.co
    v.co += Vector((bx, by, 2.6))
mesh_from_bm("ag_booth_roof", bm, M_YELLOW)

# boom barriers (raised) on both lanes, front side
for s in (-1, 1):
    px = s * (PIER + 0.45)
    py = 3.0
    box("ag_boom_post", px - 0.2, px + 0.2, py - 0.2, py + 0.2, 0.18, 1.1, M_YELLOW)
    box("ag_boom_cap", px - 0.22, px + 0.22, py - 0.22, py + 0.22, 1.1, 1.18, M_METAL)
    L = 5.0
    ang = math.radians(72)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = (v.co.x + 0.5) * L; v.co.y *= 0.08; v.co.z *= 0.1
    nseg = 6
    me_ = bpy.data.meshes.new("boom"); bm.to_mesh(me_); bm.free()
    ob = bpy.data.objects.new("ag_boom", me_)
    link(ob)
    me_.materials.append(M_RED); me_.materials.append(M_WHITE)
    me_.transform(Matrix.Translation((px, py, 1.05)) @ Matrix.Rotation(ang * s, 4, "Y") @ Matrix.Scale(-s, 4, (1, 0, 0)) if False else
                  Matrix.Translation((px, py, 1.05)) @ Matrix.Rotation(-ang if s > 0 else ang, 4, "Y") @ Matrix.Rotation(0 if s > 0 else math.pi, 4, "Z"))
    # stripes as small white boxes along the boom
    for k in range(1, nseg, 2):
        t0, t1 = k * L / nseg, (k + 1) * L / nseg
        sb = box("ag_boom_stripe", t0, t1, -0.085, 0.085, -0.105, 0.105, M_WHITE)
        sb.data.transform(Matrix.Translation((px, py, 1.05)) @ Matrix.Rotation(-ang if s > 0 else ang, 4, "Y") @ Matrix.Rotation(0 if s > 0 else math.pi, 4, "Z"))

# steel gate leaves swung open on the campus side (hinged at the jambs, against the arch walls' line)
for s in (-1, 1):
    for hx, sgn in ((s * (PIER + 0.65), 1), (s * (XJ - 0.65), 1)):
        box("ag_gate_leaf", hx - 0.06, hx + 0.06, -D - 3.4, -D - 0.2, 0.05, 2.4, M_LOUVER, tile=(1.2, 1.2))
        box("ag_gate_wheel", hx - 0.1, hx + 0.1, -D - 3.3, -D - 3.1, 0.0, 0.12, M_DARK)

# security cabin behind the right arch (campus side), blue metal roof
cx0, cx1, cy0, cy1 = 10.0, 13.8, -7.4, -4.6
box("ag_cabin", cx0, cx1, cy0, cy1, 0.0, 2.6, M_CREAM)
box("ag_cabin_win", cx0 - 0.02, cx1 + 0.02, cy0 + 0.5, cy1 - 0.5, 1.0, 1.9, M_GLASS)
box("ag_cabin_win2", cx0 + 0.4, cx1 - 1.4, cy0 - 0.02, cy1 + 0.02, 1.0, 1.9, M_GLASS)
box("ag_cabin_door", cx1 - 1.2, cx1 - 0.4, cy1, cy1 + 0.02, 0.0, 2.1, M_LOUVER)
prism_xz("ag_cabin_roof", [(cx0 - 0.5, 2.6), (cx1 + 0.5, 2.6), (cx1 + 0.5, 2.68), ((cx0 + cx1) / 2, 3.2), (cx0 - 0.5, 2.68)],
         cy0 - 0.5, cy1 + 0.5, M_BLUEROOF)

# yellow barricades (parked beside the median, outside the lanes' centre)
for s in (-1, 1):
    bx = s * 14.0
    for k in range(2):
        by = 6.5 + k * 0.0
        x0 = bx - 1.0 + k * 0.0
        box("ag_barr_top", bx - 1.0, bx + 1.0, by - 0.04, by + 0.04, 0.85, 1.05, M_YELLOW)
        box("ag_barr_mid", bx - 1.0, bx + 1.0, by - 0.04, by + 0.04, 0.4, 0.55, M_YELLOW)
        for lx in (bx - 0.95, bx + 0.95):
            box("ag_barr_leg", lx - 0.04, lx + 0.04, by - 0.3, by + 0.3, 0.05, 1.05, M_YELLOW)
        break

# ----------------------------------------------------------------------------------------------------------------
# join + export
# ----------------------------------------------------------------------------------------------------------------
meshes = [o for o in OBJS if o.type == "MESH" and o.name in bpy.data.objects]
for o in meshes:
    if not o.data.uv_layers:
        box_uv(o)
    # unify UV layer name so join keeps them together
    o.data.uv_layers.active.name = "UVMap"
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.join()
gate = bpy.context.view_layer.objects.active
gate.name = "SRM_Arch_Gate"
bpy.ops.object.shade_flat() if hasattr(bpy.ops.object, "shade_flat") else None

# --- anchor: centre of the divided entrance driveway (OSM ways 188574995 out / 1548540070 in) that leaves the
# NH service road / GST Road at Potheri, 25 m in from its mid-point, so a ~20 m paved forecourt lies in front.
ROT = math.atan2(36.0, 71.0)               # local +Y (front) points NNW towards GST Road
MID = (-277.0, 300.0)
AX = MID[0] - 25.0 * math.sin(ROT)
AY = MID[1] + 25.0 * math.cos(ROT)

colliders = [
    [0.0, 0.0, 0.0, PIER + 0.62, D + 0.75, 12.5],                     # central pier incl. columns
    [-(XJ + XT) / 2 + 0.31, 0.0, 0.0, TW / 2 + 0.31, DT + 0.75, 14.6],   # left tower incl. jamb columns
    [(XJ + XT) / 2 - 0.31, 0.0, 0.0, TW / 2 + 0.31, DT + 0.75, 14.6],    # right tower
    [-(XT + 23.0) / 2, 0.0, 0.0, (23.0 - XT) / 2, 0.45, 1.7],          # left compound wall
    [(XT + 23.0) / 2, 0.0, 0.0, (23.0 - XT) / 2, 0.45, 1.7],           # right compound wall
    [0.0, 4.6, 0.0, 0.8, 0.8, 3.0],                                     # guard booth on median
    [(cx0 + cx1) / 2, (cy0 + cy1) / 2, 0.0, (cx1 - cx0) / 2, (cy1 - cy0) / 2, 3.2],  # security cabin
    [15.0, 4.5, 0.0, 1.0, 1.0, 3.2],                                    # white statue
    [-17.0, 5.5, 0.0, 0.9, 0.9, 3.9],                                   # gold statue
]

refs = [
    "https://www.youtube.com/watch?v=jCl_oL1warU",
    "https://www.youtube.com/watch?v=yO0SQ4LSdgA",
    "https://www.youtube.com/watch?v=-U6KZii3zec",
    "https://www.youtube.com/watch?v=utRH1siNVik",
    "https://www.openstreetmap.org/way/188574995",
    "https://www.openstreetmap.org/way/1548540070",
]
notes = ("Twin-arch pink/white main entrance arch of SRM IST Kattankulathur. Location not in OSM: placed spanning the "
         "divided campus driveway (OSM ways 188574995 out / 1548540070 in) that leaves the NH service road / GST Road at "
         "Potheri on the NW edge of campus, ~25 m in from the road so a forecourt lies in front; arches are centred on the "
         "two one-way lanes (local x = +/-5.25; in-lane +X, out-lane -X). Local +Y faces GST Road. Exact position along the "
         "driveway is an estimate (+/- 20 m). Dimensions estimated from people/vehicles in video frames. Tamil text uses "
         "the OSM name:ta of the institute (real wording unverified). Lanes are passable; median island under the pier.")

if "--no-export" not in sys.argv:
    export([gate], LID, "SRM Arch Gate", (AX, AY, ROT), colliders, [], notes, refs)
print("ANCHOR", AX, AY, ROT)

# ----------------------------------------------------------------------------------------------------------------
# previews
# ----------------------------------------------------------------------------------------------------------------
if "--previews" in sys.argv:
    bpy.context.scene.view_settings.exposure = -0.9
    render_previews(LID, PREV, dist=42.0, target_z=6.5)
    sc = bpy.context.scene
    cam = sc.camera
    extra = {"ref_front_oblique": ((15.0, 30.0, 1.7), (-3.0, 0.0, 6.5), 30),   # like the timelapse view
             "ref_front_straight": ((3.0, 34.0, 1.6), (0.0, 0.0, 6.5), 32),
             "ref_back_low": ((3.0, -11.0, 1.5), (1.0, 0.0, 8.5), 18)}
    for k, (loc, tgt, lens) in extra.items():
        cam.location = loc
        cam.data.lens = lens
        cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(PREV, f"{LID}_{k}.png")
        bpy.ops.render.render(write_still=True)
