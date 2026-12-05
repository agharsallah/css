"""List the bones of an FBX with parent and rest position (world space, metres).

    blender -b --factory-startup -P list_bones.py -- model.fbx
"""

import sys

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=sys.argv[sys.argv.index("--") + 1])
for arm in [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]:
    for b in arm.data.bones:
        h, t = arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local
        print(f"BONE {b.name:28} parent={b.parent.name if b.parent else '-':28} "
              f"head=({h.x:+.3f},{h.y:+.3f},{h.z:+.3f}) tail=({t.x:+.3f},{t.y:+.3f},{t.z:+.3f})")
