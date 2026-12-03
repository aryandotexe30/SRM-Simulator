"""
Realistic player character built with MPFB (MakeHuman for Blender) + CC0 MakeHuman assets.
Rigged with MPFB's game_engine skeleton, procedurally keyframed idle / walk / run / jump cycles.

Usage: Blender --background --python character.py -- <game_dir>
Outputs: blender/character.blend, web/assets/character.glb
"""
import bpy, sys, os, math
from mathutils import Quaternion, Vector, Matrix

GAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Documents/Game")
A = os.path.join(GAME, "source_assets", "mh_assets")

from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

# ----------------------------------------------------------------------------- body
macro = TargetService.get_default_macro_info_dict()
macro.update(gender=1.0, age=0.5, muscle=0.62, weight=0.48, proportions=0.75, height=0.6)
macro["race"] = {"asian": 0.05, "caucasian": 0.9, "african": 0.05}
body = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                                 feet_on_ground=True, scale=0.1, macro_detail_dict=macro)
body.name = "Body"
# Background mode: force the depsgraph to evaluate the macro shape keys + feet-on-ground transform,
# otherwise the rig gets fitted to a stale (un-shaped, un-moved) copy of the mesh.
bpy.context.view_layer.update()
rig = HumanService.add_builtin_rig(body, "game_engine", import_weights=True)
bpy.context.view_layer.update()
_th = rig.data.bones["thigh_l"].head_local.z
_hd = rig.data.bones["head"].head_local.z
print("RIG FIT thigh z", round(_th, 3), "head z", round(_hd, 3))
assert 0.8 < _th < 1.1 and 1.5 < _hd < 1.8, "rig not fitted to the body"
rig.name = "Player"
rig.data.name = "PlayerRig"

HumanService.set_character_skin(os.path.join(A, "skins", "young_caucasian_male", "young_caucasian_male.mhmat"), body,
                                skin_type="MAKESKIN", material_instances=False)


def add(sub, name, kind):
    path = os.path.join(A, sub, name, name + ".mhclo")
    ob = HumanService.add_mhclo_asset(path, body, asset_type=kind, subdiv_levels=0, material_type="MAKESKIN")
    print("ADDED", kind, ob.name if ob else None)
    return ob


eyes = add("eyes", "high-poly", "eyes")
brows = add("eyebrows", "eyebrow001", "eyebrows")
lashes = add("eyelashes", "eyelashes01", "eyelashes")
teeth = add("teeth", "teeth_base", "teeth")
hair = add("hair", "short02", "hair")
outfit = add("clothes", "male_casualsuit05", "clothes")
shoes = add("clothes", "shoes06", "clothes")

# ----------------------------------------------------------------------------- bake shape keys (targets) into the mesh
def bake_shape_keys(ob):
    if not ob.data.shape_keys:
        return
    saved = [(m, m.show_viewport) for m in ob.modifiers]
    for m, _ in saved:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    co = [v.co.copy() for v in ev.data.vertices]
    ob.shape_key_clear()
    for v, c in zip(ob.data.vertices, co):
        v.co = c
    for m, s in saved:
        m.show_viewport = s


for ob in [body] + [c for c in rig.children_recursive if c.type == "MESH"]:
    bake_shape_keys(ob)

# ----------------------------------------------------------------------------- game-friendly PBR materials
def find_images(mat):
    imgs = []
    if mat and mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                imgs.append(n.image)
    return imgs


def rebuild(ob, name, rough=0.6, alpha=False, color_tex_hint="diffuse", eye_tex=None, sheen=False):
    old = ob.active_material
    imgs = find_images(old)
    diff = next((i for i in imgs if color_tex_hint in i.name.lower() or color_tex_hint in i.filepath.lower()), None)
    if diff is None:
        diff = next((i for i in imgs if "normal" not in i.name.lower() and "_ao" not in i.name.lower()), None)
    if eye_tex:
        diff = bpy.data.images.load(eye_tex, check_existing=True)
    nrm = next((i for i in imgs if "normal" in i.name.lower()), None)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Roughness"].default_value = rough
    if diff:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = diff
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if alpha:
            nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    if nrm:
        nrm.colorspace_settings.name = "Non-Color"
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = nrm
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if alpha:
        m.surface_render_method = "DITHERED"
    ob.data.materials.clear()
    ob.data.materials.append(m)
    print("MAT", ob.name, name, diff.name if diff else None, nrm.name if nrm else None)


rebuild(body, "skin", 0.55)
rebuild(eyes, "eyes", 0.15, eye_tex=os.path.join(A, "eyes", "materials", "brown_eye.png"))
rebuild(brows, "eyebrows", 0.8, alpha=True, color_tex_hint="eyebrow")
rebuild(lashes, "eyelashes", 0.8, alpha=True, color_tex_hint="eyelash")
rebuild(teeth, "teeth", 0.3)
rebuild(hair, "hair", 0.65, alpha=True)
rebuild(outfit, "outfit", 0.85)
rebuild(shoes, "shoes", 0.6)
for ob in rig.children_recursive:
    if ob.type == "MESH":
        for p in ob.data.polygons:
            p.use_smooth = True

# ----------------------------------------------------------------------------- animation
scene = bpy.context.scene
scene.render.fps = 30
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"

REST = {pb.name: pb.bone.matrix_local.to_quaternion() for pb in rig.pose.bones}


def qw(axis, deg):
    return Quaternion(Vector(axis), math.radians(deg))


def set_rot(name, q_world):
    """Rotation expressed in armature (rest) space -> bone local space."""
    B = REST[name]
    rig.pose.bones[name].rotation_quaternion = B.inverted() @ q_world @ B


def set_loc(name, v):
    B = REST[name]
    rig.pose.bones[name].location = B.inverted() @ Vector(v)


def arm_rest_angle(side):
    b = rig.data.bones["upperarm_" + side]
    d = (b.tail_local - b.head_local).normalized()
    return math.degrees(math.atan2(abs(d.x), -d.z))


ARM_L = arm_rest_angle("l")
ARM_R = arm_rest_angle("r")
ARM_DIR = {s: (rig.data.bones["upperarm_" + s].tail_local - rig.data.bones["upperarm_" + s].head_local).normalized()
           for s in ("l", "r")}
FORE_DIR = {s: (rig.data.bones["lowerarm_" + s].tail_local - rig.data.bones["lowerarm_" + s].head_local).normalized()
            for s in ("l", "r")}


def arm_q(side, swing, down, twist):
    """Upper arm: internal rotation (twist about its own rest axis) -> lower to the side -> swing fwd/back."""
    sg = 1 if side == "l" else -1
    return qw((1, 0, 0), swing) @ qw((0, 1, 0), sg * down) @ Quaternion(ARM_DIR[side], math.radians(sg * twist))


def fore_q(side, bend, twist, parent=None):
    """Elbow hinge about world X *after* the upper arm is posed (so the forearm swings forward, not outward)."""
    sg = 1 if side == "l" else -1
    hinge = qw((1, 0, 0), bend)
    if parent is not None:
        hinge = parent.inverted() @ hinge @ parent
    return hinge @ Quaternion(FORE_DIR[side], math.radians(sg * twist))
print("ARM REST ANGLES", ARM_L, ARM_R)
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
# character faces -Y. Positive rotation about +X swings a hanging limb backwards (+Y).
# Left side is +X.


def finger_curl(deg):
    for side in ("l", "r"):
        for f in ("index", "middle", "ring", "pinky"):
            for k, s in (("01", 0.6), ("02", 1.0), ("03", 0.8)):
                n = f"{f}_{k}_{side}"
                if n in rig.pose.bones:
                    b = rig.data.bones[n]
                    # curl axis: perpendicular to finger direction and the palm-facing direction (approx. world X/Y mix)
                    d = (b.tail_local - b.head_local).normalized()
                    axis = d.cross(Vector((0, -1, 0))).normalized()
                    if axis.length < 0.1:
                        axis = Vector(X)
                    set_rot(n, Quaternion(axis, math.radians(deg * s * (1 if side == "l" else 1))))
        t = f"thumb_02_{side}"
        if t in rig.pose.bones:
            set_rot(t, qw(Z, 10 if side == "l" else -10))


def pose(t, kind):
    """t in [0,1) cycle phase."""
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    s = math.sin(2 * math.pi * t)
    c = math.cos(2 * math.pi * t)
    if kind == "idle":
        br = math.sin(2 * math.pi * t * 3)  # 3 breaths per cycle
        sway = math.sin(2 * math.pi * t)
        set_loc("pelvis", (0.012 * sway, 0, -0.005))
        set_rot("pelvis", qw(Y, 1.5 * sway))
        set_rot("spine_02", qw(X, -1.2 * br))
        set_rot("spine_03", qw(X, -0.8 * br) @ qw(Y, -1.2 * sway))
        set_rot("neck_01", qw(Z, 4 * math.sin(2 * math.pi * t * 2)))
        set_rot("head", qw(X, 2 + 1.5 * math.sin(2 * math.pi * t * 1)))
        for side, sg, rest in (("l", 1, ARM_L), ("r", -1, ARM_R)):
            ua = arm_q(side, 6 + 1.0 * br, rest - 3, 0)
            set_rot(f"upperarm_{side}", ua)
            set_rot(f"lowerarm_{side}", fore_q(side, -9, 65, ua))
            set_rot(f"thigh_{side}", qw(Y, -sg * 2.0) @ qw(X, -1.0 * sway * sg))
            set_rot(f"calf_{side}", qw(X, 3))
        finger_curl(24)
        return
    if kind in ("walk", "run"):
        run = kind == "run"
        A_th = 42 if run else 24
        A_arm = 38 if run else 17
        lean = 12 if run else 3
        bob = 0.06 if run else 0.028
        set_loc("pelvis", (0, 0, bob * math.cos(4 * math.pi * t) - (0.06 if run else 0.012)))
        set_rot("pelvis", qw(Z, (8 if run else 6) * s) @ qw(X, -lean * 0.4) @ qw(Y, (2 if run else 3) * c))
        set_rot("spine_01", qw(Z, -(5 if run else 3.5) * s) @ qw(X, -lean * 0.3))
        set_rot("spine_02", qw(Z, -(4 if run else 3) * s) @ qw(X, -lean * 0.3))
        set_rot("spine_03", qw(Z, -(3 if run else 2) * s) @ qw(X, -lean * 0.2))
        set_rot("neck_01", qw(X, lean * 0.4))
        set_rot("head", qw(X, lean * 0.4) @ qw(Z, (3 if run else 2) * s))
        for side, sg, ph, rest in (("l", 1, 0.0, ARM_L), ("r", -1, 0.5, ARM_R)):
            p = (t + ph) % 1.0
            sp = math.sin(2 * math.pi * p)
            cp = math.cos(2 * math.pi * p)
            thigh = -A_th * sp - (8 if run else 2)          # negative = forward
            # knee: big bend in swing (leg moving forward), small flex after contact
            swing = max(0.0, math.cos(2 * math.pi * (p - 0.04)))
            knee = (6 + 95 * swing ** 1.6) if run else (4 + 52 * swing ** 2.2 + 8 * max(0.0, -cp) * max(0.0, sp))
            foot = -(thigh + knee) * 0.55 + (14 if run else 6) * max(0.0, -sp) * (1 - swing)
            set_rot(f"thigh_{side}", qw(X, thigh) @ qw(Y, -sg * 1.5))
            set_rot(f"calf_{side}", qw(X, knee))
            set_rot(f"foot_{side}", qw(X, -foot * 0.6 - 4))
            # arms opposite to legs
            down = rest - (5 if run else 8)
            arm = A_arm * sp + (8 if run else 2)
            ua = arm_q(side, arm, down, 0 if run else 10)
            set_rot(f"upperarm_{side}", ua)
            set_rot(f"lowerarm_{side}", fore_q(side, -(28 + 40 * max(0.0, sp)) if run else -(16 + 10 * max(0.0, -sp)), 50, ua))
            set_rot(f"hand_{side}", qw(X, -6))
        finger_curl(55 if run else 28)
        return
    if kind == "jump":
        k = math.sin(math.pi * t)  # tuck amount
        set_rot("pelvis", qw(X, -6 * k))
        set_rot("spine_02", qw(X, -6 * k))
        for side, sg, rest in (("l", 1, ARM_L), ("r", -1, ARM_R)):
            set_rot(f"thigh_{side}", qw(X, -38 * k - 4) @ qw(Y, -sg * 3))
            set_rot(f"calf_{side}", qw(X, 70 * k + 8))
            set_rot(f"foot_{side}", qw(X, -10 * k))
            ua = arm_q(side, -25 * k, rest - 35 - 10 * k, 30)
            set_rot(f"upperarm_{side}", ua)
            set_rot(f"lowerarm_{side}", fore_q(side, -35 - 20 * k, 20, ua))
        finger_curl(25)


def make_action(name, frames, kind):
    rig.animation_data_create()
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    for f in range(frames + 1):
        pose((f / frames) % 1.0, kind)
        for pb in rig.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
            if pb.name in ("pelvis",):
                pb.keyframe_insert("location", frame=f + 1)
    tr = rig.animation_data.nla_tracks.new()
    tr.name = name
    strip = tr.strips.new(name, 1, act)
    strip.name = name
    rig.animation_data.action = None
    tr.mute = True
    act.use_fake_user = True
    return act


make_action("idle", 150, "idle")
make_action("walk", 32, "walk")
make_action("run", 21, "run")
make_action("jump", 30, "jump")

# leave the scene in a nice idle pose for viewing in Blender
pose(0.0, "idle")

# keep GPU memory sane on 8 GB machines: cap character textures at 2048 px
for img in bpy.data.images:
    if img.size[0] > 2048:
        img.scale(2048, 2048)
        img.pack()

# ----------------------------------------------------------------------------- save + export
os.makedirs(os.path.join(GAME, "blender"), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(GAME, "blender", "character.blend"))
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
for ob in rig.children_recursive:
    ob.select_set(True)
bpy.context.view_layer.objects.active = rig
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
bpy.ops.export_scene.gltf(filepath=os.path.join(GAME, "web", "assets", "character.glb"), export_format="GLB",
                          use_selection=True, export_apply=True, export_image_format="JPEG",
                          export_jpeg_quality=88, export_animation_mode="NLA_TRACKS", export_skins=True,
                          export_morph=False, export_def_bones=False, export_yup=True,
                          export_force_sampling=True, export_frame_step=1)
h = max((rig.matrix_world @ v.co).z for v in body.data.vertices)
print("CHARACTER DONE height", round(h, 3), "verts", sum(len(o.data.vertices) for o in rig.children_recursive if o.type == "MESH"))
