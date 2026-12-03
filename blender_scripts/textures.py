"""
Procedural PBR texture generator (runs inside Blender's Python, uses numpy).

Usage:  Blender --background --python textures.py -- <out_dir>

For every material it writes:
  <name>_albedo.jpg   sRGB base colour
  <name>_normal.jpg   OpenGL-style tangent normal map
  <name>_rm.jpg       glTF-style packed map: G = roughness, B = metalness
  <name>_emit.jpg     (facades / storefront only) lit windows for night time
Array row 0 == bottom of the image == UV v = 0 (Blender convention).
"""
import sys, os, json
import numpy as np

try:
    import bpy
except ImportError:  # allows syntax checking outside Blender
    bpy = None

RES = 1024
rng = np.random.default_rng(1337)


# --------------------------------------------------------------------------- noise helpers
def value_noise(res, cells, seed):
    """Tileable bilinear value noise in [0,1]."""
    r = np.random.default_rng(seed)
    grid = r.random((cells, cells))
    t = np.arange(res) * cells / res
    i0 = np.floor(t).astype(int)
    f = t - i0
    f = f * f * (3 - 2 * f)
    i1 = (i0 + 1) % cells
    i0 = i0 % cells
    a = grid[np.ix_(i0, i0)]
    b = grid[np.ix_(i0, i1)]
    c = grid[np.ix_(i1, i0)]
    d = grid[np.ix_(i1, i1)]
    fy = f[:, None]
    fx = f[None, :]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(res, base_cells, octaves, seed, gain=0.5):
    out = np.zeros((res, res))
    amp, tot, cells = 1.0, 0.0, base_cells
    for o in range(octaves):
        out += amp * value_noise(res, min(cells, res), seed + o * 101)
        tot += amp
        amp *= gain
        cells *= 2
    return out / tot


def fbm_rect(h, w, base_cells, octaves, seed):
    """Non-square tileable fbm via square fbm resampled."""
    n = fbm(max(h, w), base_cells, octaves, seed)
    ys = (np.arange(h) * n.shape[0] / h).astype(int)
    xs = (np.arange(w) * n.shape[1] / w).astype(int)
    return n[np.ix_(ys, xs)]


def speckle(h, w, density, seed):
    r = np.random.default_rng(seed)
    return (r.random((h, w)) < density).astype(float)


def normal_from_height(hgt, strength):
    dx = np.roll(hgt, -1, axis=1) - np.roll(hgt, 1, axis=1)
    dy = np.roll(hgt, -1, axis=0) - np.roll(hgt, 1, axis=0)
    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(hgt)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / l, ny / l, nz / l], -1) * 0.5 + 0.5


def lerp(a, b, t):
    t = np.asarray(t)
    if t.ndim == 2:
        t = t[..., None]
    return a + (np.asarray(b) - a) * t


def col(c, h, w):
    return np.ones((h, w, 3)) * np.array(c, float)


def rect_mask(h, w, x0, y0, x1, y1):
    m = np.zeros((h, w))
    m[max(0, int(y0)):max(0, int(y1)), max(0, int(x0)):max(0, int(x1))] = 1
    return m


# --------------------------------------------------------------------------- writer
OUT = None
MANIFEST = {}


def save(name, kind, arr):
    """arr: (h,w,3) floats 0..1, row 0 = bottom."""
    arr = np.clip(arr, 0, 1)
    if kind in ("normal", "rm", "emit") and arr.shape[0] >= 512 and arr.shape[1] >= 512:
        # data maps at half resolution (2x2 box filter) to keep GPU memory low
        h2, w2 = arr.shape[0] // 2 * 2, arr.shape[1] // 2 * 2
        a4 = arr[:h2, :w2]
        arr = (a4[0::2, 0::2] + a4[1::2, 0::2] + a4[0::2, 1::2] + a4[1::2, 1::2]) / 4
        if kind == "normal":
            n = arr * 2 - 1
            n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-6
            arr = n * 0.5 + 0.5
    h, w = arr.shape[:2]
    rgba = np.concatenate([arr, np.ones((h, w, 1))], -1).astype(np.float32)
    path = os.path.join(OUT, f"{name}_{kind}.jpg")
    img = bpy.data.images.new(f"{name}_{kind}", w, h, alpha=False)
    if kind != "albedo":
        img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save(filepath=path, quality=90)
    bpy.data.images.remove(img)


def save_alpha_png(name, kind, arr, alpha):
    h, w = arr.shape[:2]
    rgba = np.concatenate([np.clip(arr, 0, 1), alpha[..., None]], -1).astype(np.float32)
    path = os.path.join(OUT, f"{name}_{kind}.png")
    img = bpy.data.images.new(f"{name}_{kind}", w, h, alpha=True)
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def emit_material(name, albedo, hgt, rough, metal, nstrength, emit=None, meta=None):
    save(name, "albedo", albedo)
    save(name, "normal", normal_from_height(hgt, nstrength))
    rm = np.stack([np.ones_like(rough), rough, metal], -1)
    save(name, "rm", rm)
    if emit is not None:
        save(name, "emit", emit)
    MANIFEST[name] = dict(meta or {}, emissive=emit is not None)


# --------------------------------------------------------------------------- facades
# Every facade tile = 4 bays (u) x 4 floors (v); geometry maps an integer number of bays/floors.
def window_grid_iter(cells_x=4, cells_y=4, res=RES):
    cw, ch = res // cells_x, res // cells_y
    for j in range(cells_y):
        for i in range(cells_x):
            yield i, j, i * cw, j * ch, cw, ch


def lit_windows(seed, prob, warm=True):
    r = np.random.default_rng(seed)
    return r.random((4, 4)) < prob, r.random((4, 4))


def facade_glass(name, tint, spandrel, seed):
    h = w = RES
    r = np.random.default_rng(seed)
    alb = col(tint, h, w)
    rough = np.full((h, w), 0.06)
    metal = np.full((h, w), 0.95)
    hgt = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    lit, lv = lit_windows(seed + 5, 0.38)
    # per-panel subtle tint variation + interior hints (blinds)
    for i, j, x0, y0, cw, ch in window_grid_iter():
        v = 0.85 + r.random() * 0.3
        alb[y0:y0 + ch, x0:x0 + cw] *= v
        blinds = r.random() < 0.3
        if blinds:
            bh = int(ch * r.uniform(0.15, 0.5))
            alb[y0 + ch - bh:y0 + ch, x0:x0 + cw] = lerp(alb[y0 + ch - bh:y0 + ch, x0:x0 + cw], [0.55, 0.55, 0.52], 0.35)
        if lit[j, i]:
            warmth = [1.0, 0.82, 0.55] if lv[j, i] > 0.3 else [0.75, 0.85, 1.0]
            e = np.array(warmth) * (0.55 + 0.45 * lv[j, i])
            emit[y0 + 30:y0 + ch - 6, x0 + 6:x0 + cw - 6] = e
            if blinds:
                emit[y0 + ch - bh:y0 + ch, x0:x0 + cw] *= 0.4
    # spandrel band (opaque panel at slab level)
    sp = int(RES / 4 * 0.2)
    for j in range(4):
        y0 = j * RES // 4
        alb[y0:y0 + sp] = spandrel
        rough[y0:y0 + sp] = 0.35
        metal[y0:y0 + sp] = 0.6
        emit[y0:y0 + sp] = 0
        hgt[y0:y0 + sp] = 0.3
    # mullions
    for k in range(5):
        x = k * RES // 4
        for xx in (x - 4, x + 4):
            pass
        alb[:, max(0, x - 4):x + 4] = [0.22, 0.23, 0.25]
        rough[:, max(0, x - 4):x + 4] = 0.4
        metal[:, max(0, x - 4):x + 4] = 0.9
        hgt[:, max(0, x - 4):x + 4] = 1.0
        emit[:, max(0, x - 4):x + 4] = 0
    alb[:, -4:] = [0.22, 0.23, 0.25]
    for j in range(4):
        y = j * RES // 4
        alb[y:y + 5] = [0.2, 0.21, 0.23]
        hgt[y:y + 5] = 1.0
    grime = fbm(RES, 4, 5, seed + 9)
    alb *= (0.9 + 0.2 * grime)[..., None]
    emit_material(name, alb, hgt, rough, metal, 2.0, emit, dict(bay=3.0, floor=3.75))


def brick_pattern(h, w, px_per_m, seed, base, var):
    bw, bh, mortar = 0.215 * px_per_m, 0.065 * px_per_m, max(1, int(0.01 * px_per_m))
    r = np.random.default_rng(seed)
    y = np.arange(h)[:, None]
    x = np.arange(w)[None, :]
    row = (y // (bh + mortar)).astype(int)
    xo = x + (row % 2) * (bw / 2)
    colm = (xo // (bw + mortar)).astype(int)
    is_mortar = ((y % (bh + mortar)) < mortar) | ((xo % (bw + mortar)) < mortar)
    ids = (row * 7919 + colm * 104729) % 4096
    pal = r.random((4096, 3))
    bcol = np.array(base) + (pal[ids] - 0.5) * np.array(var)
    alb = np.where(is_mortar[..., None], np.array([0.62, 0.6, 0.56]), bcol)
    hgt = np.where(is_mortar, 0.0, 1.0)
    return alb, hgt


def facade_brick(name, base, var, frame_col, seed, bay=3.2, floor=3.2, shutters=False):
    h = w = RES
    pxm = RES / (4 * bay)
    alb, hgt = brick_pattern(h, w, pxm, seed, base, var)
    noise = fbm(RES, 6, 5, seed + 2)
    alb *= (0.82 + 0.3 * noise)[..., None]
    rough = np.full((h, w), 0.88)
    metal = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    lit, lv = lit_windows(seed + 3, 0.42)
    r = np.random.default_rng(seed + 4)
    for i, j, x0, y0, cw, ch in window_grid_iter():
        wx0, wx1 = x0 + cw * 0.27, x0 + cw * 0.73
        wy0, wy1 = y0 + ch * 0.25, y0 + ch * 0.85
        fr = 7
        # lintel and sill
        alb[int(wy1):int(wy1) + 10, int(wx0) - 6:int(wx1) + 6] = [0.75, 0.72, 0.66]
        hgt[int(wy1):int(wy1) + 10, int(wx0) - 6:int(wx1) + 6] = 1.3
        alb[int(wy0) - 9:int(wy0), int(wx0) - 8:int(wx1) + 8] = [0.72, 0.7, 0.66]
        hgt[int(wy0) - 9:int(wy0), int(wx0) - 8:int(wx1) + 8] = 1.6
        # frame
        alb[int(wy0):int(wy1), int(wx0):int(wx1)] = frame_col
        hgt[int(wy0):int(wy1), int(wx0):int(wx1)] = 0.2
        # glass (two sashes)
        gx0, gx1, gy0, gy1 = int(wx0) + fr, int(wx1) - fr, int(wy0) + fr, int(wy1) - fr
        glass = np.array([0.09, 0.11, 0.13]) * (0.8 + 0.5 * r.random())
        alb[gy0:gy1, gx0:gx1] = glass
        rough[gy0:gy1, gx0:gx1] = 0.08
        metal[gy0:gy1, gx0:gx1] = 0.5
        hgt[gy0:gy1, gx0:gx1] = -0.4
        mid = (gy0 + gy1) // 2
        alb[mid - 3:mid + 3, gx0:gx1] = frame_col
        rough[mid - 3:mid + 3, gx0:gx1] = 0.6
        metal[mid - 3:mid + 3, gx0:gx1] = 0
        if r.random() < 0.35:  # curtains
            cwid = int((gx1 - gx0) * r.uniform(0.15, 0.35))
            cc = np.array([0.7, 0.62, 0.5]) * r.uniform(0.6, 1.1)
            alb[gy0:gy1, gx0:gx0 + cwid] = cc
            alb[gy0:gy1, gx1 - cwid:gx1] = cc
            rough[gy0:gy1, gx0:gx0 + cwid] = 0.7
            rough[gy0:gy1, gx1 - cwid:gx1] = 0.7
        if shutters:
            sw = int(cw * 0.1)
            sc = [0.15, 0.25, 0.2]
            alb[int(wy0):int(wy1), int(wx0) - sw - 2:int(wx0) - 2] = sc
            alb[int(wy0):int(wy1), int(wx1) + 2:int(wx1) + sw + 2] = sc
        if lit[j, i]:
            e = np.array([1.0, 0.78, 0.5]) * (0.5 + 0.5 * lv[j, i])
            emit[gy0:gy1, gx0:gx1] = e
            emit[mid - 3:mid + 3, gx0:gx1] = 0
    # floor cornice line
    for j in range(4):
        y = j * RES // 4
        alb[y:y + 6] = [0.66, 0.63, 0.58]
        hgt[y:y + 6] = 1.4
    streak = fbm_rect(h, w, 3, 3, seed + 7)
    alb *= (0.92 + 0.12 * streak)[..., None]
    emit_material(name, alb, hgt, rough, metal, 1.5, emit, dict(bay=bay, floor=floor))


def facade_plaster(name, base, frame_col, seed, bay=3.0, floor=3.0, balcony=False):
    h = w = RES
    noise = fbm(RES, 8, 6, seed)
    alb = col(base, h, w) * (0.88 + 0.22 * noise)[..., None]
    hgt = noise * 0.3
    rough = np.full((h, w), 0.92)
    metal = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    lit, lv = lit_windows(seed + 3, 0.4)
    r = np.random.default_rng(seed + 4)
    for i, j, x0, y0, cw, ch in window_grid_iter():
        wx0, wx1 = int(x0 + cw * 0.22), int(x0 + cw * 0.78)
        wy0, wy1 = int(y0 + ch * 0.18 if balcony else y0 + ch * 0.28), int(y0 + ch * 0.86)
        alb[wy0 - 6:wy1 + 6, wx0 - 6:wx1 + 6] = frame_col
        hgt[wy0 - 6:wy1 + 6, wx0 - 6:wx1 + 6] = 0.8
        glass = np.array([0.08, 0.1, 0.12]) * (0.8 + 0.5 * r.random())
        alb[wy0:wy1, wx0:wx1] = glass
        rough[wy0:wy1, wx0:wx1] = 0.07
        metal[wy0:wy1, wx0:wx1] = 0.5
        hgt[wy0:wy1, wx0:wx1] = -0.5
        if r.random() < 0.4:
            bl = int((wy1 - wy0) * r.uniform(0.1, 0.6))
            alb[wy1 - bl:wy1, wx0:wx1] = [0.8, 0.78, 0.72]
            rough[wy1 - bl:wy1, wx0:wx1] = 0.6
            metal[wy1 - bl:wy1, wx0:wx1] = 0
        if lit[j, i]:
            emit[wy0:wy1, wx0:wx1] = np.array([1.0, 0.8, 0.55]) * (0.5 + 0.5 * lv[j, i])
        if balcony:
            # railing band in front of lower window part
            by1 = int(y0 + ch * 0.45)
            alb[y0 + 8:by1, x0 + 10:x0 + cw - 10] = [0.3, 0.31, 0.32]
            for k in range(x0 + 14, x0 + cw - 12, 10):
                alb[y0 + 8:by1, k:k + 4] = [0.2, 0.2, 0.21]
            alb[by1 - 6:by1, x0 + 10:x0 + cw - 10] = [0.15, 0.15, 0.16]
            metal[y0 + 8:by1, x0 + 10:x0 + cw - 10] = 0.7
            rough[y0 + 8:by1, x0 + 10:x0 + cw - 10] = 0.4
            hgt[y0 + 8:by1, x0 + 10:x0 + cw - 10] = 1.5
            emit[y0 + 8:by1, x0 + 10:x0 + cw - 10] *= 0.3
            alb[y0:y0 + 8, x0:x0 + cw] = [0.6, 0.6, 0.58]
            hgt[y0:y0 + 8, x0:x0 + cw] = 1.2
    streak = fbm_rect(h, w, 2, 4, seed + 7)
    alb *= (0.9 + 0.12 * streak)[..., None]
    emit_material(name, alb, hgt, rough, metal, 1.6, emit, dict(bay=bay, floor=floor))


def facade_office(name, band_col, seed):
    h = w = RES
    noise = fbm(RES, 8, 6, seed)
    alb = col(band_col, h, w) * (0.85 + 0.25 * noise)[..., None]
    hgt = np.full((h, w), 1.0)
    rough = np.full((h, w), 0.85)
    metal = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    r = np.random.default_rng(seed)
    for j in range(4):
        y0 = j * RES // 4
        wy0, wy1 = int(y0 + RES / 4 * 0.32), int(y0 + RES / 4 * 0.93)
        alb[wy0:wy1] = [0.07, 0.09, 0.11]
        rough[wy0:wy1] = 0.06
        metal[wy0:wy1] = 0.75
        hgt[wy0:wy1] = 0
        for k in range(0, RES, RES // 8):
            alb[wy0:wy1, k:k + 6] = [0.25, 0.26, 0.27]
            metal[wy0:wy1, k:k + 6] = 0.9
            rough[wy0:wy1, k:k + 6] = 0.35
            hgt[wy0:wy1, k:k + 6] = 0.5
        for k in range(8):
            x0 = k * RES // 8 + 6
            x1 = (k + 1) * RES // 8
            alb[wy0:wy1, x0:x1] *= 0.8 + 0.45 * r.random()
            if r.random() < 0.45:
                emit[wy0:wy1, x0:x1] = np.array([0.85, 0.9, 1.0]) * r.uniform(0.5, 1.0)
    streak = fbm_rect(h, w, 2, 4, seed + 7)
    alb *= (0.9 + 0.15 * streak)[..., None]
    emit_material(name, alb, hgt, rough, metal, 2.0, emit, dict(bay=3.0, floor=3.75))


def facade_siding(name, base, trim, seed):
    h = w = RES
    bay, floor = 3.0, 3.0
    pxm = RES / (4 * floor)
    y = np.arange(h)[:, None]
    board = 0.2 * pxm
    t = (y % board) / board
    hgt = np.broadcast_to(t, (h, w)).copy()
    noise = fbm(RES, 8, 5, seed)
    alb = col(base, h, w) * (0.86 + 0.18 * noise)[..., None]
    alb *= (0.82 + 0.18 * hgt)[..., None]
    rough = np.full((h, w), 0.75)
    metal = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    r = np.random.default_rng(seed + 2)
    lit, lv = lit_windows(seed + 3, 0.45)
    for i, j, x0, y0, cw, ch in window_grid_iter():
        if (i + j) % 2 == 1 and r.random() < 0.5:
            continue
        wx0, wx1 = int(x0 + cw * 0.28), int(x0 + cw * 0.72)
        wy0, wy1 = int(y0 + ch * 0.3), int(y0 + ch * 0.82)
        alb[wy0 - 10:wy1 + 10, wx0 - 10:wx1 + 10] = trim
        hgt[wy0 - 10:wy1 + 10, wx0 - 10:wx1 + 10] = 1.2
        alb[wy0:wy1, wx0:wx1] = [0.08, 0.1, 0.12]
        rough[wy0:wy1, wx0:wx1] = 0.07
        metal[wy0:wy1, wx0:wx1] = 0.4
        hgt[wy0:wy1, wx0:wx1] = 0
        mx = (wx0 + wx1) // 2
        my = (wy0 + wy1) // 2
        alb[wy0:wy1, mx - 3:mx + 3] = trim
        alb[my - 3:my + 3, wx0:wx1] = trim
        sw = int(cw * 0.09)
        alb[wy0 - 10:wy1 + 10, wx0 - 10 - sw:wx0 - 12] = np.array(trim) * 0.35
        alb[wy0 - 10:wy1 + 10, wx1 + 12:wx1 + 10 + sw] = np.array(trim) * 0.35
        if lit[j, i]:
            emit[wy0:wy1, wx0:wx1] = np.array([1.0, 0.75, 0.45]) * (0.5 + 0.5 * lv[j, i])
            emit[wy0:wy1, mx - 3:mx + 3] = 0
            emit[my - 3:my + 3, wx0:wx1] = 0
    emit_material(name, alb, hgt, rough, metal, 2.5, emit, dict(bay=bay, floor=floor))


def facade_metal(name, base, seed):
    h = w = RES
    x = np.arange(w)[None, :]
    period = RES / (4 * 4.0) * 0.2
    hgt = np.broadcast_to(0.5 + 0.5 * np.sin(x / period * 2 * np.pi), (h, w)).copy()
    noise = fbm(RES, 6, 5, seed)
    alb = col(base, h, w) * (0.8 + 0.3 * noise)[..., None] * (0.85 + 0.15 * hgt)[..., None]
    rust = fbm(RES, 12, 5, seed + 4)
    alb = lerp(alb, [0.35, 0.22, 0.14], np.clip((rust - 0.62) * 4, 0, 1) * 0.6)
    rough = 0.45 + 0.4 * noise
    metal = np.full((h, w), 0.7)
    emit = np.zeros((h, w, 3))
    # clerestory window band at top floor of tile only
    y0, y1 = int(RES * 0.8), int(RES * 0.9)
    for k in range(4):
        x0, x1 = k * RES // 4 + 20, (k + 1) * RES // 4 - 20
        alb[y0:y1, x0:x1] = [0.15, 0.17, 0.18]
        rough[y0:y1, x0:x1] = 0.2
        hgt[y0:y1, x0:x1] = 0
        if k % 2 == 0:
            emit[y0:y1, x0:x1] = [0.9, 0.95, 1.0]
    alb[:16] *= 0.6
    emit_material(name, alb, hgt, rough, metal, 1.2, emit, dict(bay=4.0, floor=4.0))


def storefront(name, seed):
    # 4 shop units across (each 6m), height 5m -> tile 24m x 5m, image 1024 x 256
    h, w = 256, RES
    pxm = h / 5.0
    noise = fbm_rect(h, w, 8, 4, seed)
    alb = col([0.55, 0.53, 0.5], h, w) * (0.85 + 0.25 * noise)[..., None]
    hgt = np.full((h, w), 1.0)
    rough = np.full((h, w), 0.8)
    metal = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    r = np.random.default_rng(seed)
    signs = [[0.6, 0.08, 0.06], [0.05, 0.2, 0.45], [0.1, 0.35, 0.15], [0.85, 0.6, 0.1], [0.12, 0.12, 0.12],
             [0.5, 0.1, 0.4], [0.9, 0.9, 0.88]]
    uw = w // 4
    for k in range(4):
        x0 = k * uw
        fx0, fx1 = x0 + 10, x0 + uw - 10
        alb[:, fx0 - 6:fx1 + 6] = [0.12, 0.12, 0.13]
        metal[:, fx0 - 6:fx1 + 6] = 0.6
        rough[:, fx0 - 6:fx1 + 6] = 0.4
        gy0, gy1 = int(0.45 * pxm), int(3.6 * pxm)
        alb[gy0:gy1, fx0:fx1] = [0.09, 0.1, 0.11]
        rough[gy0:gy1, fx0:fx1] = 0.05
        metal[gy0:gy1, fx0:fx1] = 0.4
        hgt[gy0:gy1, fx0:fx1] = 0
        # interior hints: shelves / warm light
        inner = r.random()
        for s in range(3):
            sy = gy0 + int((gy1 - gy0) * (0.25 + s * 0.25))
            alb[sy:sy + 4, fx0 + 8:fx1 - 8] = [0.25, 0.2, 0.15]
        emit[gy0:gy1, fx0:fx1] = np.array([1.0, 0.85, 0.65]) * (0.4 + 0.6 * inner)
        # door
        dx0 = fx0 + int(uw * 0.62)
        dx1 = dx0 + int(1.0 * pxm)
        alb[0:int(2.4 * pxm), dx0:dx1] = [0.06, 0.07, 0.08]
        alb[0:int(2.4 * pxm), dx0:dx0 + 4] = [0.2, 0.2, 0.2]
        alb[0:int(2.4 * pxm), dx1 - 4:dx1] = [0.2, 0.2, 0.2]
        # mullions
        for mx in np.linspace(fx0, fx1, 4)[1:-1]:
            alb[gy0:gy1, int(mx) - 2:int(mx) + 2] = [0.15, 0.15, 0.16]
            emit[gy0:gy1, int(mx) - 2:int(mx) + 2] = 0
        # sign band
        sc = signs[r.integers(len(signs))]
        sy0, sy1 = int(3.85 * pxm), int(4.6 * pxm)
        alb[sy0:sy1, fx0:fx1] = sc
        rough[sy0:sy1, fx0:fx1] = 0.35
        hgt[sy0:sy1, fx0:fx1] = 1.5
        # fake lettering
        lx = fx0 + 20
        while lx < fx1 - 30:
            lw = r.integers(6, 14)
            alb[sy0 + 8:sy1 - 8, lx:lx + lw] = [0.95, 0.95, 0.9]
            emit[sy0 + 8:sy1 - 8, lx:lx + lw] = [1.0, 0.95, 0.85]
            lx += lw + r.integers(3, 8)
    alb[0:6] = [0.3, 0.3, 0.3]
    emit_material(name, alb, hgt, rough, metal, 2.0, emit, dict(unit=6.0, height=5.0))


# --------------------------------------------------------------------------- ground & roofs
def asphalt_base(h, w, seed):
    n = fbm_rect(h, w, 8, 6, seed)
    sp = speckle(h, w, 0.08, seed + 1)
    sp2 = speckle(h, w, 0.05, seed + 2)
    alb = col([0.16, 0.16, 0.165], h, w) * (0.8 + 0.35 * n)[..., None]
    alb += sp[..., None] * 0.05 - sp2[..., None] * 0.04
    patch = fbm_rect(h, w, 3, 4, seed + 3)
    alb *= (0.96 + 0.08 * np.clip((patch - 0.55) * 4, 0, 1))[..., None]
    hgt = n * 0.5 + sp * 0.5
    rough = 0.82 + 0.1 * n
    return alb, hgt, rough


def paint(alb, rough, hgt, mask, c=(0.88, 0.88, 0.85)):
    worn = fbm(max(alb.shape[:2]), 32, 3, 77)[:alb.shape[0], :alb.shape[1]]
    m = mask * np.clip(0.55 + worn, 0, 1)
    alb[:] = lerp(alb, c, m)
    rough[:] = rough * (1 - mask) + 0.6 * mask
    hgt[:] = hgt + mask * 0.3


def road_tex(name, width_m, lanes_each_side, seed):
    # u along road (12 m per tile), v across road width (0..1 => width)
    h, w = RES, RES
    alb, hgt, rough = asphalt_base(h, w, seed)
    pv = h / width_m  # pixels per metre across
    pu = w / 12.0
    y = np.arange(h)[:, None] * np.ones((1, w))
    x = np.ones((h, 1)) * np.arange(w)[None, :]
    lw = 0.13 * pv
    c = h / 2
    yellow = (0.85, 0.65, 0.1)
    if lanes_each_side == 1:
        dash = (x % (12 * pu)) < 3 * pu
        m = (np.abs(y - c) < lw / 2) & dash
        paint(alb, rough, hgt, m.astype(float), yellow)
        # edge line by parking lane
        for e in (2.3, width_m - 2.3):
            m = np.abs(y - e * pv) < lw / 2
            paint(alb, rough, hgt, m.astype(float))
    else:
        for off in (-0.12, 0.12):
            m = np.abs(y - (c + off * pv)) < lw / 2
            paint(alb, rough, hgt, m.astype(float), yellow)
        lane = (width_m / 2 - 1.0) / lanes_each_side
        for side in (-1, 1):
            for k in range(1, lanes_each_side):
                yy = c + side * (0.3 + k * lane) * pv
                dash = (x % (12 * pu)) < 3 * pu
                m = (np.abs(y - yy) < lw / 2) & dash
                paint(alb, rough, hgt, m.astype(float))
            m = np.abs(y - (c + side * (width_m / 2 - 0.7) * pv)) < lw / 2
            paint(alb, rough, hgt, m.astype(float))
    # gutters darker
    g = np.clip(1 - np.minimum(y, h - y) / (0.6 * pv), 0, 1)
    alb *= (1 - 0.25 * g)[..., None]
    # tyre wear tracks
    emit_material(name, alb, hgt, rough, np.zeros((h, w)), 1.5, None, dict(width=width_m, length=12.0))


def crosswalk(name, seed):
    # u along road direction (4 m), v across (15 m tile)
    h, w = RES, 256
    alb, hgt, rough = asphalt_base(h, w, seed)
    pv = h / 15.0
    y = np.arange(h)[:, None] * np.ones((1, w))
    bars = ((y % (1.2 * pv)) < 0.6 * pv).astype(float)
    x = np.arange(w)[None, :] * np.ones((h, 1))
    bars *= ((x > 0.15 * w) & (x < 0.85 * w))
    paint(alb, rough, hgt, bars)
    emit_material(name, alb, hgt, rough, np.zeros((h, w)), 1.5, None, dict(across=15.0, along=4.0))


def asphalt(name, seed):
    alb, hgt, rough = asphalt_base(RES, RES, seed)
    emit_material(name, alb, hgt, rough, np.zeros((RES, RES)), 1.5, None, dict(tile=10.0))


def pavers(name, tile_m, paver_m, base, seed, joint=0.012):
    h = w = RES
    pxm = RES / tile_m
    y = np.arange(h)[:, None]
    x = np.arange(w)[None, :]
    p = paver_m * pxm
    j = max(2, joint * pxm)
    jm = ((y % p) < j) | ((x % p) < j)
    ids = ((y // p).astype(int) * 31 + (x // p).astype(int) * 17) % 997
    r = np.random.default_rng(seed)
    pv = r.random(997)
    n = fbm(RES, 16, 5, seed)
    alb = col(base, h, w) * (0.85 + 0.2 * n)[..., None] * (0.9 + 0.15 * pv[ids])[..., None]
    alb = np.where(jm[..., None], np.array(base) * 0.55, alb)
    stain = fbm(RES, 4, 4, seed + 5)
    alb *= (0.85 + 0.2 * stain)[..., None]
    hgt = np.where(jm, 0, 1.0) + n * 0.2
    rough = np.where(jm, 0.95, 0.8)
    emit_material(name, alb, hgt, rough, np.zeros((h, w)), 2.0, None, dict(tile=tile_m))


def concrete(name, base, seed):
    n = fbm(RES, 6, 7, seed)
    sp = speckle(RES, RES, 0.03, seed)
    alb = col(base, RES, RES) * (0.85 + 0.25 * n)[..., None] - sp[..., None] * 0.05
    emit_material(name, alb, n, 0.85 + 0.1 * n, np.zeros((RES, RES)), 1.0, None, dict(tile=6.0))


def grass(name, seed):
    n1 = fbm(RES, 8, 6, seed)
    n2 = fbm(RES, 64, 3, seed + 1)
    blades = speckle(RES, RES, 0.3, seed + 2)
    a = np.array([0.16, 0.25, 0.07])
    b = np.array([0.28, 0.33, 0.1])
    dry = np.array([0.38, 0.34, 0.17])
    alb = lerp(a, b, n1)
    alb = lerp(alb, dry, np.clip((fbm(RES, 3, 4, seed + 4) - 0.6) * 3, 0, 1) * 0.7)
    alb *= (0.75 + 0.35 * n2 + 0.1 * blades)[..., None]
    emit_material(name, alb, n2 + blades * 0.5, np.full((RES, RES), 0.95), np.zeros((RES, RES)), 3.0, None,
                  dict(tile=8.0))


def roof_flat(name, seed):
    h = w = RES
    n = fbm(RES, 8, 6, seed)
    gravel = speckle(h, w, 0.25, seed)
    alb = col([0.42, 0.42, 0.41], h, w) * (0.8 + 0.25 * n)[..., None] * (0.92 + 0.12 * gravel)[..., None]
    y = np.arange(h)[:, None] * np.ones((1, w))
    seam = ((y % (RES / 10 * 1.0)) < 3).astype(float)
    alb *= (1 - 0.25 * seam)[..., None]
    stain = fbm(RES, 3, 4, seed + 3)
    alb *= (0.8 + 0.3 * stain)[..., None]
    emit_material(name, alb, gravel * 0.5 + seam, np.full((h, w), 0.9), np.zeros((h, w)), 1.5, None,
                  dict(tile=10.0))


def roof_tiles(name, base, seed):
    h = w = RES
    pxm = RES / 4.0
    rowh = 0.18 * pxm
    tw = 0.33 * pxm
    y = np.arange(h)[:, None]
    x = np.arange(w)[None, :]
    row = (y // rowh).astype(int)
    xo = x + (row % 2) * tw / 2
    t = (y % rowh) / rowh
    hgt = t * 1.0
    gap = (xo % tw) < 2
    ids = (row * 131 + (xo // tw).astype(int) * 71) % 1999
    r = np.random.default_rng(seed)
    pv = r.random(1999)
    alb = col(base, h, w) * (0.75 + 0.35 * pv[ids])[..., None] * (0.7 + 0.3 * t)[..., None]
    alb = np.where(gap[..., None], np.array(base) * 0.3, alb)
    moss = fbm(RES, 6, 5, seed + 1)
    alb = lerp(alb, [0.2, 0.24, 0.12], np.clip((moss - 0.65) * 3, 0, 1) * 0.6)
    emit_material(name, alb, hgt - gap * 0.5, np.full((h, w), 0.8), np.zeros((h, w)), 3.0, None, dict(tile=4.0))


def bark(name, seed):
    h = w = 512
    x = np.arange(w)[None, :]
    n = fbm(512, 8, 5, seed)
    ridges = fbm_rect(h, w, 4, 3, seed + 1)
    ridges = np.abs(np.sin((x / w * 12 + ridges * 3) * np.pi))
    alb = col([0.24, 0.19, 0.15], h, w) * (0.6 + 0.5 * ridges)[..., None] * (0.8 + 0.3 * n)[..., None]
    a = np.full((h, w), 0.95)
    save(name, "albedo", alb)
    save(name, "normal", normal_from_height(ridges + n * 0.3, 4.0))
    save(name, "rm", np.stack([np.ones_like(a), a, np.zeros_like(a)], -1))
    MANIFEST[name] = dict(emissive=False)


def leaves(name, base, seed, conifer=False):
    """Alpha-cut leaf cluster card texture (PNG with alpha)."""
    h = w = 512
    r = np.random.default_rng(seed)
    alb = np.zeros((h, w, 3))
    alpha = np.zeros((h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = w / 2, h / 2
    n = 3200 if not conifer else 4000
    for _ in range(n):
        ang = r.uniform(0, 2 * np.pi)
        rad = min(abs(r.normal(0, 0.24)), 0.47) * w
        px, py = cx + np.cos(ang) * rad, cy + np.sin(ang) * rad
        if not (12 < px < w - 12 and 12 < py < h - 12):
            continue
        if conifer:
            L, W = r.uniform(10, 16), 1.6
        else:
            L, W = r.uniform(9, 15), r.uniform(4, 7)
        th = r.uniform(0, np.pi)
        x0, x1 = int(px - L - 1), int(px + L + 2)
        y0, y1 = int(py - L - 1), int(py + L + 2)
        sx, sy = xx[y0:y1, x0:x1] - px, yy[y0:y1, x0:x1] - py
        u = sx * np.cos(th) + sy * np.sin(th)
        v = -sx * np.sin(th) + sy * np.cos(th)
        m = (u / L) ** 2 + (v / W) ** 2 < 1
        shade = r.uniform(0.6, 1.25)
        c = np.array(base) * shade + r.normal(0, 0.02, 3)
        grad = (0.85 + 0.15 * (v / W))[..., None]
        sub = alb[y0:y1, x0:x1]
        sub[m] = (c * grad)[m]
        alpha[y0:y1, x0:x1][m] = 1
    # darker towards centre (self shadowing)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (w / 2)
    alb *= (0.65 + 0.45 * np.clip(d, 0, 1))[..., None]
    save_alpha_png(name, "albedo", alb, alpha)
    hgt = alpha * 0.5 + fbm(512, 32, 3, seed) * 0.5
    save(name, "normal", normal_from_height(hgt, 2.0))
    MANIFEST[name] = dict(emissive=False, alpha=True)


# --------------------------------------------------------------------------- main
def main():
    global OUT
    argv = sys.argv
    OUT = argv[argv.index("--") + 1] if "--" in argv else os.path.abspath("tex")
    os.makedirs(OUT, exist_ok=True)

    facade_glass("fac_glass_blue", [0.06, 0.1, 0.14], [0.12, 0.14, 0.17], 11)
    facade_glass("fac_glass_green", [0.06, 0.11, 0.1], [0.55, 0.56, 0.55], 12)
    facade_glass("fac_glass_dark", [0.04, 0.045, 0.05], [0.07, 0.07, 0.075], 13)
    facade_office("fac_office_light", [0.72, 0.7, 0.66], 21)
    facade_office("fac_office_dark", [0.32, 0.31, 0.3], 22)
    facade_brick("fac_brick_red", [0.45, 0.17, 0.11], [0.12, 0.06, 0.05], [0.9, 0.9, 0.86], 31)
    facade_brick("fac_brick_tan", [0.66, 0.53, 0.38], [0.1, 0.08, 0.06], [0.18, 0.2, 0.2], 32)
    facade_brick("fac_brick_brown", [0.33, 0.2, 0.14], [0.08, 0.05, 0.04], [0.85, 0.84, 0.8], 33, shutters=True)
    facade_plaster("fac_plaster_cream", [0.82, 0.76, 0.62], [0.9, 0.9, 0.88], 41)
    facade_plaster("fac_plaster_white", [0.85, 0.85, 0.83], [0.25, 0.26, 0.28], 42, balcony=True)
    facade_plaster("fac_plaster_terracotta", [0.72, 0.45, 0.32], [0.92, 0.9, 0.85], 43)
    facade_siding("fac_siding_white", [0.88, 0.88, 0.85], [0.97, 0.97, 0.95], 51)
    facade_siding("fac_siding_blue", [0.45, 0.55, 0.62], [0.95, 0.95, 0.93], 52)
    facade_siding("fac_siding_yellow", [0.85, 0.75, 0.48], [0.96, 0.96, 0.94], 53)
    facade_siding("fac_siding_grey", [0.55, 0.55, 0.52], [0.95, 0.95, 0.93], 54)
    facade_metal("fac_metal_grey", [0.55, 0.57, 0.58], 61)
    facade_metal("fac_metal_blue", [0.3, 0.4, 0.5], 62)
    storefront("storefront", 71)

    road_tex("road_local", 15.0, 1, 81)
    road_tex("road_arterial", 30.0, 2, 82)
    crosswalk("crosswalk", 83)
    asphalt("asphalt", 84)
    pavers("sidewalk", 4.0, 1.0, [0.6, 0.59, 0.56], 91)
    pavers("plaza", 8.0, 2.0, [0.68, 0.64, 0.58], 92)
    concrete("concrete", [0.62, 0.61, 0.58], 93)
    grass("grass", 94)
    roof_flat("roof_flat", 101)
    roof_tiles("roof_tiles_dark", [0.22, 0.21, 0.21], 102)
    roof_tiles("roof_tiles_red", [0.48, 0.2, 0.13], 103)
    bark("bark", 111)
    leaves("leaves_oak", [0.18, 0.3, 0.08], 112)
    leaves("leaves_maple", [0.25, 0.33, 0.1], 113)
    leaves("leaves_pine", [0.1, 0.2, 0.09], 114, conifer=True)

    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(MANIFEST, f, indent=1)
    print("TEXTURES DONE", len(MANIFEST))


if __name__ == "__main__":
    main()
