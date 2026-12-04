"""Build the props, previews, the poof and the plate stills (Pastes 8 and 9). Runs inside Blender.

blender --background --python build_props.py -- --spec build_spec.json --out <assets_dir> --fragments <dir>
        --what props,fx,plates [--only id1,id2]

Write-once: an existing file is never overwritten.
"""

import argparse
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import common as C  # noqa: E402
import kit as K  # noqa: E402
import props_lib as PL  # noqa: E402
from plates import PLATE_CAMERAS  # noqa: E402

PREVIEW = 1024
PCT_PREVIEWS = (2, 3, 4, 6, 7, 100)


def _fresh():
    C.reset_scene()
    scene = bpy.context.scene
    C.setup_look(scene)
    coll = bpy.data.collections.new("PROPS")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    return scene, coll


def _frame_camera(scene, objs, name="STILL", lens=50, pad=1.35):
    bpy.context.view_layer.update()
    lo = Vector((1e9,) * 3)
    hi = Vector((-1e9,) * 3)
    for o in objs:
        if o.type in ("MESH", "CURVE", "FONT"):
            for corner in o.bound_box:
                p = o.matrix_world @ Vector(corner)
                lo = Vector(map(min, lo, p))
                hi = Vector(map(max, hi, p))
    center = (lo + hi) / 2
    half = max(hi.x - lo.x, hi.z - lo.z, 0.4) / 2 * pad
    dist = half / math.tan(math.atan(18.0 / lens))
    return C.make_camera(name, center + Vector((0, -dist - (hi.y - lo.y), 0)), center, lens=lens)


def _render(scene, cam, path, size=PREVIEW):
    return C.render_still(scene, cam, path, size, size)


def build_props(out, fragments, only):
    made = []
    for pid in [p for p in PL.PROP_IDS if not only or p in only]:
        d = os.path.join(out, "props", pid)
        blend = os.path.join(out, "props", f"{pid}.blend")
        front = os.path.join(d, "front.png")
        scene, coll = _fresh()
        root = PL.BUILDERS[pid](coll=coll)
        objs = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE", "FONT")]
        _render(scene, _frame_camera(scene, objs), front)
        C.save_blend(blend)
        files = [blend, front]
        # Extra previews per Paste 8 acceptance check 4.
        if pid == "pct_tag":
            for v in PCT_PREVIEWS:
                scene, coll = _fresh()
                PL.make_pct_tag(v, coll)
                objs = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE", "FONT")]
                path = os.path.join(d, f"preview_{v}.png")
                _render(scene, _frame_camera(scene, objs), path)
                files.append(path)
        if pid == "chance_button":
            for st in ("SPIN", "INNOCENT", "SHERIFF", "MURDERER"):
                scene, coll = _fresh()
                PL.make_chance_button(st, coll)
                objs = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE", "FONT")]
                path = os.path.join(d, f"preview_{st.lower()}.png")
                _render(scene, _frame_camera(scene, objs), path)
                files.append(path)
        if pid == "role_title":
            for role in ("SHERIFF", "MURDERER"):
                scene, coll = _fresh()
                PL.make_role_title(role, coll)
                objs = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE", "FONT")]
                path = os.path.join(d, f"preview_{role.lower()}.png")
                _render(scene, _frame_camera(scene, objs), path)
                files.append(path)
        if pid == "knife":
            scene, coll = _fresh()
            PL.make_knife(coll)
            rig = bpy.data.objects["KNIFE_rig"]
            rest = PL.knife_bone_rotations(rig)
            PL.set_knife_bend(rig, 1.0)
            bent = PL.knife_bone_rotations(rig)
            objs = [o for o in bpy.data.objects if o.type == "MESH"]
            path = os.path.join(d, "preview_full_bend.png")
            _render(scene, _frame_camera(scene, objs, pad=1.6), path)
            PL.set_knife_bend(rig, 0.0)
            back = PL.knife_bone_rotations(rig)
            files.append(path)
            with open(os.path.join(d, "bend_check.json"), "w") as f:
                json.dump({"rest": rest, "full_bend": bent, "released": back, "returns_to_rest": back == rest}, f)
        made.append(pid)
        C.write_fragment(fragments, "prop", pid, {"id": pid, "files": [os.path.relpath(x, out) for x in files],
                                                  "text_exception": pid in PL.TEXT_PROPS})
    return made


def build_fx(out, fragments):
    """poof.mov (ProRes 4444 with alpha, 1080x1080, 30 fps, 0.6 s) + contact sheet, and pop_in.blend."""
    fx = os.path.join(out, "fx")
    os.makedirs(fx, exist_ok=True)
    mov = os.path.join(fx, "poof.mov")
    if not os.path.exists(mov):
        scene, coll = _fresh()
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.fps = 30
        frames = int(round(PL.POOF_SECONDS * 30))
        PL.make_poof(coll, (0, 0, 0), frame_start=1)
        cam = C.make_camera("CAM_poof", (0, -9, 0.3), (0, 0, 0.3), lens=40)
        scene.camera = cam
        scene.render.resolution_x = scene.render.resolution_y = 1080
        tmp = os.path.join(fx, "_poof_frames")
        os.makedirs(tmp, exist_ok=True)
        for f in range(1, frames + 2):
            scene.frame_set(f)
            scene.render.filepath = os.path.join(tmp, f"f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", os.path.join(tmp, "f%03d.png"),
                        "-frames:v", str(frames), "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt",
                        "yuva444p10le", mov], check=True)
        sheet = os.path.join(fx, "poof_contact_sheet.png")
        picks = [os.path.join(tmp, f"f{1 + int(round(t * 30)):03d}.png") for t in (0.0, 0.2, 0.4, 0.6)]
        args = []
        for p in picks:
            args += ["-i", p]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex",
                        "".join(f"[{i}:v]scale=360:360[s{i}];" for i in range(4)) +
                        "".join(f"[s{i}]" for i in range(4)) + "hstack=inputs=4,format=rgba[o];"
                        "color=c=0x9AA0A6:s=1440x360[bg];[bg][o]overlay[out]", "-map", "[out]", "-frames:v", "1", sheet],
                       check=True)
        for name in os.listdir(tmp):
            os.remove(os.path.join(tmp, name))
        os.rmdir(tmp)
        C.log(f"rendered {mov}")
    blend = os.path.join(fx, "pop_in.blend")
    if not os.path.exists(blend):
        scene, coll = _fresh()
        cube = K.box("PRP_pop_in_target", (1, 1, 1), (0, 0, 0), "#FFFFFF")
        PL.pop_in(cube, 1)
        act = cube.animation_data.action
        act.name = "POP_IN"
        act.use_fake_user = True
        C.save_blend(blend)
    C.write_fragment(fragments, "fx", "poof", {"id": "poof", "files": ["fx/poof.mov", "fx/poof_contact_sheet.png",
                                                                       "fx/pop_in.blend"],
                                              "seed": PL.POOF_SEED, "seconds": PL.POOF_SECONDS})


def build_plates(out, fragments, only):
    """plates/<plate_id>.png for every plate whose set .blend exists (old sets: camera added
    in memory only; the write-once .blend is never saved)."""
    for pid, cam in PLATE_CAMERAS.items():
        if only and pid not in only:
            continue
        path = os.path.join(out, "plates", f"{pid}.png")
        if os.path.exists(path):
            continue
        blend = os.path.join(out, "sets", f"{cam['set']}.blend")
        bpy.ops.wm.open_mainfile(filepath=blend)
        scene = bpy.context.scene
        obj = bpy.data.objects.get(f"CAM_{pid}") or C.make_camera(f"CAM_{pid}", cam["loc"], cam["target"],
                                                                  lens=cam["lens"])
        C.render_still(scene, obj, path, 1080, 1920)
        C.write_fragment(fragments, "plate", pid, {"id": pid, "set": cam["set"], "file": f"plates/{pid}.png"})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--spec", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--fragments", required=True)
    p.add_argument("--what", default="props,fx,plates")
    p.add_argument("--only", default="")
    args = p.parse_args(C.script_args())
    spec = C.load_spec(args.spec)
    C.configure(spec["look"])
    only = [x for x in args.only.split(",") if x]
    what = args.what.split(",")
    if "props" in what:
        build_props(args.out, args.fragments, only)
    if "fx" in what:
        build_fx(args.out, args.fragments)
    if "plates" in what:
        build_plates(args.out, args.fragments, only)


if __name__ == "__main__":
    main()
