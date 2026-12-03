"""
Extra textures for the real-world SRM Kattankulathur map (Tamil Nadu look).
Usage: Blender -b --factory-startup --python textures_srm.py -- <tex_dir>
Reuses the generators in textures.py and appends to the same manifest.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import textures as T

out = sys.argv[sys.argv.index("--") + 1]
T.OUT = out
man_path = os.path.join(out, "manifest.json")
T.MANIFEST.update(json.load(open(man_path)))
RES = T.RES


def road_india(name, width_m, lanes, oneway, seed):
    """Indian road: white dashed lane lines, faded white edge lines, dusty shoulders."""
    h = w = RES
    alb, hgt, rough = T.asphalt_base(h, w, seed)
    alb *= 1.05
    pv, pu = h / width_m, w / 12.0
    y = np.arange(h)[:, None] * np.ones((1, w))
    x = np.ones((h, 1)) * np.arange(w)[None, :]
    lw = 0.12 * pv
    dash = (x % (12 * pu)) < 4.5 * pu
    if oneway:
        for k in range(1, lanes):
            m = (np.abs(y - k * h / lanes) < lw / 2) & dash
            T.paint(alb, rough, hgt, m.astype(float))
    else:
        m = (np.abs(y - h / 2) < lw / 2) & dash
        T.paint(alb, rough, hgt, m.astype(float))
    for e in (0.35, width_m - 0.35):
        T.paint(alb, rough, hgt, (np.abs(y - e * pv) < lw / 2).astype(float) * 0.8)
    # dust / red soil creeping in from the shoulders
    edge = np.clip(1 - np.minimum(y, h - y) / (0.9 * pv), 0, 1)
    dust = T.fbm(RES, 8, 4, seed + 9)
    alb = T.lerp(alb, [0.48, 0.36, 0.26], (edge * (0.5 + 0.5 * dust)) * 0.7)
    T.emit_material(name, alb, hgt, rough, np.zeros((h, w)), 1.5, None, dict(width=width_m, length=12.0))


def dirt(name, seed, base=(0.55, 0.36, 0.22)):
    n = T.fbm(RES, 8, 6, seed)
    pebbles = T.speckle(RES, RES, 0.06, seed + 1)
    ruts = T.fbm(RES, 3, 3, seed + 2)
    alb = T.col(base, RES, RES) * (0.75 + 0.35 * n)[..., None]
    alb *= (0.9 + 0.12 * pebbles)[..., None]
    alb = T.lerp(alb, [0.42, 0.30, 0.2], np.clip((ruts - 0.55) * 2, 0, 1) * 0.4)
    T.emit_material(name, alb, n + pebbles * 0.6, 0.92 + 0.05 * n, np.zeros((RES, RES)), 2.0, None, dict(tile=6.0))


def ground_dry(name, seed):
    """Semi-arid Tamil Nadu ground: red laterite soil with patchy dry + green grass."""
    soil = T.fbm(RES, 6, 6, seed)
    patches = T.fbm(RES, 4, 5, seed + 1)
    blades = T.speckle(RES, RES, 0.35, seed + 2)
    red = np.array([0.50, 0.33, 0.21])
    dry = np.array([0.55, 0.50, 0.30])
    green = np.array([0.22, 0.32, 0.10])
    alb = T.lerp(red * 1.0, dry, np.clip((patches - 0.35) * 2.5, 0, 1))
    alb = T.lerp(alb, green, np.clip((patches - 0.62) * 3.0, 0, 1) * 0.85)
    alb *= (0.78 + 0.3 * soil + 0.08 * blades)[..., None]
    T.emit_material(name, alb, soil * 0.6 + blades * 0.4, np.full((RES, RES), 0.95), np.zeros((RES, RES)), 2.5, None, dict(tile=14.0))


def farmland(name, seed):
    y = np.arange(RES)[:, None] * np.ones((1, RES))
    rows = 0.5 + 0.5 * np.sin(y / RES * 2 * np.pi * 24)
    n = T.fbm(RES, 6, 5, seed)
    paddy = np.array([0.24, 0.40, 0.10])
    soil = np.array([0.42, 0.30, 0.18])
    alb = T.lerp(soil, paddy, np.clip(rows * 0.8 + n * 0.4 - 0.1, 0, 1))
    alb *= (0.8 + 0.3 * n)[..., None]
    T.emit_material(name, alb, rows, np.full((RES, RES), 0.95), np.zeros((RES, RES)), 2.0, None, dict(tile=24.0))


def rail(name, seed):
    """Ballast + concrete sleepers + two steel rails. u along track (2.4 m), v across 3.2 m."""
    h, w = RES, 512
    n = T.fbm_rect(h, w, 16, 4, seed)
    stones = T.speckle(h, w, 0.5, seed + 1)
    alb = T.col([0.42, 0.40, 0.37], h, w) * (0.75 + 0.3 * n + 0.15 * stones)[..., None]
    hgt = stones * 0.5 + n * 0.3
    rough = np.full((h, w), 0.95)
    metal = np.zeros((h, w))
    pv, pu = h / 3.2, w / 2.4
    y = np.arange(h)[:, None] * np.ones((1, w))
    x = np.ones((h, 1)) * np.arange(w)[None, :]
    sleeper = ((x % (0.6 * pu)) < 0.22 * pu) & (np.abs(y - h / 2) < 1.3 * pv)
    alb[sleeper] = [0.55, 0.54, 0.52]
    hgt[sleeper] = 1.0
    for r in (-0.84, 0.84):
        m = np.abs(y - (h / 2 + r * pv)) < 0.05 * pv
        alb[m] = [0.45, 0.42, 0.40]
        rough[m] = 0.3
        metal[m] = 0.9
        hgt[m] = 1.6
        top = np.abs(y - (h / 2 + r * pv)) < 0.02 * pv
        alb[top] = [0.75, 0.75, 0.74]
    T.emit_material(name, alb, hgt, rough, metal, 2.5, None, dict(width=3.2, length=2.4))


def palm_frond(name, seed):
    """Coconut frond card: central rib + many drooping leaflets (alpha). u along frond, v across."""
    h, w = 256, 1024
    r = np.random.default_rng(seed)
    alb = np.zeros((h, w, 3)); alpha = np.zeros((h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    c = h / 2
    rib = np.abs(yy - c) < 3
    alb[rib] = [0.45, 0.42, 0.22]; alpha[rib] = 1
    for k in range(70):
        x0 = 30 + k * (w - 60) / 70
        for side in (-1, 1):
            L = (h / 2 - 6) * (0.55 + 0.45 * np.sin(np.pi * x0 / w)) * r.uniform(0.85, 1.0)
            ang = np.radians(r.uniform(28, 40))
            t = np.linspace(0, 1, 60)
            px = x0 + t * L * np.cos(ang) * 1.6
            py = c + side * t * L * np.sin(ang) * 2.0
            for xi, yi, ti in zip(px.astype(int), py.astype(int), t):
                wdt = max(1, int(3 * (1 - ti) + 1))
                y0, y1 = max(0, yi - wdt), min(h, yi + wdt)
                x1 = min(w - 1, xi)
                col = np.array([0.20, 0.34, 0.09]) * r.uniform(0.8, 1.2) * (0.85 + 0.25 * ti)
                alb[y0:y1, max(0, x1 - 2):x1 + 2] = col
                alpha[y0:y1, max(0, x1 - 2):x1 + 2] = 1
    T.save_alpha_png(name, "albedo", alb, alpha)
    T.save(name, "normal", T.normal_from_height(alpha * 0.5, 1.5))
    T.MANIFEST[name] = dict(emissive=False, alpha=True)


def weather(alb, rough, seed, strength=1.0):
    """Monsoon streaks under windows/edges, grime at the base, peeling paint patches."""
    h, w = alb.shape[:2]
    r = np.random.default_rng(seed)
    streak = T.fbm_rect(h, w, 3, 3, seed + 1)
    cols = T.fbm_rect(1, w, 24, 3, seed + 2)[0]
    vert = np.clip((cols - 0.5) * 3.0, 0, 1)[None, :] * np.linspace(0.3, 1.0, h)[:, None]   # stronger near the top
    alb *= (1 - 0.28 * strength * vert * (0.6 + 0.4 * streak))[..., None]
    base = np.clip(1 - np.arange(h) / (h * 0.08), 0, 1)[:, None] * np.ones((1, w))
    alb[:] = T.lerp(alb, [0.30, 0.24, 0.19], base * 0.55 * strength)
    peel = T.fbm(max(h, w), 10, 5, seed + 3)[:h, :w]
    m = np.clip((peel - 0.70) * 8, 0, 1) * strength
    alb[:] = T.lerp(alb, [0.62, 0.60, 0.56], m * 0.85)
    rough[:] = np.maximum(rough, m * 0.95)


def facade_indian(name, base, frame_col, seed, bay=3.0, floor=3.0, grill=True, wstrength=1.0):
    """Tamil Nadu house/flat facade: painted plaster, windows with MS grilles, louvre vents, weathering."""
    h = w = RES
    noise = T.fbm(RES, 8, 6, seed)
    alb = T.col(base, h, w) * (0.86 + 0.22 * noise)[..., None]
    hgt = noise * 0.3
    rough = np.full((h, w), 0.92)
    metal = np.zeros((h, w))
    emit = np.zeros((h, w, 3))
    lit, lv = T.lit_windows(seed + 3, 0.45)
    r = np.random.default_rng(seed + 4)
    for i, j, x0, y0, cw, ch in T.window_grid_iter():
        kind = r.random()
        if kind < 0.12:      # blank wall section with a small ventilator
            vx0, vx1 = int(x0 + cw * 0.38), int(x0 + cw * 0.62)
            vy0, vy1 = int(y0 + ch * 0.72), int(y0 + ch * 0.86)
            alb[vy0:vy1, vx0:vx1] = [0.25, 0.25, 0.25]
            for k in range(vy0, vy1, 6):
                alb[k:k + 2, vx0:vx1] = [0.7, 0.7, 0.68]
            continue
        wx0, wx1 = int(x0 + cw * (0.18 if kind > 0.7 else 0.26)), int(x0 + cw * (0.82 if kind > 0.7 else 0.74))
        wy0, wy1 = int(y0 + ch * 0.26), int(y0 + ch * 0.84)
        alb[wy0 - 7:wy1 + 7, wx0 - 7:wx1 + 7] = frame_col
        hgt[wy0 - 7:wy1 + 7, wx0 - 7:wx1 + 7] = 0.7
        glass = np.array([0.07, 0.09, 0.10]) * (0.8 + 0.6 * r.random())
        alb[wy0:wy1, wx0:wx1] = glass
        rough[wy0:wy1, wx0:wx1] = 0.1
        metal[wy0:wy1, wx0:wx1] = 0.3
        hgt[wy0:wy1, wx0:wx1] = -0.5
        if r.random() < 0.55:   # curtains / open shutters
            cc = np.array([r.uniform(.3, .9), r.uniform(.2, .8), r.uniform(.2, .7)])
            cwid = int((wx1 - wx0) * r.uniform(0.2, 0.5))
            alb[wy0:wy1, wx0:wx0 + cwid] = cc
            rough[wy0:wy1, wx0:wx0 + cwid] = 0.8
        midx = (wx0 + wx1) // 2
        alb[wy0:wy1, midx - 3:midx + 3] = frame_col
        if lit[j, i]:
            emit[wy0:wy1, wx0:wx1] = np.array([1.0, 0.85, 0.6]) * (0.45 + 0.5 * lv[j, i])
        if grill:  # mild-steel window grille: vertical bars + two rails
            gc = np.array([0.12, 0.14, 0.13]) if r.random() < 0.6 else np.array([0.55, 0.58, 0.56])
            for k in range(wx0 + 6, wx1 - 2, 11):
                alb[wy0:wy1, k:k + 3] = gc
                emit[wy0:wy1, k:k + 3] *= 0.2
                hgt[wy0:wy1, k:k + 3] = 0.6
                metal[wy0:wy1, k:k + 3] = 0.6
                rough[wy0:wy1, k:k + 3] = 0.5
            for k in (wy0 + (wy1 - wy0) // 3, wy0 + 2 * (wy1 - wy0) // 3):
                alb[k:k + 3, wx0:wx1] = gc
        # sill
        alb[wy0 - 12:wy0 - 6, wx0 - 10:wx1 + 10] = np.array(base) * 0.9
        hgt[wy0 - 12:wy0 - 6, wx0 - 10:wx1 + 10] = 1.2
    weather(alb, rough, seed + 9, wstrength)
    T.emit_material(name, alb, hgt, rough, metal, 1.6, emit, dict(bay=bay, floor=floor))


def shop_in(name, seed):
    """Row of Indian shops (4 units x 4 m, 4.2 m tall): painted sign boards + rolling shutters, some open."""
    h, w = 256, RES
    pxm = h / 4.2
    r = np.random.default_rng(seed)
    alb = T.col([0.5, 0.48, 0.45], h, w)
    hgt = np.zeros((h, w)); rough = np.full((h, w), 0.8); metal = np.zeros((h, w)); emit = np.zeros((h, w, 3))
    uw = w // 4
    SIGN = [[0.85, 0.12, 0.1], [0.95, 0.75, 0.05], [0.1, 0.35, 0.75], [0.05, 0.55, 0.25], [0.95, 0.95, 0.92], [0.55, 0.1, 0.55], [0.95, 0.45, 0.05]]
    for k in range(4):
        x0, x1 = k * uw + 4, (k + 1) * uw - 4
        sy0, sy1 = int(3.05 * pxm), int(4.1 * pxm)
        sc = np.array(SIGN[r.integers(len(SIGN))])
        alb[sy0:sy1, x0:x1] = sc
        rough[sy0:sy1, x0:x1] = 0.4
        hgt[sy0:sy1, x0:x1] = 1.0
        tc = np.array([0.98, 0.98, 0.95]) if sc.mean() < 0.6 else np.array([0.08, 0.08, 0.1])
        # two lines of "lettering": rounded blobs of varying width (reads as Tamil/English text from a distance)
        for line, (ly0, ly1) in enumerate(((sy0 + 6, sy0 + (sy1 - sy0) // 2), (sy0 + (sy1 - sy0) // 2 + 3, sy1 - 6))):
            lx = x0 + r.integers(8, 30)
            end = x1 - r.integers(8, 30)
            while lx < end:
                lw_ = r.integers(5, 16 if line == 0 else 10)
                yy, xx = np.mgrid[ly0:ly1, lx:min(lx + lw_, end)]
                cy, cx = (ly0 + ly1) / 2, lx + lw_ / 2
                m = ((yy - cy) / ((ly1 - ly0) / 2 + 1e-3)) ** 2 + ((xx - cx) / (lw_ / 2 + 1e-3)) ** 4 < 1
                sub = alb[ly0:ly1, lx:min(lx + lw_, end)]
                sub[m] = tc
                lx += lw_ + r.integers(2, 6) + (r.integers(6, 14) if r.random() < 0.18 else 0)
        emit[sy0:sy1, x0:x1] = sc * 0.35
        openshop = r.random() < 0.6
        by1 = int(2.9 * pxm)
        if openshop:
            alb[0:by1, x0:x1] = [0.18, 0.16, 0.14]
            for sh in range(3):   # shelves of colourful goods
                yy0 = int((0.5 + sh * 0.75) * pxm)
                alb[yy0:yy0 + 4, x0 + 6:x1 - 6] = [0.35, 0.28, 0.2]
                for g in range(x0 + 8, x1 - 8, 7):
                    alb[yy0 + 4:yy0 + 4 + r.integers(10, 22), g:g + 5] = r.uniform(0.2, 0.95, 3)
            emit[0:by1, x0:x1] = np.array([1.0, 0.95, 0.85]) * 0.5
            alb[by1 - 10:by1, x0:x1] = [0.35, 0.36, 0.37]      # rolled-up shutter box
            metal[by1 - 10:by1, x0:x1] = 0.6
        else:
            y = np.arange(by1)[:, None]
            rib = 0.5 + 0.5 * np.sin(y / 3.0)
            shc = np.array([0.55, 0.57, 0.58]) * (0.8 + 0.2 * r.random())
            alb[0:by1, x0:x1] = shc * (0.8 + 0.25 * rib)[..., None]
            metal[0:by1, x0:x1] = 0.6
            rough[0:by1, x0:x1] = 0.5
            hgt[0:by1, x0:x1] = rib
            rust = T.fbm_rect(by1, x1 - x0, 6, 3, seed + k)
            alb[0:by1, x0:x1] = T.lerp(alb[0:by1, x0:x1], [0.4, 0.25, 0.15], np.clip((rust - 0.6) * 3, 0, 1) * 0.6)
        alb[:, x0 - 4:x0] = [0.6, 0.58, 0.55]
    weather(alb, rough, seed + 5, 0.6)
    T.emit_material(name, alb, hgt, rough, metal, 1.6, emit, dict(unit=4.0, height=4.2))


def gopuram(name, seed):
    """Painted temple tower tier: rows of colourful stucco figures in niches."""
    h = w = 512
    r = np.random.default_rng(seed)
    alb = np.zeros((h, w, 3)); hgt = np.zeros((h, w))
    pal = [[0.85, 0.2, 0.15], [0.95, 0.75, 0.2], [0.2, 0.55, 0.85], [0.25, 0.65, 0.3], [0.95, 0.55, 0.65], [0.95, 0.95, 0.9], [0.6, 0.3, 0.7]]
    alb[:] = [0.92, 0.86, 0.72]
    rows, cols = 3, 6
    for j in range(rows):
        for i in range(cols):
            x0, y0 = i * w // cols, j * h // rows
            cw, ch = w // cols, h // rows
            alb[y0 + 6:y0 + ch - 6, x0 + 6:x0 + cw - 6] = np.array(pal[r.integers(len(pal))]) * 0.6
            yy, xx = np.mgrid[0:ch - 20, 0:cw - 24]
            fig = ((xx - (cw - 24) / 2) / ((cw - 24) / 3)) ** 2 + ((yy - (ch - 20) * 0.45) / ((ch - 20) / 2.2)) ** 2 < 1
            head = ((xx - (cw - 24) / 2) / ((cw - 24) / 7)) ** 2 + ((yy - (ch - 20) * 0.85) / ((ch - 20) / 9)) ** 2 < 1
            sub = alb[y0 + 10:y0 + ch - 10, x0 + 12:x0 + cw - 12]
            sub[fig | head] = np.array(pal[r.integers(len(pal))])
            hgt[y0 + 10:y0 + ch - 10, x0 + 12:x0 + cw - 12][fig | head] = 1
            alb[y0:y0 + 6, :] = [0.95, 0.8, 0.3]
    rough = np.full((h, w), 0.7)
    save_name = name
    T.emit_material(save_name, alb, hgt, rough, np.zeros((h, w)), 3.0, None, dict(tile=4.0))


def simple(name, color, seed, tile=4.0, stripes=None, rough_v=0.8, c2=(0.08, 0.08, 0.08)):
    n = T.fbm(512, 8, 5, seed)
    alb = T.col(color, 512, 512) * (0.88 + 0.2 * n)[..., None]
    if stripes:   # black/yellow kerb paint etc.
        x = np.arange(512)[None, :] * np.ones((512, 1))
        alb = np.where(((x // (512 / stripes)) % 2 == 0)[..., None], alb, np.array(c2) * (0.9 + 0.2 * n)[..., None])
    rough = np.full((512, 512), rough_v)
    weather(alb, rough, seed + 1, 0.5)
    T.emit_material(name, alb, n, rough, np.zeros((512, 512)), 1.0, None, dict(tile=tile))


def billboard(name, seed):
    h, w = 512, 1024
    r = np.random.default_rng(seed)
    bg = r.uniform(0.1, 0.95, 3)
    alb = T.col(bg, h, w)
    for k in range(5):  # big shapes: product, face, logo bands
        cx, cy, rx, ry = r.uniform(0, w), r.uniform(0, h), r.uniform(60, 260), r.uniform(40, 200)
        yy, xx = np.mgrid[0:h, 0:w]
        m = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 < 1
        alb[m] = r.uniform(0, 1, 3)
    alb[int(h * 0.72):int(h * 0.92), int(w * 0.05):int(w * 0.95)] = 1 - bg
    for x0 in range(int(w * 0.08), int(w * 0.9), 34):
        alb[int(h * 0.76):int(h * 0.88), x0:x0 + 24] = bg
    T.emit_material(name, alb, np.zeros((h, w)), np.full((h, w), 0.5), np.zeros((h, w)), 1.0, alb * 0.4, dict(tile=1.0))


def main():
    for k, (base, fr) in enumerate([([0.86, 0.62, 0.66], [0.92, 0.92, 0.9]), ([0.62, 0.78, 0.86], [0.95, 0.95, 0.93]),
                                    ([0.92, 0.82, 0.48], [0.4, 0.25, 0.15]), ([0.66, 0.84, 0.70], [0.95, 0.95, 0.93]),
                                    ([0.93, 0.72, 0.55], [0.96, 0.95, 0.92]), ([0.74, 0.68, 0.84], [0.95, 0.95, 0.93]),
                                    ([0.88, 0.86, 0.80], [0.35, 0.22, 0.12]), ([0.95, 0.93, 0.88], [0.20, 0.35, 0.55])]):
        facade_indian(["fac_house_pink", "fac_house_sky", "fac_house_yellow", "fac_house_mint", "fac_house_peach",
                       "fac_house_lilac", "fac_house_cream", "fac_house_white"][k], base, fr, 300 + k)
    facade_indian("fac_campus_white", [0.90, 0.89, 0.86], [0.30, 0.32, 0.36], 217, bay=3.2, floor=3.6, grill=False, wstrength=0.5)
    facade_indian("fac_flat_white", [0.92, 0.91, 0.88], [0.45, 0.47, 0.5], 218, bay=3.0, floor=3.0, grill=True, wstrength=0.7)
    for k in range(4):
        shop_in(f"shop_in_{k}", 400 + k)
    gopuram("gopuram", 410)
    simple("wall_plaster", [0.80, 0.77, 0.70], 420, tile=4.0)
    simple("kerb_paint", [0.95, 0.80, 0.10], 421, tile=1.0, stripes=2, rough_v=0.6)
    simple("gate_green", [0.12, 0.30, 0.22], 422, tile=2.0, stripes=16, rough_v=0.5)
    simple("canopy_white", [0.93, 0.93, 0.92], 423, tile=6.0)
    simple("temple_stripes", [0.72, 0.16, 0.10], 424, tile=4.0, stripes=12, c2=(0.92, 0.90, 0.84))
    simple("dome_green", [0.20, 0.52, 0.32], 425, tile=3.0, rough_v=0.4)
    for k in range(4):
        billboard(f"billboard_{k}", 430 + k)
    palm_frond("leaves_palm", 220)
    palm_frond("leaves_palm", 220)
    road_india("road_in_2lane", 7.5, 2, False, 201)
    road_india("road_in_oneway3", 10.5, 3, True, 202)
    road_india("road_in_wide", 9.0, 2, False, 203)
    dirt("dirt_red", 204)
    ground_dry("ground_dry", 205)
    farmland("farmland", 206)
    rail("railway", 207)
    # painted Indian house colours (plaster with grilled windows)
    with open(man_path, "w") as f:
        json.dump(T.MANIFEST, f, indent=1)
    print("SRM TEXTURES DONE")


main()
