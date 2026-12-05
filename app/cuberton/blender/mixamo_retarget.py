"""Retarget Mixamo FBX motions (skeleton-only exports) onto the Cuberton R15 rig and save them as an animation kit.

Run inside Blender:
  blender -b --python app/cuberton/blender/mixamo_retarget.py -- <master.blend> <raw_fbx_dir> <out_kit.blend>

Method (world-space delta): for every mapped bone, posed_world = D @ C @ rest_world, where
D = Mixamo posed world rotation @ Mixamo rest world rotation^-1, and C turns our rest bone direction
(arms/legs hang straight down) onto the Mixamo rest direction (T-pose). Hips also get the vertical bob,
scaled by hip height. Each motion becomes an Action named mx_<slug> with a fake user, ready to append.
Untested on every clip: check the preview sheet before using a motion in an episode.
"""

import os
import re
import sys

import bpy
from mathutils import Matrix

MAP = {  # our bone -> Mixamo bone (order = parents first)
    "Hips": "mixamorig:Hips",
    "Torso": "mixamorig:Spine2",
    "Head": "mixamorig:Head",
    "Arm.L": "mixamorig:LeftArm",
    "Forearm.L": "mixamorig:LeftForeArm",
    "Arm.R": "mixamorig:RightArm",
    "Forearm.R": "mixamorig:RightForeArm",
    "Leg.L": "mixamorig:LeftUpLeg",
    "Shin.L": "mixamorig:LeftLeg",
    "Leg.R": "mixamorig:RightUpLeg",
    "Shin.R": "mixamorig:RightLeg",
}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def find_rig():
    rigs = [o for o in bpy.data.objects if o.type == "ARMATURE" and "Forearm.R" in o.data.bones]
    if not rigs:
        raise SystemExit("no R15 rig in this blend")
    return rigs[0]


def rot(m: Matrix) -> Matrix:
    return m.to_quaternion().to_matrix().to_4x4()


def retarget(rig, src, name: str):
    scene = bpy.context.scene
    act = src.animation_data.action
    f0, f1 = (int(round(v)) for v in act.frame_range)
    sw, rw = src.matrix_world, rig.matrix_world
    # rest data
    src_rest = {b: rot(sw @ src.data.bones[m].matrix_local) for b, m in MAP.items()}
    src_dir = {b: (sw.to_3x3() @ (src.data.bones[m].tail_local - src.data.bones[m].head_local)).normalized()
               for b, m in MAP.items()}
    tgt_rest = {b: rot(rw @ rig.data.bones[b].matrix_local) for b in MAP}
    tgt_dir = {b: (rw.to_3x3() @ (rig.data.bones[b].tail_local - rig.data.bones[b].head_local)).normalized()
               for b in MAP}
    corr = {b: tgt_dir[b].rotation_difference(src_dir[b]).to_matrix().to_4x4() for b in MAP}
    hip_src0 = (sw @ src.data.bones["mixamorig:Hips"].head_local)
    hip_scale = rig.data.bones["Hips"].head_local.z / max(1e-6, hip_src0.z)
    new = bpy.data.actions.new("mx_" + slug(name))
    new.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = new
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        for pb in rig.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        for b, m in MAP.items():
            sp = src.pose.bones[m]
            d = rot(sw @ sp.matrix) @ src_rest[b].inverted()
            want = d @ corr[b] @ tgt_rest[b]
            pb = rig.pose.bones[b]
            cur = rw @ pb.matrix
            loc = cur.to_translation()
            if b == "Hips":
                hp = sw @ sp.matrix.to_translation()
                loc = loc.copy()
                loc.z = rig.data.bones["Hips"].head_local.z + (hp.z - hip_src0.z) * hip_scale
            pb.matrix = rw.inverted() @ (Matrix.Translation(loc) @ want)
            bpy.context.view_layer.update()
            pb.keyframe_insert("rotation_quaternion", frame=f - f0 + 1)
            if b == "Hips":
                pb.keyframe_insert("location", frame=f - f0 + 1)
    rig.animation_data.action = None
    return new, f1 - f0 + 1


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    master, raw, out = argv[0], argv[1], argv[2]
    bpy.ops.wm.open_mainfile(filepath=master)
    rig = find_rig()
    done = []
    for fn in sorted(os.listdir(raw)):
        if not fn.lower().endswith(".fbx"):
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=os.path.join(raw, fn))
        src = next(o for o in set(bpy.data.objects) - before if o.type == "ARMATURE")
        a, n = retarget(rig, src, os.path.splitext(fn)[0])
        done.append((a.name, n))
        for o in set(bpy.data.objects) - before:
            bpy.data.objects.remove(o, do_unlink=True)
        print(f"retargeted {fn} -> {a.name} ({n} f)")
    keep = {a for a, _ in done}
    for a in list(bpy.data.actions):
        if a.name not in keep:
            a.use_fake_user = False
    bpy.data.libraries.write(out, {a for a in bpy.data.actions if a.name in keep}, fake_user=True)
    print("wrote", out, len(done))


if __name__ == "__main__":
    main()
