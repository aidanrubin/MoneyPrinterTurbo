"""Paste 13 kit builds and the style check. Runs inside Blender.

blender --background --python kit_build.py -- --job job.json

job.mode:
  building  {spec, out_blend, out_dir, town_wide_blend?, cell_center?}  -> blend, front.png, three_quarter.png,
            town_before.png / town_after.png
  prop      {spec, out_blend, out_dir}                                   -> blend, front.png, three_quarter.png
  act       {blend, collection, rig, out_dir, acts}                       -> act_<name>.png (one frame each)
  check     {blend, palette, exempt_text, out_json}                      -> style report json
Write-once: existing files are kept.
"""

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import actions as A  # noqa: E402
import common as C  # noqa: E402
import kit as K  # noqa: E402

PREVIEW = 1024
GREY = 0.82
TYPES = ("BLD", "STR", "INT", "CHR", "PRP", "SET", "CAM", "MARK")


def _fresh(name):
    C.reset_scene()
    scene = bpy.context.scene
    C.setup_look(scene)
    coll = bpy.data.collections.new(name)
    scene.collection.children.link(coll)
    K.use_collection(coll)
    return scene, coll


def _bbox(objs):
    bpy.context.view_layer.update()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in objs:
        if o.type in ("MESH", "CURVE", "FONT"):
            for corner in o.bound_box:
                p = o.matrix_world @ Vector(corner)
                lo, hi = Vector(map(min, lo, p)), Vector(map(max, hi, p))
    return lo, hi


def _previews(scene, objs, out_dir):
    lo, hi = _bbox(objs)
    center = (lo + hi) / 2
    size = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z, 0.5)
    dist = size * 1.35 / (2 * math.tan(math.atan(18.0 / 50.0))) + size / 2
    files = []
    for name, d in (("front", Vector((0, -1, 0.12))), ("three_quarter", Vector((0.75, -1, 0.45)))):
        cam = C.make_camera(f"STILL_{name}", center + d.normalized() * dist, center, lens=50)
        path = os.path.join(out_dir, f"{name}.png")
        C.render_still(scene, cam, path, PREVIEW, PREVIEW)
        files.append(path)
    for cam in [o for o in scene.objects if o.name.startswith("STILL_")]:
        bpy.data.objects.remove(cam, do_unlink=True)
    return files


def _town_before_after(job, coll_name, out_blend, out_dir):
    tw = job.get("town_wide_blend")
    if not tw or not os.path.isfile(tw):
        return []
    files = []
    cx, cy = job["cell_center"]
    half = job.get("cell_half", 12.5)
    for tag in ("before", "after"):
        path = os.path.join(out_dir, f"town_{tag}.png")
        if os.path.exists(path):
            files.append(path)
            continue
        bpy.ops.wm.open_mainfile(filepath=tw)
        scene = bpy.context.scene
        cam = bpy.data.objects.get("CAM_wide") or next(o for o in scene.objects if o.type == "CAMERA")
        if tag == "after":
            for o in list(scene.objects):
                if o.type != "MESH" or o.name.startswith(("STR_", "SET_town_wide_ground", "SET_tw_ground")):
                    continue
                p = o.matrix_world.translation
                if abs(p.x - cx) < half and abs(p.y - cy) < half:
                    bpy.data.objects.remove(o, do_unlink=True)
            with bpy.data.libraries.load(out_blend, link=False) as (src, dst):
                dst.collections = [coll_name]
            c = dst.collections[0]
            scene.collection.children.link(c)
            for o in c.objects:
                if o.parent is None:
                    o.location.x += cx
                    o.location.y += cy
        scene.render.resolution_percentage = 100
        scene.camera = cam
        scene.render.resolution_x, scene.render.resolution_y = 540, 960
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        files.append(path)
    return files


def build_building(job):
    spec = job["spec"]
    coll_name = f"BLD_{spec['id']}"
    scene, coll = _fresh(coll_name)
    objs = K.kit_building(spec)
    for extra in spec.get("interior", []):
        fn = getattr(K, f"kit_{extra['kind']}")
        objs += fn(f"{spec['id']}_{extra['kind']}{extra.get('n', '')}", tuple(extra["loc"]), *extra.get("args", []))
    files = _previews(scene, objs, job["out_dir"])
    C.save_blend(job["out_blend"])
    files += _town_before_after(job, coll_name, job["out_blend"], job["out_dir"])
    return {"objects": len(objs), "files": [job["out_blend"]] + files}


def build_prop(job):
    spec = job["spec"]
    scene, coll = _fresh(f"PRP_{spec['id']}")
    objs = K.kit_prop(spec)
    files = _previews(scene, objs, job["out_dir"])
    C.save_blend(job["out_blend"])
    return {"objects": len(objs), "files": [job["out_blend"]] + files}


def act_frames(job):
    files = []
    for act in job["acts"]:
        path = os.path.join(job["out_dir"], f"act_{act}.png")
        if os.path.exists(path):
            files.append(path)
            continue
        scene, _ = _fresh("ACT")
        with bpy.data.libraries.load(job["blend"], link=False) as (src, dst):
            dst.collections = [job["collection"]]
        c = dst.collections[0]
        scene.collection.children.link(c)
        rig = next(o for o in c.all_objects if o.type == "ARMATURE" and o.name.startswith(job["rig"]))
        rig.rotation_euler.z = 0.0
        A.apply(rig, act, 1, 30, 30)
        scene.frame_set(8)
        objs = [o for o in c.all_objects if o.type == "MESH"]
        lo, hi = _bbox(objs)
        center = (lo + hi) / 2
        dist = max(hi.z - lo.z, 4.0) * 1.6
        cam = C.make_camera("STILL_act", center + Vector((dist * 0.35, -dist, dist * 0.1)), center, lens=50)
        scene.camera = cam
        scene.render.resolution_x = scene.render.resolution_y = 768
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        files.append(path)
    return {"files": files}


def lineup(job):
    """The new character next to three cast members, front view, for scale and contrast."""
    path = os.path.join(job["out_dir"], "lineup.png")
    if os.path.exists(path):
        return {"files": [path]}
    scene, _ = _fresh("LINEUP")
    objs = []
    for i, m in enumerate(job["members"]):
        with bpy.data.libraries.load(m["blend"], link=False) as (src, dst):
            dst.collections = [m["collection"]]
        c = dst.collections[0]
        scene.collection.children.link(c)
        x = (i - (len(job["members"]) - 1) / 2) * 3.4
        for o in c.objects:
            if o.parent is None:
                o.location.x += x
        objs += [o for o in c.all_objects if o.type == "MESH"]
    lo, hi = _bbox(objs)
    center = (lo + hi) / 2
    w = max(hi.x - lo.x, (hi.z - lo.z) * 1.0)
    dist = w * 1.25 / (2 * math.tan(math.atan(18.0 / 50.0)))
    cam = C.make_camera("STILL_lineup", center + Vector((0, -dist, 0.4)), center, lens=50)
    scene.camera = cam
    scene.render.resolution_x = scene.render.resolution_y = PREVIEW
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return {"files": [path]}


# ---------------------------------------------------------------- style check

def _lab(rgb_lin):
    def srgb(c):
        return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055

    r, g, b = (srgb(max(0.0, min(1.0, c))) for c in rgb_lin[:3])

    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = lin(r), lin(g), lin(b)
    x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def _de(a, b):
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)))


def style_check(job):
    bpy.ops.wm.open_mainfile(filepath=job["blend"])
    pal = {k: _lab(C.hex_to_linear(v)) for k, v in job["palette"].items()}
    tol = float(job.get("delta_e", 6.0))
    exempt = tuple(job.get("exempt_text", []))
    chars_ok = bool(job.get("allow_character_colors", True))
    rep = {"blend": job["blend"], "objects": 0, "warnings": [], "errors": []}
    seen_mats = {}
    for o in bpy.data.objects:
        rep["objects"] += 1
        name = o.name
        prefix = name.split("_")[0]
        if o.type == "FONT" and not any(e in name for e in exempt):
            rep["errors"].append(f"text object {name} (sign boards are blank; only role-system props carry text)")
        if o.type in ("MESH", "FONT", "CURVE") and prefix not in TYPES and not chars_ok:
            rep["warnings"].append(f"{name}: not named <TYPE>_<id>_<part> (TYPE one of {', '.join(TYPES)})")
        if o.type == "MESH":
            faces = len(o.data.polygons)
            if faces > 2000:
                rep["warnings"].append(f"{name}: {faces} faces (over 2,000)")
            for slot in o.material_slots:
                m = slot.material
                if not m or m.name in seen_mats:
                    continue
                col = None
                if m.use_nodes and m.node_tree and m.node_tree.nodes.get("Principled BSDF"):
                    col = tuple(m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)
                if col is None:
                    seen_mats[m.name] = None
                    continue
                lab = _lab(col)
                best = min(pal.items(), key=lambda kv: _de(lab, kv[1]))
                d = _de(lab, best[1])
                seen_mats[m.name] = (best[0], round(d, 2))
                if d > tol:
                    msg = f"material {m.name} (on {name}) is ΔE {d:.1f} from the nearest palette color '{best[0]}'"
                    if prefix in ("CHR",) or name.split("_")[0] in job.get("character_ids", []) or chars_ok and prefix not in TYPES:
                        rep["warnings"].append(msg)
                    else:
                        rep["errors"].append(msg)
        if o.type == "MESH" and prefix in ("BLD", "STR", "INT", "SET"):
            for v in (o.location.x, o.location.y):
                if abs(v * 2 - round(v * 2)) > 0.02:
                    rep["warnings"].append(f"{name}: location {v:.3f} is off the 0.5-stud grid")
                    break
    rep["materials"] = seen_mats
    rep["passed"] = not rep["errors"]
    with open(job["out_json"], "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    return rep


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--job", required=True)
    args = p.parse_args(C.script_args())
    with open(args.job, encoding="utf-8") as f:
        job = json.load(f)
    if job.get("look"):
        C.configure(job["look"])
    if job.get("out_dir"):
        os.makedirs(job["out_dir"], exist_ok=True)
    mode = job["mode"]
    result = {"building": build_building, "prop": build_prop, "act": act_frames, "check": style_check,
              "lineup": lineup}[mode](job)
    out = job.get("result_json")
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
    C.log(f"kit_build {mode}: done")


if __name__ == "__main__":
    main()
