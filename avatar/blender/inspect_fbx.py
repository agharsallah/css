"""Print what is inside an FBX: objects, bones, shape keys, materials and their textures.

    blender -b --factory-startup -P inspect_fbx.py -- path/to/model.fbx
"""

import sys

import bpy

path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=path)

for o in bpy.context.scene.objects:
    line = f"{o.type:9} {o.name!r} parent={o.parent.name if o.parent else None}"
    if o.type == "MESH":
        keys = o.data.shape_keys.key_blocks if o.data.shape_keys else []
        mats = [m.name for m in o.data.materials if m]
        line += f" verts={len(o.data.vertices)} shapekeys={len(keys)} groups={len(o.vertex_groups)} mats={mats}"
        if keys:
            names = [k.name for k in keys]
            line += f"\n          keys: {names[:6]} ... {names[-4:]}"
    if o.type == "ARMATURE":
        bones = [b.name for b in o.data.bones]
        line += f" bones={len(bones)}\n          {bones[:30]}"
    print(line)

for m in bpy.data.materials:
    imgs = []
    if m.use_nodes:
        imgs = [n.image.filepath for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    print(f"MATERIAL {m.name!r} images={imgs}")
