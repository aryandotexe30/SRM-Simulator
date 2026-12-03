"""
Real-world map builder: SRM Institute of Science and Technology, Kattankulathur (5 km x 5 km) from OpenStreetMap.
Map data (c) OpenStreetMap contributors, ODbL.

Usage: Blender -b --factory-startup --python osm_world.py -- <game_dir>
Inputs : source_assets/osm/srm.json  (Overpass "out geom" dump)
Outputs: blender/srm.blend, web/assets/srm/world.glb, web/assets/srm/world_data.json
Coordinates: Blender metres, x = east, y = north, origin = SRM campus (12.8231 N, 80.0442 E).
"""
import bpy, sys, os, json, math, random
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

GAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Documents/Game")
SRC = os.path.join(GAME, "source_assets", "osm", "srm.json")
OUT = os.path.join(GAME, "web", "assets", "srm")
TEX = os.path.join(GAME, "web", "assets", "tex")
MANIFEST = json.load(open(os.path.join(TEX, "manifest.json")))
LAT0, LON0 = 12.8231, 80.0442
KX = 111320.0 * math.cos(math.radians(LAT0))
KY = 110574.0
HALF = 2500.0
CHUNK = 625.0
R = random.Random(12823)


def proj(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


# ----------------------------------------------------------------------------- geometry helpers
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
    if key not in BUILDERS:
        BUILDERS[key] = MB()
    return BUILDERS[key]


def tile_of(mat):
    return MANIFEST.get(mat, {}).get("tile", 8.0)


def signed_area(p):
    return 0.5 * sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))


def clean_ring(pts):
    out = []
    for p in pts:
        if not out or math.dist(p, out[-1]) > 0.05:
            out.append(p)
    if len(out) > 2 and math.dist(out[0], out[-1]) < 0.05:
        out.pop()
    return out


def fill_polygon(ring, z, mat, tile=None, ref=None):
    ring = clean_ring(ring)
    if len(ring) < 3:
        return
    t = tile or tile_of(mat)
    try:
        tris = tessellate_polygon([[Vector((p[0], p[1], z)) for p in ring]])
    except Exception:
        return
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    b = mb(*(ref or (cx, cy)), mat)
    up = signed_area(ring) > 0
    for (a, b_, c) in tris:
        tri = [ring[a], ring[b_], ring[c]]
        # make faces point up
        cr = (tri[1][0] - tri[0][0]) * (tri[2][1] - tri[0][1]) - (tri[1][1] - tri[0][1]) * (tri[2][0] - tri[0][0])
        if cr < 0:
            tri = [tri[0], tri[2], tri[1]]
        b.poly([(p[0], p[1], z) for p in tri], [(p[0] / t, p[1] / t) for p in tri])


def wall(p0, p1, z0, z1, mat, u0, u1, v0, v1, ref):
    pts = [(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)]
    mb(ref[0], ref[1], mat).poly(pts, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def strip(pts, width, z, mat, u_len=12.0, world_uv=False, ref=None):
    """Road / rail / river ribbon along a polyline with mitred joints. v spans 0..1 across."""
    pts = clean_ring(pts) if len(pts) > 2 else pts
    if len(pts) < 2:
        return
    hw = width / 2
    offs = []
    n = len(pts)
    for i in range(n):
        if i == 0:
            d = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        elif i == n - 1:
            d = (pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
        else:
            d1 = (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
            d2 = (pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            l1, l2 = math.hypot(*d1) or 1, math.hypot(*d2) or 1
            d = (d1[0] / l1 + d2[0] / l2, d1[1] / l1 + d2[1] / l2)
        l = math.hypot(*d) or 1
        nx, ny = -d[1] / l, d[0] / l
        scale = 1.0
        if 0 < i < n - 1:
            d1 = (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
            l1 = math.hypot(*d1) or 1
            cosang = (nx * -d1[1] / l1 + ny * d1[0] / l1)
            scale = min(2.0, 1 / max(0.3, abs(cosang)))
        offs.append((nx * hw * scale, ny * hw * scale))
    acc = 0.0
    t = tile_of(mat)
    for i in range(n - 1):
        a, b = pts[i], pts[i + 1]
        seg = math.dist(a, b)
        oa, ob = offs[i], offs[i + 1]
        q = [(a[0] - oa[0], a[1] - oa[1], z), (b[0] - ob[0], b[1] - ob[1], z), (b[0] + ob[0], b[1] + ob[1], z), (a[0] + oa[0], a[1] + oa[1], z)]
        if world_uv:
            uv = [(p[0] / t, p[1] / t) for p in q]
        else:
            uv = [(acc / u_len, 0), ((acc + seg) / u_len, 0), ((acc + seg) / u_len, 1), (acc / u_len, 1)]
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        mb(*(ref or m), mat).poly(q, uv)
        acc += seg


def dist_point_seg(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]
    l2 = ax * ax + ay * ay
    t = 0 if l2 == 0 else max(0, min(1, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / l2))
    return math.hypot(p[0] - a[0] - t * ax, p[1] - a[1] - t * ay)


def point_in_poly(p, poly):
    x, y = p
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def convex_hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def min_area_rect(pts):
    """Minimum-area oriented rectangle -> (cx, cy, angle, half_len, half_wid)."""
    hull = convex_hull([(round(p[0], 3), round(p[1], 3)) for p in pts])
    best = None
    for i in range(len(hull)):
        a, b = hull[i], hull[(i + 1) % len(hull)]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        c, s = math.cos(ang), math.sin(ang)
        us = [p[0] * c + p[1] * s for p in hull]
        vs = [-p[0] * s + p[1] * c for p in hull]
        area = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or area < best[0]:
            um, vm = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
            best = (area, um * c - vm * s, um * s + vm * c, ang, (max(us) - min(us)) / 2, (max(vs) - min(vs)) / 2)
    return best[1:]


class Grid:
    """Spatial hash of items with bounding boxes (for overlap tests)."""
    def __init__(self, cell=40.0):
        self.cell, self.d = cell, {}

    def add(self, bbox, item):
        c = self.cell
        for i in range(int(bbox[0] // c), int(bbox[2] // c) + 1):
            for j in range(int(bbox[1] // c), int(bbox[3] // c) + 1):
                self.d.setdefault((i, j), []).append(item)

    def query(self, x, y, r=0):
        c = self.cell
        seen = set()
        for i in range(int((x - r) // c), int((x + r) // c) + 1):
            for j in range(int((y - r) // c), int((y + r) // c) + 1):
                for it in self.d.get((i, j), []):
                    if id(it) not in seen:
                        seen.add(id(it))
                        yield it


def clip_polyline(pts, lim=HALF):
    """Clip a polyline to the square [-lim, lim]^2 -> list of pieces (Liang-Barsky per segment)."""
    pieces, cur = [], []
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        t0, t1, ok = 0.0, 1.0, True
        for p_, q_ in ((-dx, x0 + lim), (dx, lim - x0), (-dy, y0 + lim), (dy, lim - y0)):
            if abs(p_) < 1e-12:
                if q_ < 0:
                    ok = False
                    break
                continue
            r = q_ / p_
            if p_ < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                ok = False
                break
        if not ok:
            if cur:
                pieces.append(cur)
                cur = []
            continue
        a = (x0 + dx * t0, y0 + dy * t0)
        b = (x0 + dx * t1, y0 + dy * t1)
        if not cur:
            cur = [a]
        elif math.dist(cur[-1], a) > 0.01:
            pieces.append(cur)
            cur = [a]
        cur.append(b)
        if t1 < 1.0:
            pieces.append(cur)
            cur = []
    if cur:
        pieces.append(cur)
    return [p for p in pieces if len(p) >= 2]


def inside(p, lim=HALF):
    return abs(p[0]) <= lim and abs(p[1]) <= lim


# ----------------------------------------------------------------------------- load OSM
raw = json.load(open(SRC))["elements"]
ways, rels, nodes = [], [], []
for e in raw:
    if e["type"] == "way" and "geometry" in e:
        e["pts"] = [proj(g["lat"], g["lon"]) for g in e["geometry"] if g]
        ways.append(e)
    elif e["type"] == "relation":
        rels.append(e)
    elif e["type"] == "node":
        e["pt"] = proj(e["lat"], e["lon"])
        nodes.append(e)


def rel_outer_rings(r):
    rings = []
    for m in r.get("members", []):
        if m.get("type") == "way" and m.get("role", "outer") in ("outer", "") and m.get("geometry"):
            rings.append([proj(g["lat"], g["lon"]) for g in m["geometry"] if g])
    return rings


ROAD = {   # class: (width, material, z, speed m/s, drivable)
    "trunk": (10.5, "road_in_oneway3", 0.060, 16, True), "trunk_link": (6.5, "road_in_2lane", 0.055, 10, True),
    "primary": (10.0, "road_in_wide", 0.055, 14, True), "primary_link": (6.5, "road_in_2lane", 0.052, 10, True),
    "secondary": (9.0, "road_in_wide", 0.050, 13, True), "secondary_link": (6.0, "road_in_2lane", 0.048, 10, True),
    "tertiary": (7.5, "road_in_2lane", 0.045, 11, True), "tertiary_link": (6.0, "road_in_2lane", 0.044, 9, True),
    "unclassified": (6.0, "asphalt", 0.040, 9, True), "road": (6.0, "asphalt", 0.040, 9, True),
    "residential": (5.5, "asphalt", 0.035, 7, True), "living_street": (4.5, "asphalt", 0.033, 5, True),
    "service": (4.0, "asphalt", 0.030, 5, True), "track": (3.2, "dirt_red", 0.025, 4, False),
    "path": (1.6, "dirt_red", 0.022, 0, False), "footway": (2.0, "plaza", 0.024, 0, False),
    "pedestrian": (4.0, "plaza", 0.026, 0, False), "cycleway": (2.0, "plaza", 0.024, 0, False),
}

DATA = dict(kind="osm", half=HALF, origin=[LAT0, LON0], attribution="Map data (c) OpenStreetMap contributors (ODbL)",
            buildings=[], trees=[], lamps=[], tlights=[], cars=[], benches=[], water=[], parks=[],
            roads=[], rail=[], landuse=[], labels=[], areas=[], graph=dict(nodes=[], edges=[]), spawn=None)

# areas (named polygons, e.g. the SRM campus) for HUD place names
campus_polys = []
for e in ways + rels:
    t = e.get("tags", {})
    if t.get("amenity") in ("university", "college", "school", "hospital") or t.get("landuse") == "education":
        rings = [e["pts"]] if e["type"] == "way" else rel_outer_rings(e)
        for ring in rings:
            if len(ring) >= 3:
                if t.get("name"):
                    DATA["areas"].append([t["name"], [[round(p[0], 1), round(-p[1], 1)] for p in ring]])
                if "SRM" in t.get("name", "") or t.get("amenity") == "university":
                    campus_polys.append(ring)


def in_campus(p):
    return any(point_in_poly(p, poly) for poly in campus_polys)


# ----------------------------------------------------------------------------- ground, landuse, water
LAND_MAT = {"farmland": "farmland", "meadow": "farmland", "orchard": "farmland", "plant_nursery": "farmland",
            "grass": "grass", "recreation_ground": "grass", "village_green": "grass", "cemetery": "grass",
            "park": "grass", "pitch": "grass", "stadium": "grass", "garden": "grass", "playground": "dirt_red",
            "sports_centre": "grass", "industrial": "concrete", "commercial": "concrete", "retail": "concrete",
            "parking": "asphalt", "railway": "dirt_red", "construction": "dirt_red", "brownfield": "dirt_red",
            "forest": "ground_dry", "wood": "ground_dry", "scrub": "ground_dry", "grassland": "grass", "wetland": "grass"}
water_polys = []
tree_zones = []
for e in ways + rels:
    t = e.get("tags", {})
    rings = [e["pts"]] if e["type"] == "way" else rel_outer_rings(e)
    kind = t.get("landuse") or t.get("leisure") or t.get("natural") or (t.get("amenity") if t.get("amenity") == "parking" else None)
    is_water = t.get("natural") == "water" or t.get("landuse") in ("reservoir", "basin") or t.get("waterway") == "riverbank"
    for ring in rings:
        if len(ring) < 3 or math.dist(ring[0], ring[-1]) > 1.0:
            continue
        if not any(inside(p) for p in ring):
            continue
        if is_water:
            water_polys.append(ring)
            fill_polygon(ring, 0.012, "dirt_red")
            DATA["water"].append([[round(p[0], 1), round(-p[1], 1)] for p in ring])
            continue
        if kind in LAND_MAT:
            z = {"asphalt": 0.02, "concrete": 0.012}.get(LAND_MAT[kind], 0.008)
            fill_polygon(ring, z, LAND_MAT[kind])
            DATA["landuse"].append([LAND_MAT[kind], [[round(p[0], 1), round(-p[1], 1)] for p in ring]])
            if kind in ("forest", "wood", "scrub", "park", "garden", "grassland", "orchard"):
                tree_zones.append((ring, {"forest": 0.012, "wood": 0.012, "scrub": 0.004, "orchard": 0.01}.get(kind, 0.003)))

# waterways (lines)
for e in ways:
    t = e.get("tags", {})
    ww = t.get("waterway")
    if ww in ("river", "canal", "stream", "drain", "ditch"):
        w = {"river": 14, "canal": 7, "stream": 3.5, "drain": 2.0, "ditch": 1.5}[ww]
        for piece in clip_polyline(e["pts"]):
            strip(piece, w + 2.0, 0.010, "dirt_red", world_uv=True)
            DATA["roads"].append([[[round(p[0], 1), round(-p[1], 1)] for p in piece], w, "water", t.get("name", "")])

# ----------------------------------------------------------------------------- roads, rail
road_segments = Grid(30.0)
drive_ways = []
for k, e in enumerate(ways):
    t = e.get("tags", {})
    hw = t.get("highway")
    if hw in ROAD and t.get("area") != "yes":
        w, mat, z, spd, drivable = ROAD[hw]
        if t.get("lanes", "").isdigit() and hw not in ("trunk",):
            w = max(w, int(t["lanes"]) * 3.3 + 0.8)
        z += (k % 5) * 0.0015
        for piece in clip_polyline(e["pts"]):
            strip(piece, w, z, mat, world_uv=(mat in ("asphalt", "dirt_red", "plaza")))
            if hw in ("residential", "unclassified", "living_street", "tertiary", "service"):   # dusty shoulders
                strip(piece, w + 2.2, 0.016, "dirt_red", world_uv=True)
            for i in range(len(piece) - 1):
                a, b = piece[i], piece[i + 1]
                road_segments.add((min(a[0], b[0]) - w, min(a[1], b[1]) - w, max(a[0], b[0]) + w, max(a[1], b[1]) + w), (a, b, w))
            DATA["roads"].append([[[round(p[0], 1), round(-p[1], 1)] for p in piece], round(w, 1), hw, t.get("name", "")])
        if drivable:
            drive_ways.append((e, w, hw, spd))
    elif t.get("railway") == "rail":
        for piece in clip_polyline(e["pts"]):
          strip(piece, 3.2, 0.07, "railway", u_len=2.4)
          strip(piece, 6.0, 0.018, "dirt_red", world_uv=True)
          DATA["rail"].append([[round(p[0], 1), round(-p[1], 1)] for p in piece])
          for i in range(len(piece) - 1):
            a, b = piece[i], piece[i + 1]
            road_segments.add((min(a[0], b[0]) - 4, min(a[1], b[1]) - 4, max(a[0], b[0]) + 4, max(a[1], b[1]) + 4), (a, b, 5.0))
    elif t.get("railway") == "platform" and len(e["pts"]) >= 3 and math.dist(e["pts"][0], e["pts"][-1]) < 1:
        fill_polygon(e["pts"], 0.9, "concrete")


def near_road(p, clearance):
    for (a, b, w) in road_segments.query(p[0], p[1], 20):
        if dist_point_seg(p, a, b) < w / 2 + clearance:
            return True
    return False


# ----------------------------------------------------------------------------- buildings (Tamil Nadu architecture kit)
occupied = Grid(30.0)
HOUSE_MATS = ["fac_house_pink", "fac_house_sky", "fac_house_yellow", "fac_house_mint", "fac_house_peach", "fac_house_lilac",
              "fac_house_cream", "fac_house_white"]
HOUSE_W = [2, 2, 2, 1.5, 2, 1, 2.5, 2.5]
SHOP_MATS = ["shop_in_0", "shop_in_1", "shop_in_2", "shop_in_3"]
DATA["poles"], DATA["wires"], DATA["scooters"], DATA["billboards"] = [], [], [], []

# hand-built landmarks: suppress the OSM footprints they replace and keep their plots clear
import glob
LANDMARK_DIR = os.path.join(OUT, "landmarks")
LANDMARKS = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(LANDMARK_DIR, "*.json"))) if not f.endswith("index.json")]
REPLACED_OSM = set(i for lm in LANDMARKS for i in lm.get("replaces_osm_ids", []))
for lm in LANDMARKS:
    ax, ay, rot = lm["anchor"]
    for (cx, cy, crot, hl, hw, h) in lm["colliders"]:
        wx = ax + cx * math.cos(rot) - cy * math.sin(rot)
        wy = ay + cx * math.sin(rot) + cy * math.cos(rot)
        r_ = math.hypot(hl, hw) + 2.0
        occupied.add((wx - r_, wy - r_, wx + r_, wy + r_), (wx, wy, r_))
json.dump([lm["id"] for lm in LANDMARKS], open(os.path.join(LANDMARK_DIR, "index.json"), "w"))
print("LANDMARKS", [lm["id"] for lm in LANDMARKS], "replacing OSM", sorted(REPLACED_OSM))


def unit(dx, dy):
    l = math.hypot(dx, dy) or 1.0
    return dx / l, dy / l


def flat_quad(pts, z, mat, ref, up=True, tile=None):
    """Horizontal polygon at height z (convex, few points) facing up or down."""
    cr = (pts[1][0] - pts[0][0]) * (pts[2][1] - pts[0][1]) - (pts[1][1] - pts[0][1]) * (pts[2][0] - pts[0][0])
    if (cr > 0) != up:
        pts = list(reversed(pts))
    t = tile or tile_of(mat)
    mb(ref[0], ref[1], mat).poly([(p[0], p[1], z) for p in pts], [(p[0] / t, p[1] / t) for p in pts])


def box_at(cx, cy, ang, hl, hw, z0, z1, mat, ref, top_mat=None, bottom=False, ends=True):
    c, s_ = math.cos(ang), math.sin(ang)
    pts = [(cx + c * u - s_ * v, cy + s_ * u + c * v) for (u, v) in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw))]
    if signed_area(pts) < 0:
        pts.reverse()
    t = tile_of(mat)
    for i in range(4):
        p0, p1 = pts[i], pts[(i + 1) % 4]
        L = math.dist(p0, p1)
        if not ends and L < 2 * min(hl, hw) + 1e-3:
            continue
        wall(p0, p1, z0, z1, mat, 0, L / t, z0 / t, z1 / t, ref)
    flat_quad(pts, z1, top_mat or mat, ref)
    if bottom:
        flat_quad(pts, z0, mat, ref, up=False)
    return pts


def slab(p0, p1, z, depth, thick, mat, ref, inset=0.05, frac=1.0, ends=True, under=True):
    """Concrete projection (chajja / floor band / balcony slab) along a wall, outward of a CCW ring."""
    dx, dy = unit(p1[0] - p0[0], p1[1] - p0[1])
    L = math.dist(p0, p1)
    if L < 1.2:
        return
    a_ = (L - L * frac) / 2 + inset
    a = (p0[0] + dx * a_, p0[1] + dy * a_)
    b = (p1[0] - dx * a_, p1[1] - dy * a_)
    nx, ny = dy, -dx
    a2 = (a[0] + nx * depth, a[1] + ny * depth)
    b2 = (b[0] + nx * depth, b[1] + ny * depth)
    t = tile_of(mat)
    wall(a2, b2, z, z + thick, mat, 0, (L - 2 * a_) / t, 0, thick / t, ref)        # front face
    if ends:
        wall(a, a2, z, z + thick, mat, 0, depth / t, 0, thick / t, ref)            # end faces
        wall(b2, b, z, z + thick, mat, 0, depth / t, 0, thick / t, ref)
    flat_quad([a, b, b2, a2], z + thick, mat, ref)
    if under:
        flat_quad([a, b, b2, a2], z, mat, ref, up=False)
    return a, b, a2, b2


def railing(a, b, a2, b2, z, h, mat, ref):
    t = tile_of(mat) if mat not in MANIFEST or "tile" in MANIFEST[mat] else 2.0
    L = math.dist(a2, b2)
    wall(a2, b2, z, z + h, mat, 0, L / 2.0, 0, h / 2.0, ref)
    d = math.dist(a, a2)
    for p, q in ((a, a2), (b2, b)):
        wall(p, q, z, z + h, mat, 0, d / 2.0, 0, h / 2.0, ref)


def water_tank(tx, ty, z, ref, r_=0.55, hgt=1.1):
    seg = 12
    for k in range(seg):
        a0, a1 = k / seg * 2 * math.pi, (k + 1) / seg * 2 * math.pi
        wall((tx + r_ * math.cos(a0), ty + r_ * math.sin(a0)), (tx + r_ * math.cos(a1), ty + r_ * math.sin(a1)),
             z, z + hgt, "tank_black", k / seg, (k + 1) / seg, 0, 1, ref)
    fill_polygon([(tx + r_ * math.cos(k / seg * 2 * math.pi), ty + r_ * math.sin(k / seg * 2 * math.pi)) for k in range(seg)],
                 z + hgt, "tank_black", ref=ref)


def dome(cx, cy, z, r_, mat, ref, segs=12, rings=5):
    pts = []
    for j in range(rings + 1):
        phi = j / rings * math.pi / 2
        pts.append([(cx + r_ * math.cos(phi) * math.cos(k / segs * 2 * math.pi), cy + r_ * math.cos(phi) * math.sin(k / segs * 2 * math.pi),
                     z + r_ * math.sin(phi)) for k in range(segs)])
    b_ = mb(ref[0], ref[1], mat)
    for j in range(rings):
        for k in range(segs):
            k2 = (k + 1) % segs
            q = [pts[j][k], pts[j][k2], pts[j + 1][k2], pts[j + 1][k]]
            b_.poly(q, [(k / segs, j / rings), ((k + 1) / segs, j / rings), ((k + 1) / segs, (j + 1) / rings), (k / segs, (j + 1) / rings)])


def pyramid(pts, z, apex_h, mat, ref):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    b_ = mb(ref[0], ref[1], mat)
    for i in range(len(pts)):
        p0, p1 = pts[i], pts[(i + 1) % len(pts)]
        b_.poly([(p0[0], p0[1], z), (p1[0], p1[1], z), (cx, cy, z + apex_h)], [(0, 0), (1, 0), (0.5, 1)])


def gable_roof(cx, cy, ang, hl, hw, z, rh, roof_mat, wall_mat, ref):
    """Mangalore-tile gable roof over a rectangle (ridge along the long axis)."""
    if hw > hl:
        ang += math.pi / 2
        hl, hw = hw, hl
    c, s_ = math.cos(ang), math.sin(ang)
    P = lambda u, v, zz: (cx + c * u - s_ * v, cy + s_ * u + c * v, zz)
    ov = 0.5
    t = tile_of(roof_mat)
    sl = math.hypot(hw + ov, rh + 0.3)
    b_ = mb(ref[0], ref[1], roof_mat)
    for sg in (1, -1):
        q = [P(-hl - ov, sg * (hw + ov), z - 0.3), P(hl + ov, sg * (hw + ov), z - 0.3), P(hl + ov, 0, z + rh), P(-hl - ov, 0, z + rh)]
        if sg < 0:
            q = [q[1], q[0], q[3], q[2]]
        b_.poly(q, [(0, 0), (2 * (hl + ov) / t, 0), (2 * (hl + ov) / t, sl / t), (0, sl / t)])
    w_ = mb(ref[0], ref[1], wall_mat)
    for su in (1, -1):
        tri = [P(su * hl, -su * hw, z), P(su * hl, su * hw, z), P(su * hl, 0, z + rh)]
        w_.poly(tri, [(0, 0), (hw / 6, 0), (hw / 12, 0.06)])


def building_style(t, centroid, area):
    name = t.get("name", "")
    btype = t.get("building", "yes")
    floors = None
    for key, div in (("building:levels", 1.0), ("height", 3.4)):
        if t.get(key) and floors is None:
            try:
                floors = max(1, round(float(t[key].split()[0]) / div))
            except ValueError:
                pass
    campus = in_campus(centroid)
    lname = name.lower()
    shop = False
    if "tech park" in lname:
        mat, f, kind = "fac_glass_blue", (11 if "2" not in lname else 9), "glass"
    elif "zoho" in lname:
        mat, f, kind = "fac_glass_green", 6, "glass"
    elif "abode valley" in lname:
        mat, f, kind = "fac_flat_white", 14, "flat"
    elif "hostel" in lname:
        mat, f, kind = "fac_campus_white", 8, "campus"
    elif "university building" in lname or lname == "main block":
        mat, f, kind = "fac_campus_white", 8, "campus"
    elif campus or btype in ("university", "college", "school", "hospital") or "block" in lname:
        mat, f, kind = R.choice(["fac_campus_white", "fac_campus_white", "fac_brick_tan", "fac_house_cream"]), (5 if area > 800 else 3), "campus"
    elif btype in ("apartments", "residential") and area > 300:
        mat, f, kind = R.choice(["fac_flat_white", "fac_house_peach", "fac_house_cream"]), 5, "flat"
    elif btype in ("commercial", "retail", "office"):
        mat, f, kind, shop = R.choices(HOUSE_MATS, HOUSE_W)[0], 3, "house", True
    elif btype in ("industrial", "warehouse"):
        mat, f, kind = "fac_metal_grey", 2, "industrial"
    else:
        mat = R.choices(HOUSE_MATS, HOUSE_W)[0]
        f = 1 if area < 60 else (2 if area < 250 else 3)
        f = max(1, f + R.choice((0, 0, 1, -1)))
        kind = "flat" if area > 450 and f >= 3 else "house"
        shop = area > 80 and R.random() < 0.12
    return mat, floors or f, shop, campus, kind


def road_facing_edge(ring):
    best, bi = 1e9, 0
    for i in range(len(ring)):
        p0, p1 = ring[i], ring[(i + 1) % len(ring)]
        m = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        for (a, b, w) in road_segments.query(m[0], m[1], 30):
            d = dist_point_seg(m, a, b) - w / 2
            if d < best:
                best, bi = d, i
    return bi, best


def extrude(ring, z0, floors, mat, shop=False, tank=False, kind="house", gable=None):
    ring = clean_ring(ring)
    if len(ring) < 3:
        return None
    if signed_area(ring) < 0:
        ring = list(reversed(ring))
    meta = MANIFEST[mat]
    bay, floor = meta["bay"], meta["floor"]
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    ref = (cx, cy)
    n = len(ring)
    front, fdist = road_facing_edge(ring)
    stilt = kind == "flat" and floors >= 4 and R.random() < 0.75
    zs = z0
    if stilt:   # open ground floor with columns (stilt car parking)
        zs = z0 + 3.0
        for i in range(n):
            p0, p1 = ring[i], ring[(i + 1) % n]
            L = math.dist(p0, p1)
            k = max(1, int(L / 5))
            for j in range(k):
                q = (p0[0] + (p1[0] - p0[0]) * j / k, p0[1] + (p1[1] - p0[1]) * j / k)
                box_at(q[0], q[1], math.atan2(p1[1] - p0[1], p1[0] - p0[0]), 0.22, 0.22, z0, zs, "concrete", ref)
        fill_polygon(ring, zs, "concrete", ref=ref)            # slab top hidden; underside below
        rr = list(reversed(ring))
        try:
            tris = tessellate_polygon([[Vector((p[0], p[1], zs - 0.01)) for p in rr]])
            for (a, b_, c) in tris:
                tri = [rr[a], rr[b_], rr[c]]
                cr = (tri[1][0] - tri[0][0]) * (tri[2][1] - tri[0][1]) - (tri[1][1] - tri[0][1]) * (tri[2][0] - tri[0][0])
                if cr > 0:
                    tri = [tri[0], tri[2], tri[1]]
                mb(*ref, "concrete").poly([(p[0], p[1], zs - 0.01) for p in tri], [(p[0] / 6, p[1] / 6) for p in tri])
        except Exception:
            pass
    shop_h = 4.2 if shop else 0.0
    ztop = zs + shop_h + floors * floor
    for i in range(n):
        p0, p1 = ring[i], ring[(i + 1) % n]
        L = math.dist(p0, p1)
        bays = max(1, round(L / bay))
        z1 = zs
        if shop and i == front:
            units = max(1, round(L / 4.0))
            wall(p0, p1, zs, zs + shop_h, SHOP_MATS[(i + int(cx)) % 4], 0, units / 4, 0, 1, ref)
            slab(p0, p1, zs + 2.95, 1.1, 0.06, "fac_metal_blue", ref)     # tin awning over the shops
            z1 = zs + shop_h
        elif shop:
            wall(p0, p1, zs, zs + shop_h, mat, 0, bays / 4, 0, shop_h / floor / 4, ref)
            z1 = zs + shop_h
        wall(p0, p1, z1, ztop, mat, 0, bays / 4, 0, floors / 4, ref)
        if gable is None:
            wall(p0, p1, ztop, ztop + 0.9, "concrete", 0, L / 6, 0, 0.15, ref)
        main_wall = kind == "campus" or i == front or i == (front + n // 2) % n
        if kind in ("house", "flat", "campus") and L > 1.5 and main_wall:
            for f in range(floors):
                fz = z1 + f * floor
                slab(p0, p1, fz + 0.86 * floor, 0.62 if kind == "campus" else 0.45, 0.07, "concrete", ref, ends=False)   # chajja (sunshade)
                if f > 0 and (i == front or kind == "campus"):
                    slab(p0, p1, fz - 0.05, 0.08, 0.16, "concrete", ref, ends=False, under=False)                 # floor band
        if kind in ("house", "flat") and i == front and floors >= 2 and L > 4:
            for f in range(1, floors):
                fz = z1 + f * floor
                r_ = slab(p0, p1, fz - 0.15, 1.15, 0.15, "concrete", ref, frac=0.9 if kind == "flat" else 0.55)
                if r_:
                    railing(*r_, fz, 1.0, "gate_green" if R.random() < 0.5 else "wall_plaster", ref)
    if gable is not None:
        gable_roof(*gable, ztop, 2.4, "roof_tiles_red", mat, ref)
        return ztop + 2.4
    fill_polygon(ring, ztop + 0.02, "roof_flat", ref=ref)
    # staircase head-room ("mumty") on the roof, water tank on top of it
    top = ztop + 0.9
    if kind in ("house", "flat") and R.random() < 0.7:
        v0 = ring[(front + 2) % n]
        dx, dy = cx - v0[0], cy - v0[1]
        d = math.hypot(dx, dy)
        if d > 3.5:
            sx, sy = v0[0] + dx / d * 2.4, v0[1] + dy / d * 2.4
            ang = math.atan2(ring[(front + 1) % n][1] - ring[front][1], ring[(front + 1) % n][0] - ring[front][0])
            pts = box_at(sx, sy, ang, 1.4, 1.3, ztop, ztop + 2.6, "wall_plaster", ref, top_mat="roof_flat")
            if all(point_in_poly(q, ring) for q in pts):
                if tank:
                    water_tank(sx, sy, ztop + 2.6, ref)
                    tank = False
                top = ztop + 3.7
    if tank:
        water_tank(cx + R.uniform(-1, 1), cy + R.uniform(-1, 1), ztop, ref)
    return top


def add_building_collider(cx, cy, ang, hl, hw, top, name=None):
    DATA["buildings"].append([round(cx, 2), round(-cy, 2), round(ang, 4), round(hl, 2), round(hw, 2), round(top, 1)] + ([name] if name else []))
    r = math.hypot(hl, hw)
    occupied.add((cx - r, cy - r, cx + r, cy + r), (cx, cy, r))


def add_wall_collider(p0, p1, h=1.6):
    cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    L = math.dist(p0, p1)
    if L > 0.3:
        DATA["buildings"].append([round(cx, 2), round(-cy, 2), round(math.atan2(p1[1] - p0[1], p1[0] - p0[0]), 4), round(L / 2, 2), 0.12, h])


# ---- special buildings: temples, church/mosque, fuel stations
def nearest_road_dir(x, y):
    best = None
    for (a, b, w) in road_segments.query(x, y, 60):
        d = dist_point_seg((x, y), a, b)
        if best is None or d < best[0]:
            best = (d, math.atan2(b[1] - a[1], b[0] - a[0]))
    return best[1] if best else 0.0


def temple(cx, cy, ang, religion, name):
    ref = (cx, cy)
    c, s_ = math.cos(ang), math.sin(ang)
    P = lambda u, v: (cx + c * u - s_ * v, cy + s_ * u + c * v)
    if religion == "hindu":
        # mandapam (hall) with red & white striped walls, gopuram tower at the entrance
        box_at(*P(-3.5, 0), ang, 5.0, 4.0, 0.0, 4.2, "temple_stripes", ref, top_mat="roof_flat")
        for k in range(6):
            box_at(*P(-8.5 + k * 2.0, 4.3), ang, 0.18, 0.18, 0, 4.2, "wall_plaster", ref)
        z, hl, hw = 0.0, 3.4, 2.4
        box_at(*P(3.0, 0), ang, hl, hw, 0, 4.0, "wall_plaster", ref)
        z = 4.0
        for tier in range(5):
            hl, hw = hl * 0.86, hw * 0.84
            box_at(*P(3.0, 0), ang, hl, hw, z, z + 1.7, "gopuram", ref, top_mat="gopuram")
            z += 1.7
        box_at(*P(3.0, 0), ang, hl * 0.9, 0.5, z, z + 1.1, "kalasam", ref)
        for k in range(5):
            u = -hl * 0.7 + k * hl * 0.35
            q = P(3.0 + u, 0)
            box_at(q[0], q[1], ang, 0.12, 0.12, z + 1.1, z + 1.8, "kalasam", ref)
        top = z + 1.8
        DATA["buildings"].append([round(P(3, 0)[0], 2), round(-P(3, 0)[1], 2), round(ang, 4), 3.4, 2.4, top])
        DATA["buildings"].append([round(P(-3.5, 0)[0], 2), round(-P(-3.5, 0)[1], 2), round(ang, 4), 5.0, 4.0, 4.2, name])
    elif religion and ("christian" in religion or "muslim" in religion):
        box_at(*P(0, 0), ang, 7.0, 4.5, 0, 6.5, "fac_house_white", ref, top_mat="roof_flat")
        tw = box_at(*P(7.5, 0), ang, 1.6, 1.6, 0, 12.0, "fac_house_white", ref, top_mat="roof_flat")
        pyramid(tw, 12.0, 5.0, "roof_tiles_dark", ref)                         # church spire
        q = P(-3.0, 0)
        dome(q[0], q[1], 6.5, 3.0, "dome_green", ref)                         # mosque dome
        m = P(-6.2, 4.0)
        box_at(m[0], m[1], ang, 0.7, 0.7, 0, 15.0, "fac_house_white", ref, top_mat="roof_flat")
        dome(m[0], m[1], 15.0, 0.75, "dome_green", ref, segs=8, rings=3)
        DATA["buildings"].append([round(cx, 2), round(-cy, 2), round(ang, 4), 9.1, 4.6, 12.0, name])
    else:
        box_at(*P(0, 0), ang, 5.0, 4.0, 0, 4.5, "fac_house_cream", ref, top_mat="roof_flat")
        dome(cx, cy, 4.5, 2.8, "kalasam", ref)
        DATA["buildings"].append([round(cx, 2), round(-cy, 2), round(ang, 4), 5.0, 4.0, 7.3, name])
    r = 10.0
    occupied.add((cx - r, cy - r, cx + r, cy + r), (cx, cy, r))


def fuel_station(cx, cy, ang, name):
    ref = (cx, cy)
    c, s_ = math.cos(ang), math.sin(ang)
    P = lambda u, v: (cx + c * u - s_ * v, cy + s_ * u + c * v)
    for (u, v) in ((-5, -3.5), (5, -3.5), (-5, 3.5), (5, 3.5)):
        q = P(u, v)
        box_at(q[0], q[1], ang, 0.25, 0.25, 0, 5.2, "canopy_white", ref)
        DATA["buildings"].append([round(q[0], 2), round(-q[1], 2), round(ang, 4), 0.25, 0.25, 5.2])
    box_at(cx, cy, ang, 7.5, 5.5, 5.2, 6.1, "billboard_3", ref, top_mat="canopy_white", bottom=True)
    for (u, v) in ((-2.5, 0), (2.5, 0)):
        q = P(u, v)
        box_at(q[0], q[1], ang, 0.5, 0.3, 0, 1.9, "canopy_white", ref, top_mat="tank_black")
        DATA["buildings"].append([round(q[0], 2), round(-q[1], 2), round(ang, 4), 0.5, 0.3, 1.9])
    fill_polygon([P(-9, -7), P(9, -7), P(9, 7), P(-9, 7)], 0.03, "concrete", ref=ref)
    k = P(0, -11)
    box_at(k[0], k[1], ang, 4.0, 3.0, 0, 3.4, "fac_house_white", ref, top_mat="roof_flat")   # sales kiosk
    DATA["buildings"].append([round(k[0], 2), round(-k[1], 2), round(ang, 4), 4.0, 3.0, 3.4, name or "Petrol bunk"])
    occupied.add((cx - 12, cy - 14, cx + 12, cy + 14), (cx, cy, 13))


special_ways = set()
for e in ways + rels + nodes:
    t = e.get("tags", {})
    if t.get("amenity") not in ("place_of_worship", "fuel"):
        continue
    if e["type"] == "node":
        x, y = e["pt"]
        ang = nearest_road_dir(x, y)
    else:
        ring = e["pts"] if e["type"] == "way" else (rel_outer_rings(e) or [[]])[0]
        if len(ring) < 3:
            continue
        x, y, ang, _, _ = min_area_rect(ring)
        special_ways.add(e["id"])
    if abs(x) > HALF - 15 or abs(y) > HALF - 15:
        continue
    if t["amenity"] == "fuel":
        fuel_station(x, y, ang, t.get("name"))
    else:
        temple(x, y, ang, t.get("religion"), t.get("name"))
    if t.get("name"):
        DATA["labels"].append([t["name"], round(x, 1), round(-y, 1), t["amenity"]])

real_count = 0
for e in ways + rels:
    t = e.get("tags", {})
    if "building" not in t or t.get("building") == "no" or e["id"] in special_ways or e["id"] in REPLACED_OSM:
        continue
    rings = [e["pts"]] if e["type"] == "way" else rel_outer_rings(e)
    for ring in rings:
        ring = clean_ring(ring)
        if len(ring) < 3:
            continue
        area = abs(signed_area(ring))
        if area < 6:
            continue
        cx = sum(p[0] for p in ring) / len(ring)
        cy = sum(p[1] for p in ring) / len(ring)
        if abs(cx) > HALF or abs(cy) > HALF:
            continue
        mat, floors, shop, campus, kind = building_style(t, (cx, cy), area)
        top = extrude(ring, 0.0, floors, mat, shop, tank=(floors <= 4 and not campus and R.random() < 0.7), kind=kind)
        if top is None:
            continue
        rcx, rcy, ang, hl, hw = min_area_rect(ring)
        add_building_collider(rcx, rcy, ang, hl, hw, top, t.get("name"))
        DATA.setdefault("footprints", []).append([[round(p[0], 1), round(-p[1], 1)] for p in ring])
        if t.get("name"):
            DATA["labels"].append([t["name"], round(cx, 1), round(-cy, 1), "building"])
        real_count += 1


def free_spot(cx, cy, r):
    for (ox, oy, orr) in occupied.query(cx, cy, r + 20):
        if math.hypot(cx - ox, cy - oy) < r + orr:
            return False
    if any(point_in_poly((cx, cy), w) for w in water_polys):
        return False
    return True


# ---- generated houses along residential lanes (OSM rarely maps every house here), each in its own walled plot
gen_count = 0
for (e, w, hw, spd) in drive_ways:
    if hw not in ("residential", "living_street", "unclassified", "tertiary", "service"):
        continue
    if hw == "service" and not e.get("tags", {}).get("name"):
        continue
    for pts in clip_polyline(e["pts"], HALF - 15):
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            seg = math.dist(a, b)
            if seg < 8:
                continue
            dx, dy = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
            nx, ny = -dy, dx
            s = R.uniform(2, 8)
            while s < seg - 5:
                for side in (1, -1):
                    if R.random() > (0.82 if hw != "tertiary" else 0.7):
                        continue
                    wdt = R.uniform(7, 10.5)          # house frontage
                    dep = R.uniform(8, 12)
                    lot_w = wdt + R.uniform(1.6, 3.0)
                    front = w / 2 + 0.7               # compound wall line
                    setback = front + R.uniform(1.6, 3.2)
                    back = setback + dep + R.uniform(1.2, 2.5)
                    sx, sy = nx * side, ny * side     # unit vector from road into the plot
                    bx, by = a[0] + dx * s, a[1] + dy * s
                    px, py = bx + sx * (setback + dep / 2), by + sy * (setback + dep / 2)
                    lcx, lcy = bx + sx * (front + back) / 2, by + sy * (front + back) / 2
                    if abs(px) > HALF - 10 or abs(py) > HALF - 10 or in_campus((px, py)):
                        continue
                    lot_r = math.hypot(lot_w, back - front) / 2
                    if not free_spot(lcx, lcy, lot_r * 0.92) or near_road((px, py), dep / 2 - 0.5) or near_road((lcx, lcy), (back - front) / 2 - 0.6):
                        continue
                    corners = [(px + dx * u + sx * v, py + dy * u + sy * v) for (u, v) in ((-wdt / 2, -dep / 2), (wdt / 2, -dep / 2), (wdt / 2, dep / 2), (-wdt / 2, dep / 2))]
                    mat = R.choices(HOUSE_MATS, HOUSE_W)[0]
                    floors = R.choices((1, 2, 3, 4), (3, 5, 2.2, 0.7))[0]
                    shop = hw == "tertiary" and R.random() < 0.5
                    gable = (px, py, math.atan2(dy, dx), wdt / 2, dep / 2) if floors == 1 and not shop and R.random() < 0.3 else None
                    top = extrude(corners, 0.0, floors, mat, shop, tank=R.random() < 0.75, kind="house", gable=gable)
                    add_building_collider(px, py, math.atan2(dy, dx), wdt / 2, dep / 2, top)
                    DATA.setdefault("footprints", []).append([[round(p[0], 1), round(-p[1], 1)] for p in corners])
                    occupied.add((lcx - lot_r, lcy - lot_r, lcx + lot_r, lcy + lot_r), (lcx, lcy, lot_r * 0.92))
                    gen_count += 1
                    ref = (px, py)
                    L = lambda u, v: (bx + dx * u + sx * v, by + dy * u + sy * v)
                    if not shop:
                        # compound wall with a painted steel gate facing the lane
                        gu = R.uniform(-lot_w / 2 + 2.2, lot_w / 2 - 2.2)
                        hwall = R.uniform(1.3, 1.8)
                        runs = [((-lot_w / 2, front), (gu - 1.6, front)), ((gu + 1.6, front), (lot_w / 2, front)),
                                ((lot_w / 2, front), (lot_w / 2, back)), ((lot_w / 2, back), (-lot_w / 2, back)), ((-lot_w / 2, back), (-lot_w / 2, front))]
                        for (u0, v0), (u1, v1) in runs:
                            p0, p1 = L(u0, v0), L(u1, v1)
                            seg_l = math.dist(p0, p1)
                            if seg_l < 0.3:
                                continue
                            box_at((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, math.atan2(p1[1] - p0[1], p1[0] - p0[0]), seg_l / 2, 0.11, 0.0, hwall,
                                   "wall_plaster", ref, top_mat="concrete", ends=False)
                            add_wall_collider(p0, p1, hwall)
                        g0, g1 = L(gu - 1.6, front), L(gu + 1.6, front)
                        wall(g0, g1, 0.05, hwall - 0.1, "gate_green", 0, 1.6, 0, 0.8, ref)
                        wall(g1, g0, 0.05, hwall - 0.1, "gate_green", 0, 1.6, 0, 0.8, ref)
                        add_wall_collider(g0, g1, hwall)
                        fill_polygon([L(-lot_w / 2, front), L(lot_w / 2, front), L(lot_w / 2, back), L(-lot_w / 2, back)], 0.02, "plaza", ref=ref)
                        if R.random() < 0.3:      # scooter parked outside the gate
                            q = L(gu + R.uniform(-1, 1), front - 1.0)
                            DATA["scooters"].append([round(q[0], 2), round(q[1], 2), round(math.atan2(dy, dx) + R.uniform(-0.3, 0.3), 3), R.randint(0, 1)])
                    else:
                        for _ in range(R.randint(0, 3)):  # bikes in front of the shops
                            q = L(R.uniform(-wdt / 2, wdt / 2), front + 0.4)
                            DATA["scooters"].append([round(q[0], 2), round(q[1], 2), round(math.atan2(sy, sx) + R.uniform(-0.2, 0.2), 3), R.randint(0, 1)])
                    if R.random() < 0.4:   # coconut palm / tree in the yard
                        q = L(R.uniform(-lot_w / 2 + 1, lot_w / 2 - 1), back - 1.0)
                        DATA["trees"].append([round(q[0], 2), round(q[1], 2), 3 if R.random() < 0.65 else R.choice((0, 1)), round(R.uniform(0.8, 1.2), 2), round(R.uniform(0, 6.28), 2)])
                s += R.uniform(10.5, 14)


# ---- electric poles with wires, billboards and painted median kerbs
def offset_line(pts, d):
    out = []
    for i in range(len(pts)):
        a = pts[max(0, i - 1)]
        b = pts[min(len(pts) - 1, i + 1)]
        dx, dy = unit(b[0] - a[0], b[1] - a[1])
        out.append((pts[i][0] - dy * d, pts[i][1] + dx * d))
    return out


for (e, w, hw, spd) in drive_ways:
    for pts in clip_polyline(e["pts"], HALF - 8):
        if hw in ("residential", "tertiary", "unclassified", "living_street"):
            run, acc, nxt = [], 0.0, R.uniform(5, 20)
            side = 1 if (e["id"] % 2) else -1
            for i in range(len(pts) - 1):
                a, b = pts[i], pts[i + 1]
                seg = math.dist(a, b)
                dx, dy = unit(b[0] - a[0], b[1] - a[1])
                while nxt <= acc + seg:
                    t_ = (nxt - acc)
                    off = w / 2 + 0.35
                    q = (a[0] + dx * t_ - dy * off * side, a[1] + dy * t_ + dx * off * side)
                    ok = True
                    for (ox, oy, orr) in occupied.query(q[0], q[1], 8):
                        if math.hypot(q[0] - ox, q[1] - oy) < orr * 0.6:
                            ok = False
                    if ok:
                        DATA["poles"].append([round(q[0], 2), round(q[1], 2), round(math.atan2(dy, dx), 3)])
                        run.append(len(DATA["poles"]) - 1)
                    elif len(run) > 1:
                        DATA["wires"].append(run)
                        run = []
                    nxt += R.uniform(30, 38)
                acc += seg
            if len(run) > 1:
                DATA["wires"].append(run)
        if hw == "trunk":
            # painted black/yellow kerb along the median side (right of travel in a keep-left country)
            kp = offset_line(pts, -(w / 2 + 0.2))
            for i in range(len(kp) - 1):
                p0, p1 = kp[i], kp[i + 1]
                L_ = math.dist(p0, p1)
                if L_ < 0.2:
                    continue
                box_at((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, math.atan2(p1[1] - p0[1], p1[0] - p0[0]), L_ / 2, 0.15, 0.0, 0.25, "kerb_paint", (p0[0], p0[1]), ends=False)
            acc = 0.0
            for i in range(len(pts) - 1):
                a, b = pts[i], pts[i + 1]
                seg = math.dist(a, b)
                dx, dy = unit(b[0] - a[0], b[1] - a[1])
                if int((acc + seg) / 190) > int(acc / 190) and R.random() < 0.8:
                    q = (a[0] - dy * (w / 2 + 6.5), a[1] + dx * (w / 2 + 6.5))     # outer (left) side
                    if free_spot(q[0], q[1], 3.5):
                        tx, ty = dy, -dx                                          # from billboard towards the road
                        DATA["billboards"].append([round(q[0], 2), round(q[1], 2), round(math.atan2(-ty, -tx) + 0.5, 3), R.randint(0, 1)])
                        occupied.add((q[0] - 3.5, q[1] - 3.5, q[0] + 3.5, q[1] + 3.5), (q[0], q[1], 3.5))
                acc += seg

# ----------------------------------------------------------------------------- trees in green zones & open ground
for ring, density in tree_zones:
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    area = abs(signed_area(ring))
    for _ in range(min(4000, int(area * density))):
        p = (R.uniform(min(xs), max(xs)), R.uniform(min(ys), max(ys)))
        if point_in_poly(p, ring) and not near_road(p, 1.5) and free_spot(p[0], p[1], 1.2):  # (free_spot includes landmark plots)
            DATA["trees"].append([round(p[0], 2), round(p[1], 2), R.choice((0, 0, 1, 3)), round(R.uniform(0.8, 1.3), 2), round(R.uniform(0, 6.28), 2)])
# scattered roadside trees + open-ground trees (the area is very green)
for _ in range(16000):
    p = (R.uniform(-HALF + 20, HALF - 20), R.uniform(-HALF + 20, HALF - 20))
    if near_road(p, 1.2) or not free_spot(p[0], p[1], 1.5):
        continue
    if R.random() < 0.55:
        DATA["trees"].append([round(p[0], 2), round(p[1], 2), R.choice((0, 1, 3, 3)), round(R.uniform(0.75, 1.3), 2), round(R.uniform(0, 6.28), 2)])

# ----------------------------------------------------------------------------- road graph for traffic (left-hand traffic)
node_xy, use = {}, {}
for (e, w, hw, spd) in drive_ways:
    for nid, p in zip(e["nodes"], e["pts"]):
        node_xy[nid] = p
        use[nid] = use.get(nid, 0) + 1
    use[e["nodes"][0]] = use.get(e["nodes"][0], 0) + 1
    use[e["nodes"][-1]] = use.get(e["nodes"][-1], 0) + 1
gid = {}


def gnode(nid):
    if nid not in gid:
        gid[nid] = len(DATA["graph"]["nodes"])
        p = node_xy[nid]
        DATA["graph"]["nodes"].append([round(p[0], 2), round(-p[1], 2)])
    return gid[nid]


for (e, w, hw, spd) in drive_ways:
    t = e.get("tags", {})
    ns, ps = e["nodes"], e["pts"]
    if len(ns) != len(ps):
        continue
    oneway = t.get("oneway") in ("yes", "1", "true") or hw in ("trunk", "trunk_link") and t.get("oneway") != "no"
    lanes = int(t["lanes"]) if t.get("lanes", "").isdigit() else (3 if hw == "trunk" else 1)
    start = 0
    for i in range(1, len(ns)):
        if use.get(ns[i], 0) > 1 or i == len(ns) - 1:
            seg = ps[start:i + 1]
            if len(seg) >= 2 and inside(seg[0], HALF - 5) and inside(seg[-1], HALF - 5) and all(inside(p) for p in seg):
                DATA["graph"]["edges"].append(dict(a=gnode(ns[start]), b=gnode(ns[i]), pts=[[round(p[0], 2), round(-p[1], 2)] for p in seg],
                                                   w=round(w, 1), cls=hw, oneway=oneway, lanes=lanes, speed=spd, name=t.get("name", "")))
            start = i

# parked cars on the LEFT shoulder (India) + street lamps along bigger roads
for edge in DATA["graph"]["edges"]:
    pts = [(p[0], -p[1]) for p in edge["pts"]]
    w, cls = edge["w"], edge["cls"]
    acc = 0.0
    lamp_next = 12.0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        seg = math.dist(a, b)
        if seg < 0.5:
            continue
        dx, dy = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
        lx, ly = -dy, dx      # left of travel direction (Blender xy, y north)
        s = 0.0
        while s < seg:
            g = acc + s
            if cls in ("residential", "tertiary", "unclassified", "living_street") and R.random() < 0.06 and g > 15:
                for side in ((1,) if edge["oneway"] else (1, -1)):
                    off = w / 2 + 1.05
                    px, py = a[0] + dx * s + lx * off * side, a[1] + dy * s + ly * off * side
                    if free_spot(px, py, 2.4) and not near_road((px, py), -w / 2 + 0.4) and abs(px) < HALF - 5 and abs(py) < HALF - 5:
                        rot = math.atan2(dy, dx) + (0 if side == 1 else math.pi)
                        DATA["cars"].append([round(px, 2), round(py, 2), round(rot, 4), 0])
                        occupied.add((px - 2.4, py - 2.4, px + 2.4, py + 2.4), (px, py, 2.4))
            if cls in ("trunk", "primary", "secondary", "tertiary") and g >= lamp_next:
                lamp_next += 32.0
                side = 1 if edge["oneway"] else (1 if int(g / 32) % 2 == 0 else -1)
                off = w / 2 + 0.9
                px, py = a[0] + dx * s + lx * off * side, a[1] + dy * s + ly * off * side
                if free_spot(px, py, 0.5):
                    DATA["lamps"].append([round(px, 2), round(py, 2), round(math.atan2(-ly * side, -lx * side), 3)])
            s += 7.0
        acc += seg

for n in nodes:
    t = n.get("tags", {})
    x, y = n["pt"]
    if t.get("highway") == "traffic_signals":
        for k in range(4):
            a = k * math.pi / 2
            DATA["tlights"].append([round(x + 9 * math.cos(a + 0.6), 2), round(y + 9 * math.sin(a + 0.6), 2), round(a, 3)])
    if t.get("place") and t.get("name"):
        DATA["labels"].append([t["name"], round(x, 1), round(-y, 1), "place"])
    elif t.get("railway") == "station" and t.get("name"):
        DATA["labels"].append([t["name"] + " Station", round(x, 1), round(-y, 1), "station"])
    elif t.get("name") and t.get("amenity"):
        DATA["labels"].append([t["name"], round(x, 1), round(-y, 1), t["amenity"]])

# spawn: on the road nearest to the SRM University Building
target = next(((l[1], -l[2]) for l in DATA["labels"] if l[0] == "SRM University Building"), (0.0, 0.0))
best = None
for edge in DATA["graph"]["edges"]:
    for p in edge["pts"]:
        d = math.hypot(p[0] - target[0], -p[1] - target[1])
        if best is None or d < best[0]:
            best = (d, p, edge["w"])
DATA["spawn"] = [best[1][0] + best[2] / 2 + 1.0, -best[1][1] + 0.0, 0.0] if best else [0, 0, 0]

# ----------------------------------------------------------------------------- ground + assemble + export
# ground: base plane covering the 5 km map plus a wide flat surround
for gx in range(-4, 4):
    for gy in range(-4, 4):
        x0, y0 = gx * CHUNK, gy * CHUNK
        fill_polygon([(x0, y0), (x0 + CHUNK, y0), (x0 + CHUNK, y0 + CHUNK), (x0, y0 + CHUNK)], 0.0, "ground_dry", ref=(x0 + 1, y0 + 1))
for (x0, y0, x1, y1) in ((-9000, -9000, 9000, -HALF), (-9000, HALF, 9000, 9000), (-9000, -HALF, -HALF, HALF), (HALF, -HALF, 9000, HALF)):
    fill_polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], -0.05, "ground_dry", ref=(0, 0))

MATS = {}


def get_mat(name):
    if name not in MATS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        p = os.path.join(TEX, f"{name}_albedo.jpg")
        if os.path.exists(p):
            nt = m.node_tree
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = bpy.data.images.load(p, check_existing=True)
            nt.links.new(tn.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
        MATS[name] = m
    return MATS[name]


for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
col = bpy.data.collections.new("SRM")
bpy.context.scene.collection.children.link(col)
total = 0
for (cx, cy, mat), b in BUILDERS.items():
    name = f"s{cx}{cy}_{mat}"
    me = bpy.data.meshes.new(name)
    me.from_pydata(b.v, [], b.f)
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", np.asarray(b.uv, dtype=np.float32).ravel())
    me.materials.append(get_mat(mat))
    me.validate(clean_customdata=False)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    total += len(b.v)
# water surfaces as their own objects (game gives them a water shader)
for k, ring in enumerate(water_polys):
    ring = clean_ring(ring)
    if len(ring) < 3:
        continue
    tris = tessellate_polygon([[Vector((p[0], p[1], 0.15)) for p in ring]])
    me = bpy.data.meshes.new(f"water{k}")
    verts = [(p[0], p[1], 0.15) for p in ring]
    faces = []
    for (a, b, c) in tris:
        cr = (ring[b][0] - ring[a][0]) * (ring[c][1] - ring[a][1]) - (ring[b][1] - ring[a][1]) * (ring[c][0] - ring[a][0])
        faces.append((a, b, c) if cr > 0 else (a, c, b))
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", np.asarray([(verts[i][0] / 20, verts[i][1] / 20) for f in faces for i in f], dtype=np.float32).ravel())
    wm = bpy.data.materials.get("water") or bpy.data.materials.new("water")
    me.materials.append(wm)
    ob = bpy.data.objects.new(f"water{k}", me)
    col.objects.link(ob)

os.makedirs(OUT, exist_ok=True)
os.makedirs(os.path.join(GAME, "blender"), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(GAME, "blender", "srm.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "world.glb"), export_format="GLB", export_image_format="NONE",
                          export_yup=True, export_apply=False, export_materials="EXPORT", export_cameras=False, export_lights=False,
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                          export_draco_position_quantization=16, export_draco_normal_quantization=8, export_draco_texcoord_quantization=12)
with open(os.path.join(OUT, "world_data.json"), "w") as f:
    json.dump(DATA, f, separators=(",", ":"))
print("SRM DONE objects", len(BUILDERS), "verts", total, "real buildings", real_count, "generated houses", gen_count,
      "trees", len(DATA["trees"]), "cars", len(DATA["cars"]), "lamps", len(DATA["lamps"]), "edges", len(DATA["graph"]["edges"]),
      "labels", len(DATA["labels"]), "water", len(water_polys), "spawn", DATA["spawn"])
