"""
SRM Tech Park ("TP") and Tech Park 2 ("TP2") — SRM IST Kattankulathur.
Builds + exports two landmarks: tech_park, tech_park_2 (each in its own local frame).

Evidence (reference only, never used in textures): Wikimedia Commons photos of SRM Tech Park,
YouTube campus-tour / drone thumbnails & storyboards (2018-2026). See REFS below.

TP : 15 floors (+ podium / ground), ~56 m main roof, end blocks ~59 m. Symmetric south facade:
     [white end block][blue glass wing w/ white fins][red stripe][white stair core w/ diagonal stair windows]
     [YELLOW central bay: blue glass grid 1:2:1 w/ thick yellow mullions, "SRM / Tech Park" sign, red canopy, red cap] ...
     Wide granite stairs from SRM Auditorium Road up to the raised entrance terrace, "#SRM" letters at the foot.
TP2: 15 floors, ~61 m incl. crown. Orange tower, tall bronze-glass panel framed by orange piers with punched
     white-framed windows, giant elliptical entrance arch at the base, dark-brown flared crown; glass skybridge to TP (guess-ish).
"""
import bpy, bmesh, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import *

REF = os.path.join(GAME, "source_assets", "ref", "tech_park")
PREV = os.path.join(REF, "previews")
REFS = [
    "https://commons.wikimedia.org/wiki/File:Tech_Park.jpg",
    "https://commons.wikimedia.org/wiki/File:SRM_Tech_Park.jpg",
    "https://commons.wikimedia.org/wiki/File:SRM_Tech_Park_Chennai.jpg",
    "https://www.youtube.com/watch?v=jrKFGZda2CI (aerial view of Tech Park, DJI Spark)",
    "https://www.youtube.com/watch?v=KVtHvraJgMg (SRM University 4K drone view)",
    "https://www.youtube.com/watch?v=CqrdQjHMzW0 (SRM KTR vlog 2026 - Tech Park 2 exterior)",
    "https://www.youtube.com/watch?v=nP1OYbhsgus (Techpark 2.0 tour)",
    "https://www.youtube.com/watch?v=BW-yxlD-4vs (Inside Tech Park)",
    "https://www.youtube.com/watch?v=loO74CXsF6E (SRM KTR full tour 2026)",
]
FONT_DIR = "/System/Library/Fonts/Supplemental"


# ----------------------------------------------------------------------------------------------- textures
def noise(h, w, cell, amp, rng):
    """blocky-smooth value noise (upscaled random, bilinear)"""
    gh, gw = h // cell + 2, w // cell + 2
    g = rng.random((gh, gw))
    yy = np.arange(h) / cell
    xx = np.arange(w) / cell
    y0 = yy.astype(int); x0 = xx.astype(int); fy = (yy - y0)[:, None]; fx = (xx - x0)[None, :]
    a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
    return ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy - 0.5) * 2 * amp


def wall_tex(name, wall, win, px=1024, ncx=8, ncy=8, ww=0.44, wh=0.40, wv0=0.30, frame=None, fw=0.05,
             tiles=4, seed=1, lit=0.3, emit_name=None):
    rng = np.random.default_rng(seed)
    h = w = px
    cw, ch = w / ncx, h / ncy
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    cu = (xx % cw) / cw; cv = (yy % ch) / ch
    ix = (xx // cw).astype(int); iy = (yy // ch).astype(int)
    rgb = np.ones((h, w, 3)) * np.array(wall)
    n = noise(h, w, 32, 0.035, rng)[..., None] + rng.normal(0, 0.012, (h, w, 1))
    rgb = rgb * (1 + n)
    # cladding tile joints
    tu = (cu * tiles) % 1.0; tv = (cv * tiles * 1.4) % 1.0
    joint = (tu < 0.03) | (tv < 0.03)
    rgb[joint] *= 0.9
    inwin = (np.abs(cu - 0.5) < ww / 2) & (cv > wv0) & (cv < wv0 + wh)
    infr = (np.abs(cu - 0.5) < ww / 2 + fw * ww) & (cv > wv0 - fw * wh) & (cv < wv0 + wh + fw * wh)
    if frame is not None:
        rgb[infr & ~inwin] = frame
    r = rng.random((ncy, ncx))
    grad = ((cv - wv0) / wh)[..., None]
    wcol = np.array(win) * (0.75 + 0.5 * r[iy, ix][..., None]) * (0.85 + 0.35 * grad)
    blind = (rng.random((ncy, ncx)) < 0.35)[iy, ix] & (((cv - wv0) / wh) > 0.55)
    wcol[blind] = np.array([0.75, 0.75, 0.72]) * 0.6
    mull = inwin & (np.abs(cu - 0.5) < 0.012)
    rgb[inwin] = wcol[inwin]
    rgb[mull] = (frame if frame is not None else np.array(wall) * 0.6)
    img = make_image(name, rgb)
    em = None
    if emit_name:
        e = np.zeros((h, w, 3))
        on = rng.random((ncy, ncx)) < lit
        k = (0.55 + 0.45 * rng.random((ncy, ncx)))[iy, ix][..., None]
        warm = np.where((rng.random((ncy, ncx)) < 0.6)[iy, ix][..., None], [1.0, 0.82, 0.55], [0.85, 0.92, 1.0])
        m = inwin & on[iy, ix] & ~mull
        e[m] = (warm * k * 0.55)[m]
        em = make_image(emit_name, e)
    return img, em


def glass_tex(name, glass, mull, px=1024, ncx=8, ncy=8, spandrel=0.22, mw=0.035, seed=2, lit=0.25,
              emit_name=None, hmull=True, var=0.25):
    rng = np.random.default_rng(seed)
    h = w = px
    cw, ch = w / ncx, h / ncy
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    cu = (xx % cw) / cw; cv = (yy % ch) / ch
    ix = (xx // cw).astype(int); iy = (yy // ch).astype(int)
    r = rng.random((ncy, ncx))
    base = np.array(glass) * (1 - var / 2 + var * r[iy, ix][..., None])
    # broad sky/cloud reflection across the tile
    base = base * (1 + noise(h, w, 256, 0.18, rng)[..., None]) + noise(h, w, 128, 0.04, rng)[..., None]
    sp = cv < spandrel
    base[sp] *= 0.72
    rgb = base
    vm = (cu < mw) | (cu > 1 - mw)
    hm = (cv < mw * 1.2) | (cv > 1 - mw * 1.2) | (np.abs(cv - spandrel) < mw * 0.6)
    m = vm | (hm if hmull else (cv < mw))
    rgb[m] = mull
    img = make_image(name, rgb)
    em = None
    if emit_name:
        e = np.zeros((h, w, 3))
        on = (rng.random((ncy, ncx)) < lit)
        # lit panels come in runs along a floor (open-plan labs)
        on = on | np.roll(on, 1, axis=1) & (rng.random((ncy, ncx)) < 0.6)
        k = (0.5 + 0.5 * rng.random((ncy, ncx)))[iy, ix][..., None]
        sel = on[iy, ix] & ~sp & ~m
        e[sel] = (np.array([0.82, 0.9, 1.0]) * k * 0.45)[sel]
        em = make_image(emit_name, e)
    return img, em


def stair_tex(name, wall, band, px=512, seed=3):
    rng = np.random.default_rng(seed)
    h = w = px
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    u = xx / w; v = yy / h
    rgb = np.ones((h, w, 3)) * np.array(wall) * (1 + noise(h, w, 32, 0.03, rng)[..., None])
    joint = ((u * 8) % 1 < 0.03) | ((v * 6) % 1 < 0.03)
    rgb[joint] *= 0.9
    c = 0.18 + 0.45 * u
    d = (v - c) % 1.0
    m = d < 0.24
    rgb[m] = np.array(band) * (0.85 + 0.3 * (d[m] / 0.24))[..., None]
    rgb[m & (np.abs((u * 6) % 1 - 0.5) > 0.47)] = (0.7, 0.72, 0.75)
    return make_image(name, rgb)


def stone_tex(name, col, px=512, seed=4, slabs=4):
    rng = np.random.default_rng(seed)
    h = w = px
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    rgb = np.ones((h, w, 3)) * np.array(col)
    rgb *= (1 + noise(h, w, 64, 0.06, rng) + noise(h, w, 8, 0.05, rng) + rng.normal(0, 0.05, (h, w)))[..., None]
    joint = ((xx / w * slabs) % 1 < 0.012) | ((yy / h * slabs) % 1 < 0.012)
    rgb[joint] *= 0.7
    return make_image(name, rgb)


def P(name, col, *a, **k):
    """pbr() with an sRGB colour (Base Color socket is linear)"""
    if "emit" in k and k["emit"]:
        k["emit"] = tuple(c ** 2.2 for c in k["emit"])
    return pbr(name, tuple(c ** 2.2 for c in col), *a, **k)


def mat_tex(name, img, rough=0.6, metal=0.0, emit_img=None):
    m = pbr(name, (1, 1, 1), rough, metal, image=img)
    if emit_img is not None:
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = emit_img
        nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 1.0
    return m


# ----------------------------------------------------------------------------------------------- geometry builder
class Builder:
    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, pts, mat, uvm=("w", 4, 4, 0)):
        vs = [self.bm.verts.new(p) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(mat)
        # newell normal
        nx = ny = nz = 0.0
        for i, p in enumerate(pts):
            q = pts[(i + 1) % len(pts)]
            nx += (p[1] - q[1]) * (p[2] + q[2]); ny += (p[2] - q[2]) * (p[0] + q[0]); nz += (p[0] - q[0]) * (p[1] + q[1])
        L = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
        nx, ny, nz = nx / L, ny / L, nz / L
        mode = uvm[0]
        if abs(nz) > 0.7 or mode == "top":
            s = uvm[1]
            uvs = [(p[0] / s, p[1] / s) for p in pts]
        else:
            tx, ty = -ny, nx
            L = math.hypot(tx, ty) or 1; tx, ty = tx / L, ty / L
            d = [p[0] * tx + p[1] * ty for p in pts]
            dmin, dmax = min(d), max(d)
            if mode == "fit":
                flip, sv, z0 = uvm[1], uvm[2], uvm[3]
                uvs = []
                for di, p in zip(d, pts):
                    u = (di - dmin) / max(dmax - dmin, 1e-6)
                    uvs.append((1 - u if flip else u, (p[2] - z0) / sv))
            else:
                su, sv, z0 = uvm[1], uvm[2], uvm[3]
                u0 = uvm[4] if len(uvm) > 4 else 0.0
                uvs = [((di - dmin) / su + u0, (p[2] - z0) / sv) for di, p in zip(d, pts)]
        for l, uv in zip(f.loops, uvs):
            l[self.uv].uv = uv
        return f

    def box(self, x0, x1, y0, y1, z0, z1, side=None, top=None, bot=None, s=None, n=None, e=None, w=None):
        """each arg: (mat, uvmode) or None (face skipped). s/n/e/w default to side."""
        s = s if s is not None else side
        n = n if n is not None else side
        e = e if e is not None else side
        w = w if w is not None else side
        if top: self.face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], *top)
        if bot: self.face([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], *bot)
        if s: self.face([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], *s)
        if n: self.face([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], *n)
        if e: self.face([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], *e)
        if w: self.face([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], *w)

    def prism_x(self, x0, x1, prof, side, cap):
        """extrude a CCW (y,z) profile polygon along x"""
        k = len(prof)
        self.face([(x1, y, z) for y, z in prof], *cap)
        self.face([(x0, y, z) for y, z in reversed(prof)], *cap)
        for i in range(k):
            (ya, za), (yb, zb) = prof[i], prof[(i + 1) % k]
            self.face([(x0, ya, za), (x0, yb, zb), (x1, yb, zb), (x1, ya, za)], *side)

    def obj(self):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me); self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        o = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(o)
        return o


def text_obj(body, size, mat, loc, font=None, extrude=0.06, rot=(math.pi / 2, 0, 0), res=2):
    cu = bpy.data.curves.new("txt_" + body, "FONT")
    cu.body = body; cu.size = size; cu.extrude = extrude; cu.align_x = "CENTER"; cu.resolution_u = res
    if font:
        cu.font = bpy.data.fonts.load(os.path.join(FONT_DIR, font), check_existing=True)
    o = bpy.data.objects.new("txt_" + body, cu)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    mo = bpy.data.objects.new("sign_" + body.replace(" ", "_"), me)
    bpy.context.scene.collection.objects.link(mo)
    mo.matrix_world = o.matrix_world.copy()
    bpy.data.objects.remove(o, do_unlink=True)
    me.materials.clear(); me.materials.append(mat)
    return mo


def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.worlds):
        for d in list(coll):
            coll.remove(d)
    bpy.context.scene.world = bpy.data.worlds.new("w")


def night_preview(lid, dist, target_z):
    from mathutils import Vector
    sc = bpy.context.scene
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[1].default_value = 0.015
    for o in bpy.data.objects:
        if o.type == "LIGHT":
            o.data.energy = 0.0
    cam = sc.camera
    loc = (dist * 0.55, -dist * 0.8, 6.0)
    cam.location = loc
    cam.rotation_euler = (Vector((0, 0, target_z)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(PREV, f"{lid}_night.png")
    bpy.ops.render.render(write_still=True)


def tri_count(objs):
    return sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs if o.type == "MESH")


# =============================================================================================== TECH PARK (TP)
def build_tp():
    FH, Z0 = 3.5, 3.0                       # floor height, entrance level (tp_avenue stairs land at +3.0 m)
    # --- textures / materials
    wimg, wem = wall_tex("tp_wall_white", (0.9, 0.9, 0.88), (0.07, 0.15, 0.4), seed=11, emit_name="tp_wall_emit")
    yimg, _ = wall_tex("tp_wall_yellow", (0.98, 0.76, 0.0), (0.06, 0.14, 0.42), seed=11, tiles=3)
    rimg, _ = wall_tex("tp_wall_red", (0.86, 0.16, 0.26), (0.06, 0.14, 0.42), seed=11, tiles=3)
    gimg, gem = glass_tex("tp_glass_blue", (0.04, 0.12, 0.40), (0.55, 0.6, 0.66), ncx=8, ncy=8, seed=12,
                          emit_name="tp_glass_emit")
    simg = stair_tex("tp_stair_core", (0.9, 0.9, 0.88), (0.08, 0.16, 0.36))
    stimg = stone_tex("tp_granite", (0.52, 0.52, 0.5))
    M_white = mat_tex("tp_white_wall", wimg, 0.55, 0, wem)
    M_yel = mat_tex("tp_yellow_wall", yimg, 0.5, 0, wem)
    M_red = mat_tex("tp_red_wall", rimg, 0.5, 0, wem)
    M_glass = mat_tex("tp_blue_glass", gimg, 0.08, 0.55, gem)
    M_stair = mat_tex("tp_stair_core", simg, 0.5)
    M_stone = mat_tex("tp_granite", stimg, 0.75)
    M_wsolid = P("tp_white_trim", (0.9, 0.9, 0.88), 0.5)
    M_ysolid = P("tp_yellow_trim", (0.98, 0.76, 0.0), 0.45)
    M_rsolid = P("tp_red_trim", (0.78, 0.1, 0.16), 0.45)
    M_roof = P("tp_roof", (0.55, 0.54, 0.52), 0.9)
    M_metal = P("tp_metal", (0.6, 0.62, 0.64), 0.4, 0.7)
    M_dark = P("tp_door_glass", (0.05, 0.07, 0.1), 0.1, 0.6)
    M_sign = P("tp_sign", (0.95, 0.97, 1.0), 0.4, emit=(0.75, 0.85, 1.0))
    M_navy = P("tp_navy", (0.06, 0.07, 0.16), 0.35, 0.2)

    SU, SV = 20.0, 28.0                     # wall texture: 8 x 2.5 m bays, 8 x 3.5 m floors
    W = (M_white, ("w", SU, SV, Z0)); Y = (M_yel, ("w", SU, SV, Z0)); R = (M_red, ("w", SU, SV, Z0, 0.375))
    G = (M_glass, ("w", 12.0, 28.0, Z0)); RF = (M_roof, ("top", 8)); ST = (M_stone, ("w", 6, 6, 0))
    WS = (M_wsolid, ("w", 4, 4, 0)); YS = (M_ysolid, ("w", 4, 4, 0)); RS = (M_rsolid, ("w", 4, 4, 0))
    MT = (M_metal, ("w", 4, 4, 0)); STT = (M_stone, ("top", 6))

    b = Builder("tech_park")
    H = Z0 + 15 * FH + 0.6                 # 56.1 main roof
    HE = Z0 + 16 * FH + 0.6                # 59.6 end blocks (extra plant storey)
    # --- layout from the OSM footprint (local frame): recessed entrance court between the two wings
    WX, EX = -13.5, 23.0                    # recess side walls (map x ~105 / ~141)
    FY = -19.0                              # wing front line (map y ~154)
    BF = -9.6                               # recess back face (map y ~161-164)
    YF = -11.0                              # yellow bay front (tp_avenue landing at map y ~161.5)
    CX = (WX + EX) / 2                      # 4.75: centre of the recess / yellow bay
    # plinths (granite skirts) under the wings and the recess back block only - recess court left free
    b.box(-38.8, WX, FY - 0.2, 22.7, 0, Z0, side=ST, top=STT)
    b.box(EX, 38.8, FY - 0.2, 22.7, 0, Z0, side=ST, top=STT)
    b.box(WX, EX, BF - 1.7, 22.7, 0, Z0, s=ST, n=ST, top=STT)      # entrance landing strip at +3.0 m
    # main slab behind the recess
    b.box(WX, EX, BF, 22.5, Z0, H, n=W, top=RF)
    # wings: tall white end block (outer) + blue-glass section facing the street next to the recess
    for side in ("w", "e"):
        if side == "w":
            ex0, ex1, gx0, gx1 = -38.5, -26.0, -26.0, WX
        else:
            ex0, ex1, gx0, gx1 = 32.0, 38.5, EX, 32.0
        b.box(ex0, ex1, FY, 22.5, Z0, HE, side=W, top=RF)
        b.box(ex0 - 0.3, ex1 + 0.3, FY - 0.3, 22.8, HE, HE + 0.9, side=WS, top=RF)    # cornice
        b.box(gx0, gx1, FY, 22.5, Z0, H, side=W, top=RF)
        b.box(gx0 + 0.6, gx1 - 0.6, FY - 0.12, FY, Z0 + 1.0, H - 2.6, s=G, top=G, e=G, w=G)
        for i in range(5):
            fx = gx0 + 1.5 + i * (gx1 - gx0 - 3.0) / 4
            b.box(fx - 0.18, fx + 0.18, FY - 1.0, FY - 0.64, Z0, Z0 + 21.5, side=WS, top=WS)
            b.box(fx - 0.1, fx + 0.1, FY - 0.64, FY - 0.12, Z0 + 20.5, Z0 + 21.0, side=WS, top=WS)
        # red stripe on the wing corner at the recess
        rx0, rx1 = (gx1 - 1.2, gx1 + 0.3) if side == "w" else (gx0 - 0.3, gx0 + 1.2)
        b.box(rx0, rx1, FY - 0.4, FY + 1.5, Z0, H + 0.6, side=R, top=RS)
    # inside the recess: red stripes + stair cores flanking the yellow bay
    for sx in (-1, 1):
        r0, r1 = sorted((CX + sx * 13.0, CX + sx * 15.5))
        b.box(r0, r1, BF - 1.0, BF, Z0, H + 0.6, side=R, top=RS)
        c0, c1 = sorted((CX + sx * 8.0, CX + sx * 13.0))
        b.box(c0, c1, BF - 0.6, BF, Z0, H, s=(M_stair, ("fit", sx > 0, FH, Z0 + 0.4)), top=RF)
    # yellow central bay
    b.box(CX - 8, CX + 8, YF, BF, Z0, H, s=Y, e=Y, w=Y, top=RF)
    GZ0, GZ1 = Z0 + 10.6, H - 2.5
    b.box(CX - 5.5, CX + 5.5, YF - 0.1, YF, GZ0, GZ1, s=(M_glass, ("w", 16.0, 40.0, GZ0)))
    for xm in (-5.5, -2.75, 2.75, 5.5):
        b.box(CX + xm - 0.25, CX + xm + 0.25, YF - 0.45, YF - 0.1, GZ0 - 0.25, GZ1 + 0.25, s=YS, e=YS, w=YS)
    for k in range(7):
        zm = GZ0 + k * (GZ1 - GZ0) / 6
        b.box(CX - 5.75, CX + 5.75, YF - 0.42, YF - 0.1, zm - 0.25, zm + 0.25, s=YS, top=YS, bot=YS)
    # 2-storey glass entrance + pilasters + doors + red canopy (canopy is overhead, above the stair landing)
    b.box(CX - 5.5, CX + 5.5, YF - 0.1, YF, Z0, Z0 + 8.0, s=(M_glass, ("w", 6.0, 28.0, Z0)))
    for xm in (-5.5, -1.85, 1.85, 5.5):
        b.box(CX + xm - 0.35, CX + xm + 0.35, YF - 0.5, YF - 0.1, Z0, Z0 + 8.0, s=YS, e=YS, w=YS)
    for xd in (-3.7, 0.0, 3.7):
        b.box(CX + xd - 1.2, CX + xd + 1.2, YF - 0.16, YF - 0.1, Z0, Z0 + 2.6, s=(M_dark, ("w", 4, 4, 0)))
    b.box(CX - 6.5, CX + 6.5, YF - 3.2, YF, Z0 + 8.0, Z0 + 8.6, side=RS, top=RS, bot=RS)
    b.box(CX - 6.5, CX + 6.5, YF - 3.25, YF - 3.05, Z0 + 7.85, Z0 + 8.7, s=MT)
    # red sloped cap over the yellow bay
    prof = [(-3.0, H), (-3.0, H + 2.4), (YF - 2.6, H + 2.4), (YF - 2.6, H + 1.3), (YF + 0.5, H - 0.3)]
    b.prism_x(CX - 9.2, CX + 9.2, prof, RS, RS)
    # parapets of main roof
    b.box(WX, EX, 21.9, 22.5, H, H + 1.0, side=WS, top=WS)
    b.box(WX, CX - 8, BF, BF + 0.6, H, H + 1.0, side=WS, top=WS)
    b.box(CX + 8, EX, BF, BF + 0.6, H, H + 1.0, side=WS, top=WS)
    # rooftop plant: lift machine rooms, tanks, AC units, end-block equipment
    for sx in (-1, 1):
        b.box(min(CX + sx * 9, CX + sx * 13), max(CX + sx * 9, CX + sx * 13), -8.5, -1, H, H + 4.0, side=WS, top=RF)
        b.box(CX + sx * 3 - 1.0, CX + sx * 3 + 1.0, 4, 14, H, H + 1.6, side=MT, top=MT)
        ex = -32.0 if sx < 0 else 35.2
        b.box(ex - 2.5, ex + 2.5, 4, 12, HE + 0.9, HE + 3.6, side=WS, top=RF)
        b.box(ex - 1.5, ex + 1.5, -14, -9, HE + 0.9, HE + 2.3, side=MT, top=MT)
    b.box(-24, -16, 6, 12, H, H + 3.0, side=MT, top=MT)
    b.box(25, 30, 6, 12, H, H + 3.0, side=MT, top=MT)
    tp = b.obj()
    signs = [
        text_obj("SRM", 1.55, M_sign, (CX, YF - 0.5, GZ0 + 4.0), "Times New Roman Bold.ttf", 0.06),
        text_obj("Tech Park", 1.25, M_sign, (CX, YF - 0.5, GZ0 + 2.2), "Times New Roman Bold Italic.ttf", 0.06),
    ]
    objs = [tp] + signs
    # [cx, cy, rot, half_len, half_wid, height] local; recess court (x WX..EX, y < BF-1.7) left free for tp_avenue
    def cb(x0, x1, y0, y1, h):
        return [(x0 + x1) / 2, (y0 + y1) / 2, 0, (x1 - x0) / 2, (y1 - y0) / 2, h]
    colliders = [
        cb(-38.8, WX, FY - 1.0, 22.7, HE + 0.9),      # west wing
        cb(EX, 38.8, FY - 1.0, 22.7, HE + 0.9),       # east wing
        cb(WX, EX, BF - 1.7, 22.7, H + 1.0),          # recess back block + entrance landing (y >= map ~161)
    ]
    return objs, colliders


# =============================================================================================== TECH PARK 2 (TP2)
def build_tp2(bridge_x):
    FH, Z0 = 3.6, 0.9
    oimg, oem = wall_tex("tp2_wall_orange", (0.95, 0.47, 0.1), (0.16, 0.2, 0.26), ncx=8, ncy=8, ww=0.38, wh=0.4,
                         frame=(0.95, 0.94, 0.9), fw=0.12, tiles=3, seed=21, emit_name="tp2_wall_emit")
    bimg, bem = glass_tex("tp2_bronze_glass", (0.55, 0.43, 0.3), (0.42, 0.32, 0.22), ncx=16, ncy=8, spandrel=0.0,
                          mw=0.09, seed=22, emit_name="tp2_glass_emit", var=0.06, hmull=False)
    gimg, _ = glass_tex("tp2_lobby_glass", (0.12, 0.2, 0.28), (0.7, 0.72, 0.74), px=512, ncx=6, ncy=3, seed=23)
    stimg = stone_tex("tp2_granite", (0.5, 0.49, 0.47), seed=24)
    M_or = mat_tex("tp2_orange_wall", oimg, 0.55, 0, oem)
    M_br = mat_tex("tp2_bronze_glass", bimg, 0.1, 0.55, bem)
    M_lob = mat_tex("tp2_lobby_glass", gimg, 0.08, 0.5)
    M_st = mat_tex("tp2_granite", stimg, 0.75)
    M_os = P("tp2_orange_trim", (0.95, 0.47, 0.1), 0.5)
    M_crown = P("tp2_crown_brown", (0.3, 0.15, 0.08), 0.45, 0.1)
    M_white = P("tp2_white_trim", (0.92, 0.92, 0.9), 0.45)
    M_roof = P("tp2_roof", (0.55, 0.54, 0.52), 0.9)
    M_metal = P("tp2_metal", (0.6, 0.62, 0.64), 0.4, 0.7)
    M_bridge = P("tp2_bridge_glass", (0.35, 0.55, 0.6), 0.05, 0.5)
    M_sign = P("tp2_sign", (0.97, 0.97, 0.95), 0.4, emit=(0.9, 0.9, 0.85))

    SU, SV = 36.0, 8 * FH
    O = (M_or, ("w", SU, SV, Z0, 0.0)); OS = (M_os, ("w", 4, 4, 0)); BR = (M_br, ("w", 12.0, SV, Z0))
    CR = (M_crown, ("w", 4, 4, 0)); WT = (M_white, ("w", 4, 4, 0)); RF = (M_roof, ("top", 8))
    MT = (M_metal, ("w", 4, 4, 0)); ST = (M_st, ("w", 6, 6, 0)); STT = (M_st, ("top", 6))
    LB = (M_lob, ("w", 7.3, 12.0, 0))

    HX, HY = 17.5, 20.0
    H = Z0 + 16 * FH + 0.3                 # 58.8
    PX = 11.0                              # inner edge of the orange piers
    PZ0, PZ1 = 15.5, H - 7.2               # bronze panel extent
    b = Builder("tech_park_2")
    # core box (east/west orange walls; south face = recessed lobby glass, north hidden by its panel face)
    b.box(-HX, HX, -HY + 3, HY - 3, 0, H, e=O, w=O, s=LB, top=RF)
    for sy in (-1, 1):                      # south (sy=-1) and north (sy=+1) facades
        y0, y1 = sorted((sy * HY, sy * (HY - 3)))
        yf = sy * HY
        fs = "s" if sy < 0 else "n"
        for sx in (-1, 1):                  # orange piers
            x0, x1 = sorted((sx * PX, sx * HX))
            b.box(x0, x1, y0, y1, 0, H, **{fs: O}, e=O, w=O)
        # bronze panel recessed 0.6 m, framed by white trim
        yp0, yp1 = sorted((sy * (HY - 0.6), sy * (HY - 3)))
        pz0 = PZ0 if sy < 0 else 6.0
        b.box(-PX, PX, yp0, yp1, pz0, PZ1, **{fs: BR})
        b.box(-PX, PX, y0, y1, PZ1, H, **{fs: O}, bot=OS)               # top band with windows
        for x in (-PX, PX):
            b.box(x - 0.2, x + 0.2, min(yf, sy * (HY + 0.15)), max(yf, sy * (HY + 0.15)), pz0, PZ1, **{fs: WT})
        if sy > 0:
            b.box(-PX, PX, y0, y1, 0, 6.0, n=O, top=OS)                   # north base wall
    # south elliptical entrance arch (spandrel wall with opening), 1.4 m deep
    yA, yB = -HY, -HY + 1.4
    N = 24
    arch = [(PX * math.cos(math.pi * i / N), PZ0 * 0.94 * math.sin(math.pi * i / N)) for i in range(N + 1)]
    top = PZ0
    for i in range(N):
        (xa, za), (xb, zb) = arch[i], arch[i + 1]
        # front + back spandrel quads, arch soffit
        b.face([(xb, yA, zb), (xa, yA, za), (xa, yA, top), (xb, yA, top)], *OS)
        b.face([(xa, yB, za), (xb, yB, zb), (xb, yB, top), (xa, yB, top)], *OS)
        b.face([(xa, yA, za), (xb, yA, zb), (xb, yB, zb), (xa, yB, za)], *OS)
    b.box(-PX, PX, yA - 0.25, yA, PZ0 - 0.5, PZ0 + 0.2, s=WT, top=WT, bot=WT)   # white string course under panel
    # entrance steps under the arch + doors
    for k, (yy, zz) in enumerate([(-HY - 1.2, 0.15), (-HY - 0.8, 0.3), (-HY - 0.4, 0.45)]):
        b.box(-PX + 1.5, PX - 1.5, yy, -HY + 3, 0, zz, s=ST, top=STT, e=ST, w=ST)
    for xd in (-4.0, 0.0, 4.0):
        b.box(xd - 1.3, xd + 1.3, -HY + 2.95, -HY + 3.0, 0.45, 3.2, s=(M_crown, ("w", 4, 4, 0)))
    # flared dark-brown crown
    c0, c1 = H, H + 2.6
    pts_b = [(-HX, -HY), (HX, -HY), (HX, HY), (-HX, HY)]
    pts_t = [(-HX - 1.1, -HY - 1.1), (HX + 1.1, -HY - 1.1), (HX + 1.1, HY + 1.1), (-HX - 1.1, HY + 1.1)]
    for i in range(4):
        (ax, ay), (bx, by) = pts_b[i], pts_b[(i + 1) % 4]
        (cx, cy), (dx, dy) = pts_t[(i + 1) % 4], pts_t[i]
        b.face([(ax, ay, c0), (bx, by, c0), (cx, cy, c1), (dx, dy, c1)], *CR)
    b.face([(x, y, c1) for x, y in pts_t], *CR)
    b.box(-HX - 1.1, HX + 1.1, -HY - 1.1, HY + 1.1, c1, c1 + 0.9, side=CR, top=RF)
    b.box(-HX - 0.3, HX + 0.3, -HY - 0.3, HY + 0.3, c0 - 0.4, c0, side=WT)          # white line under crown
    R = c1 + 0.9
    # rooftop plant
    b.box(-6, 6, -4, 6, R, R + 3.6, side=OS, top=RF)
    b.box(8, 14, 8, 16, R, R + 2.2, side=MT, top=MT)
    b.box(-14, -8, -14, -8, R, R + 2.2, side=MT, top=MT)
    # glass skybridge to TP (floor 8)
    bz0 = Z0 + 7 * FH
    if bridge_x < -HX - 0.5:
        b.box(bridge_x, -HX, -2.0, 2.0, bz0, bz0 + 0.5, side=WT, top=WT, bot=WT)
        b.box(bridge_x, -HX, -2.0, 2.0, bz0 + 3.6, bz0 + 4.1, side=WT, top=RF, bot=WT)
        b.box(bridge_x, -HX, -1.95, 1.95, bz0 + 0.5, bz0 + 3.6, s=(M_bridge, ("w", 4, 4, 0)), n=(M_bridge, ("w", 4, 4, 0)))
        for xx in np.linspace(bridge_x, -HX, 5):
            b.box(xx - 0.1, xx + 0.1, -2.05, 2.05, bz0 + 0.5, bz0 + 3.6, s=WT, n=WT)
    tp2 = b.obj()
    sign = text_obj("TECH PARK 2", 1.7, M_sign, (0, -HY - 0.06, PZ1 + 2.4), "Arial Bold.ttf", 0.06)
    objs = [tp2, sign]
    colliders = [[0, 0, 0, HX + 0.2, HY + 0.2, H + 3.5], [0, -HY - 0.6, 0, PX - 1.5, 0.6, 0.45]]
    return objs, colliders


# =============================================================================================== main
def main():
    os.makedirs(PREV, exist_ok=True)
    only = os.environ.get("TP_ONLY", "")
    # ---------- TP
    pts, _ = osm_way(188582618)
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    # local frame: centre of footprint bbox, +X along the long south/north facades (north edge bearing)
    ax, ay = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2 + 1.0
    rot_tp = math.atan2(194.1 - 195.3, 154.8 - 79.3)
    if only in ("", "tp"):
        clear_scene()
        objs, cols = build_tp()
        print("TP tris", tri_count(objs))
        export(objs, "tech_park", "SRM Tech Park", (ax, ay, rot_tp), cols, replaces_osm_ids=[188582618],
               notes="15 floors on a +3.0 m entrance level; main roof 56.1 m, end blocks 59.6 m (+plant ~63 m). "
                     "OSM-shaped: wings front at map y~154, recessed entrance court x~105-141 with the yellow central bay "
                     "(blue glass grid, 'SRM Tech Park' sign, red canopy & sloped red cap), red stripes and diagonal-window "
                     "stair cores on the recess back face (map y~161-164). Recess court left free (stairs + #SRM by tp_avenue). "
                     "Blue glass wings w/ white fins, white end blocks. Rear/roof plant guessed. Emissive map = lit windows.",
               references=REFS)
        bpy.context.scene.view_settings.view_transform = "Standard"; bpy.context.scene.view_settings.exposure = -0.9
        render_previews("tech_park", PREV, dist=135, target_z=25)
        night_preview("tech_park", 135, 25)
    # ---------- TP2
    pts2, _ = osm_way(676318049)
    xs2 = [p[0] for p in pts2]; ys2 = [p[1] for p in pts2]
    bx, by = (min(xs2) + max(xs2)) / 2 + 0.3, (min(ys2) + max(ys2)) / 2
    rot2 = 0.0
    # TP east wall (local x = +38.5 of TP) in TP2 local coords -> skybridge length
    ex = ax + 38.5 * math.cos(rot_tp) - (by - ay) * 0 * math.sin(rot_tp)
    bridge_x = ex - bx
    if only in ("", "tp2"):
        clear_scene()
        objs, cols = build_tp2(bridge_x)
        print("TP2 tris", tri_count(objs), "bridge_x", bridge_x)
        export(objs, "tech_park_2", "Tech Park 2", (bx, by, rot2), cols, replaces_osm_ids=[676318049],
               notes="15 floors + ground, roof 58.8 m, crown to ~62 m. Orange tower, recessed bronze glass panel "
                     "between orange piers (south & north), giant elliptical entrance arch on the south face, "
                     "flared dark-brown crown. Skybridge to TP at floor 8 and 'TECH PARK 2' lettering are "
                     "low-confidence guesses; north panel guessed. Emissive map = lit windows (night).",
               references=REFS)
        bpy.context.scene.view_settings.view_transform = "Standard"; bpy.context.scene.view_settings.exposure = -0.9
        render_previews("tech_park_2", PREV, dist=120, target_z=25)
        night_preview("tech_park_2", 120, 25)


main()
