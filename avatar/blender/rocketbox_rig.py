"""Turn a Microsoft Rocketbox character into a TalkingHead avatar (GLB), without Mixamo.

    blender -b --factory-startup -P rocketbox_rig.py -- <Rocketbox folder> <Mixamo FBX> <TalkingHead GLB> <out.glb>

<Rocketbox folder> holds Export/<name>_facial.fbx and Textures/. <Mixamo FBX> is any character downloaded
from mixamo.com: its skeleton gives the bone names and hierarchy. <TalkingHead GLB> is an avatar that works
with TalkingHead (web/avatars/mpfb.glb): its pose and bone orientations are copied, so TalkingHead's poses,
gestures and Mixamo animations move this character the same way.

1. Pose the Rocketbox body like the TalkingHead avatar (segment by segment), baking the pose into the mesh
   and into the 67 face shapes TalkingHead uses (15 visemes, 52 ARKit), renamed to TalkingHead's names.
2. Build a Mixamo skeleton at the Rocketbox joints, plus eye bones.
3. Move the Rocketbox weights onto it (Biped bone -> Mixamo bone; face bones -> Head).
4. Textures from Textures/, metallic 0, export GLB; then give every bone the TalkingHead avatar's orientation.
"""

import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).parent))
from gltf_rig import copy_orientations, joint_positions  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
src, ref_fbx, pose_glb, out = Path(args[0]), Path(args[1]), Path(args[2]), Path(args[3])
# The TalkingHead avatar's joints, from glTF space (Y up, looking along +Z) to Blender's (Z up, looking along -Y).
POSE = {n: Vector((p.x, -p.z, p.y)) for n, p in joint_positions(str(pose_glb)).items()}
name = src.name

VISEMES = ["sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "I", "O", "U"]
ARKIT = ["browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "cheekPuff",
         "cheekSquintLeft", "cheekSquintRight", "eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft",
         "eyeLookDownRight", "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight",
         "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight", "eyeWideLeft", "eyeWideRight",
         "jawForward", "jawLeft", "jawOpen", "jawRight", "mouthClose", "mouthDimpleLeft", "mouthDimpleRight",
         "mouthFrownLeft", "mouthFrownRight", "mouthFunnel", "mouthLeft", "mouthLowerDownLeft",
         "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight",
         "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper", "mouthSmileLeft",
         "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight", "mouthUpperUpLeft", "mouthUpperUpRight",
         "noseSneerLeft", "noseSneerRight", "tongueOut"]
FINGERS = ["Thumb", "Index", "Middle", "Ring", "Pinky"]


def key_name(old):
    """Rocketbox shape key -> TalkingHead name, or None for shapes TalkingHead does not use."""
    try:
        if old.startswith("AA_VI_"):
            return f"viseme_{VISEMES[int(old[6:8])]}"
        if old.startswith("AK_"):
            return ARKIT[int(old[3:5]) - 1]
    except (ValueError, IndexError):
        pass
    return None


def bone_map():
    """Biped bone -> Mixamo bone (without the mixamorig: prefix)."""
    m = {"Bip01 Pelvis": "Hips", "Bip01 Spine": "Spine", "Bip01 Spine1": "Spine1", "Bip01 Spine2": "Spine2",
         "Bip01 Neck": "Neck", "Bip01 Head": "Head", "Bip01 LEye": "LeftEye", "Bip01 REye": "RightEye"}
    for s, side in (("L", "Left"), ("R", "Right")):
        for biped, mixamo in (("Clavicle", "Shoulder"), ("UpperArm", "Arm"), ("Forearm", "ForeArm"),
                              ("Hand", "Hand"), ("Thigh", "UpLeg"), ("Calf", "Leg"), ("Foot", "Foot"),
                              ("Toe0", "ToeBase")):
            m[f"Bip01 {s} {biped}"] = side + mixamo
        for f, finger in enumerate(FINGERS):
            for j, suffix in enumerate(("", "1", "2")):
                m[f"Bip01 {s} Finger{f}{suffix}"] = f"{side}Hand{finger}{j + 1}"
    return m


def select_only(*objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


bpy.ops.wm.read_factory_settings(use_empty=True)

# --- the Mixamo reference skeleton ---------------------------------------------------------------
bpy.ops.import_scene.fbx(filepath=str(ref_fbx), automatic_bone_orientation=False)
ref = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
ref.animation_data_clear()
for o in [o for o in bpy.context.scene.objects if o.type != "ARMATURE"]:
    bpy.data.objects.remove(o, do_unlink=True)
select_only(ref)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for b in ref.data.bones:
    b.name = b.name.split(":")[-1]
REF = {b.name: (b.matrix_local.copy(), b.head_local.copy(), b.length, b.parent.name if b.parent else None)
       for b in ref.data.bones}
ref_order = [b.name for b in ref.data.bones]  # parents come before children
ref_height = REF["HeadTop_End"][1].z

# --- the Rocketbox character ---------------------------------------------------------------------
before = set(bpy.data.objects)
bpy.ops.import_scene.fbx(filepath=str(src / "Export" / f"{name}_facial.fbx"))
new = [o for o in bpy.data.objects if o not in before]
bip = next(o for o in new if o.type == "ARMATURE")
body = next(o for o in new if o.type == "MESH")
select_only(bip, body)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

for img in bpy.data.images:  # textures were exported with paths on the author's machine
    local = src / "Textures" / Path(img.filepath.replace("\\", "/")).name
    if local.exists():
        img.filepath = str(local)
        img.reload()

keys = body.data.shape_keys.key_blocks
for k in list(keys)[1:]:
    new_name = key_name(k.name)
    if new_name:
        k.name = new_name
    else:
        body.shape_key_remove(k)

# 1. Pose the body like the TalkingHead avatar, segment by segment, parents first: each bone turns so that
#    the direction to its child joint matches; the hand also matches the line index -> little finger (twist).
BM = bone_map()
inv = {v: k for k, v in BM.items()}
chains = [("Spine", "Spine1", None), ("Spine1", "Spine2", None), ("Spine2", "Neck", None), ("Neck", "Head", None)]
for side in ("Left", "Right"):
    chains += [(f"{side}Shoulder", f"{side}Arm", None), (f"{side}Arm", f"{side}ForeArm", None),
               (f"{side}ForeArm", f"{side}Hand", None),
               (f"{side}Hand", f"{side}HandMiddle1", (f"{side}HandIndex1", f"{side}HandPinky1"))]
    for finger in FINGERS:
        chains += [(f"{side}Hand{finger}1", f"{side}Hand{finger}2", None),
                   (f"{side}Hand{finger}2", f"{side}Hand{finger}3", None)]
    chains += [(f"{side}UpLeg", f"{side}Leg", None), (f"{side}Leg", f"{side}Foot", None),
               (f"{side}Foot", f"{side}ToeBase", None)]


def frame(primary, secondary):
    x = primary.normalized()
    z = x.cross(secondary).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


select_only(bip)
bpy.ops.object.mode_set(mode="POSE")
for bone, child, twist in chains:
    bpy.context.view_layer.update()
    pb, pc = bip.pose.bones[inv[bone]], bip.pose.bones[inv[child]]
    have, want = pc.head - pb.head, POSE[child] - POSE[bone]
    if twist:
        a, b = (bip.pose.bones[inv[t]].head for t in twist)
        rot = (frame(want, POSE[twist[1]] - POSE[twist[0]]) @ frame(have, b - a).inverted()).to_4x4()
    else:
        rot = have.normalized().rotation_difference(want.normalized()).to_matrix().to_4x4()
    pivot = pb.head.copy()
    pb.matrix = Matrix.Translation(pivot) @ rot @ Matrix.Translation(-pivot) @ pb.matrix
bpy.context.view_layer.update()
bpy.ops.object.mode_set(mode="OBJECT")

# Bake the pose into the mesh and every face shape (skinning is linear, so each shape bakes on its own).
def evaluated_coords():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    return [v.co.copy() for v in ev.data.vertices]


for k in keys:
    k.value = 0.0
baked = {"Basis": evaluated_coords()}
for k in list(keys)[1:]:
    k.value = 1.0
    baked[k.name] = evaluated_coords()
    k.value = 0.0
for mod in list(body.modifiers):
    body.modifiers.remove(mod)
body.parent = None
for k in keys:
    for i, co in enumerate(baked[k.name]):
        k.data[i].co = co
for i, co in enumerate(baked["Basis"]):
    body.data.vertices[i].co = co

joints = {BM[pb.name]: bip.matrix_world @ pb.head for pb in bip.pose.bones if pb.name in BM}
tongue = bip.matrix_world @ bip.pose.bones["Bip01 MTongue"].head  # inside the mouth, behind the teeth
rb_height = max(v.co.z for v in body.data.vertices)
bpy.data.objects.remove(bip, do_unlink=True)

# 2. Mixamo skeleton at the Rocketbox joints, with the reference's bone orientations.
scale = rb_height / ref_height
data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", data)
bpy.context.scene.collection.objects.link(arm)
select_only(arm)
bpy.ops.object.mode_set(mode="EDIT")
eb = data.edit_bones
for n in ref_order:
    mat, head, length, parent = REF[n]
    if n in joints:
        pos = joints[n]
    else:  # end bones and anything Biped lacks: same offset from the parent as in the reference, scaled
        pos = eb[parent].head + (head - REF[parent][1]) * scale
    b = eb.new(n)
    b.matrix = Matrix.Translation(pos) @ mat.to_3x3().to_4x4()
    b.length = length * scale
    if parent:
        b.parent = eb[parent]
for side in ("Left", "Right"):  # eyes look forward (-Y), up is Z, as in TalkingHead's avatars
    b = eb.new(f"{side}Eye")
    b.head = joints[f"{side}Eye"]
    b.tail = b.head + Vector((0, -0.03, 0))
    b.align_roll(Vector((0, 0, 1)))
    b.parent = eb["Head"]
bpy.ops.object.mode_set(mode="OBJECT")

# 3. Weights: Biped groups -> Mixamo groups; face bones and anything unknown -> Head (or Hips below it).
weights = {}
names = {g.index: g.name for g in body.vertex_groups}
for v in body.data.vertices:
    for ge in v.groups:
        biped = names[ge.group]
        target = BM.get(biped) or ("Head" if v.co.z > joints["Neck"].z else "Hips")
        weights.setdefault(target, {}).setdefault(v.index, 0.0)
        weights[target][v.index] += ge.weight
body.vertex_groups.clear()
for target, vw in weights.items():
    g = body.vertex_groups.new(name=target)
    for i, w in vw.items():
        g.add([i], min(w, 1.0), "REPLACE")
body.parent = arm
mod = body.modifiers.new("Armature", "ARMATURE")
mod.object = arm
body.name = "Body"

# Smoother scalp: Rocketbox's hair is painted on a low-poly cap, whose corners show in the outline. Subdivide the
# hair area once, smoothly. Shape keys can't take Blender's smoothing directly, so: subdivide linearly (every
# shape interpolates exactly), then add to the basis and every shape the smoothing offset measured on a copy
# without shape keys, given the same subdivision with smoothing. The face shapes stay exactly as they were.
def hair_faces(obj):
    eye = (joints["LeftEye"] + joints["RightEye"]) / 2
    mats = [i for i, m in enumerate(obj.data.materials) if m and m.name.endswith("_head")]

    def hairy(v):  # the cap above the forehead, and the back of the head (Blender: Z up, the face looks to -Y)
        return v.z > eye.z + 0.04 or (v.y > eye.y + 0.10 and v.z > eye.z - 0.06)
    return [p.index for p in obj.data.polygons
            if p.material_index in mats and all(hairy(obj.data.vertices[i].co) for i in p.vertices)]


def subdivide(obj, faces, smooth):
    select_only(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    for i in faces:
        obj.data.polygons[i].select = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.subdivide(number_cuts=1, smoothness=smooth)
    bpy.ops.object.mode_set(mode="OBJECT")


faces = hair_faces(body)
copy = body.copy()
copy.data = body.data.copy()
bpy.context.scene.collection.objects.link(copy)
copy.shape_key_clear()
subdivide(copy, faces, 1.0)
subdivide(body, faces, 0.0)
assert len(copy.data.vertices) == len(body.data.vertices)
offsets = [c.co - b.co for c, b in zip(copy.data.vertices, body.data.vertices)]
for k in body.data.shape_keys.key_blocks:
    for i, d in enumerate(offsets):
        if d.length_squared:
            k.data[i].co += d
for i, d in enumerate(offsets):
    body.data.vertices[i].co += d
bpy.data.objects.remove(copy, do_unlink=True)
print(f"scalp: {len(faces)} faces subdivided, {sum(d.length_squared > 0 for d in offsets)} vertices smoothed")

# Mouth cavity: Rocketbox heads have teeth and a tongue but nothing behind them, so an open mouth shows the
# inside of the head as a black void. A dark-red flattened ellipsoid around the tongue, moving with the head,
# gives the open mouth a real inside.
select_only(body)
bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1,
                                     location=(tongue.x, tongue.y + 0.026, tongue.z))
cavity = bpy.context.active_object
cavity.scale = (0.022, 0.025, 0.016)  # front edge at the tongue tip: behind the teeth and lips, even when
# the lower lip rolls in (mouthRollLower)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bpy.ops.object.shade_smooth()
inside = bpy.data.materials.new("mouth_inside")
inside.use_nodes = True
bsdf = next(n for n in inside.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bsdf.inputs["Base Color"].default_value = (0.11, 0.022, 0.022, 1)
bsdf.inputs["Roughness"].default_value = 1.0
bsdf.inputs["Specular IOR Level"].default_value = 0.0  # matte: no shiny spot
cavity.data.materials.append(inside)
cavity.vertex_groups.new(name="Head").add(list(range(len(cavity.data.vertices))), 1.0, "REPLACE")
select_only(body, cavity)
bpy.ops.object.join()

# 4. Materials and export.
for mat in body.data.materials:
    if mat and mat.use_nodes:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Metallic"].default_value = 0.0
bpy.data.objects.remove(ref, do_unlink=True)
arm.name = data.name = "Armature"  # TalkingHead looks for this root; the reference held the name until now
found = {k.name for k in keys}
print(f"{name}: height {rb_height:.2f} m, shape keys {len(found) - 1} "
      f"(visemes {sum(f'viseme_{v}' in found for v in VISEMES)}/15, ARKit {sum(a in found for a in ARKIT)}/52), "
      f"bones {len(data.bones)}, groups {len(body.vertex_groups)}")
out.parent.mkdir(parents=True, exist_ok=True)
select_only(arm, body)
bpy.ops.export_scene.gltf(filepath=str(out), use_selection=True, export_format="GLB", export_skins=True,
                          export_morph=True, export_morph_normal=False, export_animations=False,
                          export_image_format="AUTO")
copy_orientations(str(out), str(pose_glb))
print(f"OK {out} ({out.stat().st_size / 1e6:.1f} MB)")
