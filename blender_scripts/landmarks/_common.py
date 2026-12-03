"""
Shared helpers for hand-built SRM landmarks (one module per landmark, written by separate agents).

CONTRACT (each landmark <id>):
  * script  : blender_scripts/landmarks/<id>.py  — run with
              ~/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python blender_scripts/landmarks/<id>.py -- ~/Documents/Game
  * builds geometry in LOCAL coordinates: metres, Z up, origin = centre of the footprint on the ground,
    +X = the "anchor" axis you choose; the game places it at anchor (x, y, rot) in map coordinates.
  * call export(...) below -> web/assets/srm/landmarks/<id>.glb (Draco, textures embedded) + <id>.json
  * textures: procedural only (numpy) via make_image(); web photos are REFERENCE ONLY (copyright).
  * budget: <= 80k triangles, total texture pixels <= 4 x 2048^2, GLB <= 10 MB.
  * do NOT edit any other file in the project (osm_world.py, web/js, cars, ...). The integrator wires it in.

Map coordinates: x = east metres, y = north metres from (12.8231 N, 80.0442 E). Use proj(lat, lon).
"""
import bpy, json, math, os, sys
import numpy as np

GAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Documents/Game")
LAT0, LON0 = 12.8231, 80.0442
KX = 111320.0 * math.cos(math.radians(LAT0))
KY = 110574.0
OUT = os.path.join(GAME, "web", "assets", "srm", "landmarks")
TEXDIR = os.path.join(GAME, "source_assets", "landmark_tex")


def proj(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def osm_elements():
    return json.load(open(os.path.join(GAME, "source_assets", "osm", "srm.json")))["elements"]


def osm_way(way_id=None, name=None):
    """Footprint polygon (map coords) of an OSM way by id or exact name."""
    for e in osm_elements():
        if e["type"] == "way" and "geometry" in e and (e["id"] == way_id or (name and e.get("tags", {}).get("name") == name)):
            return [proj(g["lat"], g["lon"]) for g in e["geometry"]], e.get("tags", {})
    return None, None


def osm_nearby(x, y, radius=150):
    """Named/unnamed ways (roads, buildings) whose any point is within radius of (x, y) — for context."""
    out = []
    for e in osm_elements():
        if e["type"] != "way" or "geometry" not in e:
            continue
        pts = [proj(g["lat"], g["lon"]) for g in e["geometry"]]
        if min(math.hypot(p[0] - x, p[1] - y) for p in pts) < radius:
            out.append((e["id"], e.get("tags", {}), pts))
    return out


def to_local(pts, ax, ay, rot):
    c, s = math.cos(-rot), math.sin(-rot)
    return [((p[0] - ax) * c - (p[1] - ay) * s, (p[0] - ax) * s + (p[1] - ay) * c) for p in pts]


def make_image(name, rgb, alpha=None):
    """numpy (h, w, 3) float 0..1 (row 0 = bottom) -> packed bpy image (embedded in the GLB as JPEG/PNG)."""
    os.makedirs(TEXDIR, exist_ok=True)
    h, w = rgb.shape[:2]
    a = np.ones((h, w, 1)) if alpha is None else alpha[..., None]
    img = bpy.data.images.new(name, w, h, alpha=alpha is not None)
    img.pixels.foreach_set(np.concatenate([np.clip(rgb, 0, 1), a], -1).astype(np.float32).ravel())
    path = os.path.join(TEXDIR, name + (".png" if alpha is not None else ".jpg"))
    img.filepath_raw = path
    img.file_format = "PNG" if alpha is not None else "JPEG"
    img.save()
    img.pack()
    return img


def pbr(name, color=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, image=None, normal_image=None, emit=None, alpha_clip=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if image is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = image
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if alpha_clip:
            nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    if normal_image is not None:
        normal_image.colorspace_settings.name = "Non-Color"
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = normal_image
        n = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(t.outputs["Color"], n.inputs["Color"]); nt.links.new(n.outputs["Normal"], b.inputs["Normal"])
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = 1.0
    return m


def export(objs, lid, name, anchor, colliders, replaces_osm_ids=(), notes="", references=()):
    """anchor = (x, y, rot) map placement of the local origin; colliders = [[cx, cy, rot, half_len, half_wid, height], ...] in LOCAL coords."""
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs if o.type == "MESH")
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, lid + ".glb"), export_format="GLB", use_selection=True,
                              export_image_format="JPEG", export_jpeg_quality=85, export_apply=True, export_yup=True,
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
    meta = dict(id=lid, name=name, anchor=[round(anchor[0], 2), round(anchor[1], 2), round(anchor[2], 5)],
                colliders=[[round(v, 3) for v in c] for c in colliders], replaces_osm_ids=list(replaces_osm_ids),
                triangles=tris, notes=notes, references=list(references))
    json.dump(meta, open(os.path.join(OUT, lid + ".json"), "w"), indent=1)
    print("LANDMARK EXPORTED", lid, "tris", tris, "size MB", round(os.path.getsize(os.path.join(OUT, lid + ".glb")) / 1e6, 2))


def render_previews(lid, out_dir, dist=60.0, target_z=8.0):
    """Quick Eevee previews from 4 sides + aerial into out_dir/<lid>_*.png (for comparing with reference photos)."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 1280, 800
    if not sc.world:
        sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sky = sc.world.node_tree.nodes.new("ShaderNodeTexSky")
    sc.world.node_tree.links.new(sky.outputs[0], sc.world.node_tree.nodes["Background"].inputs[0])
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
    sun.data.energy = 3.5; sun.rotation_euler = (math.radians(45), 0, math.radians(30))
    bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, -0.01))
    g = bpy.context.active_object; g.data.materials.append(pbr("ground_prev", (0.45, 0.38, 0.3), 0.95))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 28
    from mathutils import Vector
    shots = {"south": (0, -dist, 2.0), "north": (0, dist, 2.0), "east": (dist, 0, 2.0), "west": (-dist, 0, 2.0),
             "corner": (dist * 0.75, -dist * 0.75, dist * 0.35), "aerial": (dist * 0.5, -dist * 0.6, dist * 1.1)}
    os.makedirs(out_dir, exist_ok=True)
    for k, loc in shots.items():
        cam.location = loc
        d = Vector((0, 0, target_z)) - Vector(loc)
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out_dir, f"{lid}_{k}.png")
        bpy.ops.render.render(write_still=True)
    print("PREVIEWS in", out_dir)
