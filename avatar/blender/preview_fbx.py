"""Render a front view (full body and face) of an FBX character to PNG files.

    blender -b --factory-startup -P preview_fbx.py -- model.fbx out_prefix
"""

import math
import sys

import bpy
from mathutils import Vector

path, prefix = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=path)
for o in bpy.context.scene.objects:
    if o.type == "ARMATURE":
        o.animation_data_clear()
        for pb in o.pose.bones:
            pb.matrix_basis.identity()

pts = [o.matrix_world @ Vector(c) for o in bpy.context.scene.objects if o.type == "MESH" for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
h = hi.z - lo.z
cx = (lo.x + hi.x) / 2

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = 600, 800
scene.world = bpy.data.worlds.new("w")
scene.world.color = (0.8, 0.8, 0.8)
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3
sun.rotation_euler = (math.radians(50), 0, math.radians(20))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type = "ORTHO"
scene.collection.objects.link(cam)
scene.camera = cam
cam.rotation_euler = (math.radians(90), 0, 0)

for tag, z, size in (("body", lo.z + h / 2, h * 1.1), ("face", hi.z - h * 0.065, h * 0.16)):
    cam.location = (cx, lo.y - 5, z)
    cam.data.ortho_scale = size
    scene.render.filepath = f"{prefix}_{tag}.png"
    bpy.ops.render.render(write_still=True)
print(f"OK height {h:.2f}")
