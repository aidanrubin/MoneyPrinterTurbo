"""Preview strip for retargeted motions: blender -b --python mixamo_preview.py -- <master.blend> <kit.blend> <out_dir>"""
import math
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
master, kit, out = argv
bpy.ops.wm.open_mainfile(filepath=master)
with bpy.data.libraries.load(kit, link=False) as (src, dst):
    dst.actions = list(src.actions)
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and "Forearm.R" in o.data.bones)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE_NEXT"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 360, 480, 100
cam_data = bpy.data.cameras.new("pcam")
cam = bpy.data.objects.new("pcam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = (3.0, -12.0, 3.2)
cam.rotation_euler = (math.radians(80), 0, math.radians(14))
cam_data.lens = 35
if not any(o.type == "LIGHT" for o in bpy.data.objects):
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = 4
    lo = bpy.data.objects.new("sun", ld)
    sc.collection.objects.link(lo)
    lo.rotation_euler = (0.7, 0.2, 0.5)
os.makedirs(out, exist_ok=True)
rig.animation_data_create()
for a in [a for a in bpy.data.actions if a.name.startswith("mx_")]:
    rig.animation_data.action = a
    n = int(a.frame_range[1])
    for i, f in enumerate([1, max(1, n // 4), max(1, n // 2), max(1, 3 * n // 4)]):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(out, f"{a.name}_{i}.png")
        bpy.ops.render.render(write_still=True)
    print("preview", a.name)
