"""Shot stager (Paste 11 Step B). Runs inside Blender.

blender --background --python stage_shot.py -- --jobs jobs.json

For each job (one shot of a schema 2 beat): open the set .blend read-only
(never saved back), add the town backdrop and the sky where an older set has
none, append the cast rigs from the masters and stand them on MARK_1..3,
pose them with the toy-like action library, place the props (pct tags,
buttons, role titles, items, bubbles, the one poof), frame the camera from
the plate + shot type, and render PNG frames. Writes a per-shot report json
(camera, head projections, render time) next to the frames.
"""

import argparse
import json
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402

import actions as A  # noqa: E402
import common as C  # noqa: E402
import kit as K  # noqa: E402
import props_lib as PL  # noqa: E402

SKY = "#A9DDF7"
HEAD_SLOT_PROPS = ("pct_tag", "chance_button", "role_title", "word_bubble", "empty_bubble", "sweater")
HAND_SLOT_PROPS = ("knife", "wand", "toy_gun", "ticket_pad", "ticket", "whistle", "old_sandwich", "needles",
                   "thesaurus")


# ---------------------------------------------------------------- scene setup

def add_sky(scene):
    """Camera rays see a light sky; lighting keeps the Paste 4 grey world (same light everywhere)."""
    world = scene.world
    if world is None or not world.use_nodes:
        return
    nt = world.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    sky = nt.nodes.new("ShaderNodeBackground")
    sky.inputs["Color"].default_value = C.hex_to_linear(SKY)
    sky.inputs["Strength"].default_value = 1.6
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg.outputs["Background"], mix.inputs[1])
    nt.links.new(sky.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def add_backdrop(job):
    coll = bpy.data.collections.new("TOWN_BACKDROP")
    bpy.context.scene.collection.children.link(coll)
    K.use_collection(coll)
    K.town_backdrop(f"bd_{job['set_id']}", y_from=48, y_to=170, x_half=90, seed=hash(job["set_id"]) % 97,
                    clear=[(-34, 34, -30, 47)])
    # Side rows so diagonal plates also see town, not void.
    for side, x0 in (("l", -95), ("r", 35)):
        rnd = random.Random(len(job["set_id"]) + (1 if side == "r" else 0))
        for i in range(5):
            for j in range(3):
                x = x0 + j * 20 + rnd.uniform(-2, 2)
                y = -20 + i * 14
                h = rnd.choice((7, 9, 11))
                K.box(f"SET_bd_{side}{i}{j}", (10, 9, h), (x, y, h / 2), rnd.choice(K.HOUSE_COLORS))
                K.wedge(f"SET_bd_{side}{i}{j}_roof", 10.8, 9.8, 3, (x, y, h), rnd.choice(K.ROOF_COLORS))


def append_character(member: dict):
    coll_name = member["collection"]
    with bpy.data.libraries.load(member["blend"], link=False) as (src, dst):
        if coll_name not in src.collections:
            raise KeyError(f"{member['blend']} has no collection {coll_name}")
        dst.collections = [coll_name]
    coll = dst.collections[0]
    bpy.context.scene.collection.children.link(coll)
    rig = next(o for o in coll.all_objects if o.type == "ARMATURE" and o.name.startswith(member["rig"]))
    return coll, rig


def build_generated(member: dict):
    """Extras, the hidden murderer and new characters: R6 from the kit spec (same bones as the cast)."""
    import build_cast as BC

    coll = bpy.data.collections.new(f"CHAR_{member['uid']}")
    bpy.context.scene.collection.children.link(coll)
    spec = dict(member["spec"], id=member["uid"])
    ch = BC.build_r6(spec, member["r6"], coll, member["face_png"])
    rig = ch.rig(f"RIG_{member['uid']}")
    for o in coll.objects:
        if o.name == f"{member['uid']}_face":
            o.name = f"{member['uid']}_face"
    return coll, rig


# ---------------------------------------------------------------- faces

def face_objects(coll):
    return [o for o in coll.all_objects if o.name.endswith("_face") and o.type == "MESH"]


def set_face(face_obj, png):
    if not png or not os.path.isfile(png):
        return
    mat = face_obj.active_material
    if mat is None or not mat.use_nodes:
        return
    tex = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None)
    if tex:
        mat = mat.copy()
        face_obj.active_material = mat
        tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")
        tex.image = bpy.data.images.load(png, check_existing=True)


def add_blinks(face_obj, blink_png, frames, fps, seed, sleeping=False):
    """Every visible character blinks every 2-4 s (randomized) unless sleeping."""
    if sleeping or not blink_png or not os.path.isfile(blink_png):
        return 0
    blink = face_obj.copy()
    blink.data = face_obj.data
    blink.name = face_obj.name + "_blink"
    for c in face_obj.users_collection:
        c.objects.link(blink)
    set_face(blink, blink_png)
    blink.matrix_parent_inverse = face_obj.matrix_parent_inverse.copy()
    rnd = random.Random(seed)
    t = rnd.uniform(0.4, 2.0)
    n = 0
    blink.hide_render = True
    blink.keyframe_insert("hide_render", frame=1)
    face_obj.hide_render = False
    face_obj.keyframe_insert("hide_render", frame=1)
    while t * fps < frames - 3:
        f = int(t * fps) + 1
        for obj, hidden_during in ((blink, False), (face_obj, True)):
            obj.hide_render = hidden_during
            obj.keyframe_insert("hide_render", frame=f)
            obj.hide_render = not hidden_during
            obj.keyframe_insert("hide_render", frame=f + max(2, int(0.12 * fps)))
        n += 1
        t += rnd.uniform(2.0, 4.0)
    return n


# ---------------------------------------------------------------- geometry helpers

def head_point(rig, top=False):
    pb = rig.pose.bones.get("Head")
    if pb is None:
        return rig.matrix_world.translation + Vector((0, 0, 2))
    return rig.matrix_world @ (pb.tail if top else (pb.head + pb.tail) / 2)


def hand_point(rig, side="R"):
    pb = rig.pose.bones.get(f"Arm.{side}")
    if pb is None:
        return head_point(rig)
    return rig.matrix_world @ pb.tail


def face_camera(rig, cam_loc):
    d = Vector(cam_loc) - rig.location
    rig.rotation_euler = (0, 0, math.atan2(d.x, -d.y))


def place_camera(job, subjects, cam_obj, shot, frames, fps, focus_rig, other_rig):
    """Start from the plate's position and look-at point, then apply the shot type."""
    P, T = Vector(job["plate"]["loc"]), Vector(job["plate"]["target"])
    lens = job["plate"].get("lens", 24)
    flat = Vector((P.x - T.x, P.y - T.y, 0))
    if flat.length < 1e-3:
        flat = Vector((0, -1, 0))
    flat.normalize()
    if focus_rig is not None:
        face = head_point(focus_rig)
        chest = focus_rig.matrix_world.translation + Vector((0, 0, max(1.2, face.z - focus_rig.location.z - 1.6)))
        # Look from in front of the subject, nudged toward the plate side.
        fwd = focus_rig.matrix_world.to_3x3() @ Vector((0, -1, 0))
        fwd.z = 0
        if fwd.length > 1e-3:
            fwd.normalize()
            flat = (flat * 0.45 + fwd * 0.55).normalized()
    else:
        face = T
        chest = T
    moves = []
    if shot in ("WIDE", "LOOP"):
        loc, tgt = P, T
    elif shot == "MEDIUM":
        loc, tgt, lens = chest + flat * 8.0 + Vector((0, 0, 0.8)), chest + Vector((0, 0, 0.4)), 35
    elif shot in ("CLOSE-UP", "REACTION"):
        # Head and shoulders: the head about 45% of the frame width, eyes near a third down.
        loc, tgt, lens = face + flat * 6.5 + Vector((0, 0, 0.2)), face + Vector((0, 0, -0.55)), 50
    elif shot == "INSERT":
        prop = job.get("_insert_point")
        p = Vector(prop) if prop else (hand_point(focus_rig) if focus_rig else T)
        loc, tgt, lens = p + flat * 3.0 + Vector((0, 0, 0.3)), p, 40
    elif shot == "HIGH ANGLE":
        loc, tgt, lens = chest + flat * 7.0 + Vector((0, 0, 7.0)), chest, 30
    elif shot == "LOW ANGLE":
        loc, tgt, lens = chest + flat * 5.0 + Vector((0, 0, -chest.z + 0.8)), face + Vector((0, 0, 0.4)), 28
    elif shot == "DICE LOW":
        loc, tgt, lens = chest + flat * 4.0, face, 28
        loc.z = 0.9
    elif shot == "TOP-DOWN":
        c = chest if focus_rig else T
        loc, tgt, lens = Vector((c.x, c.y - 0.5, c.z + 26)), Vector((c.x, c.y, 0)), 30
    elif shot == "OVER-SHOULDER":
        if other_rig is not None and focus_rig is not None:
            a = head_point(other_rig)
            b = head_point(focus_rig)
            d = (a - b)
            d.z = 0
            d.normalize()
            side = Vector((-d.y, d.x, 0)) * 0.9
            loc, tgt, lens = a + d * 2.2 + side + Vector((0, 0, 0.5)), b, 40
        else:
            loc, tgt, lens = face + flat * 5.0 + Vector((1.2, 0, 0.8)), face, 35
    elif shot == "PULL-BACK REVEAL":
        start = (face + flat * 6.5, face + Vector((0, 0, -0.55)))
        loc, tgt = P, T
        moves = [(1, start[0], start[1], 50), (frames, P, T, job["plate"].get("lens", 24))]
    elif shot == "REVEAL HOLD":
        end_loc = chest + flat * 8.0 + Vector((0, 0, 0.8))
        loc, tgt = P, T
        moves = [(1, P, T, job["plate"].get("lens", 24)), (frames, end_loc, chest + Vector((0, 0, 0.4)), 35)]
    else:
        loc, tgt = P, T
    loc = clear_camera(Vector(loc), Vector(tgt))
    cam_obj.location = loc
    C.look_at(cam_obj, tgt)
    cam_obj.data.lens = lens
    if moves:
        for f, l, t, ln in moves:
            cam_obj.location = clear_camera(Vector(l), Vector(t))
            C.look_at(cam_obj, t)
            cam_obj.data.lens = ln
            cam_obj.keyframe_insert("location", frame=f)
            cam_obj.keyframe_insert("rotation_euler", frame=f)
            cam_obj.data.keyframe_insert("lens", frame=f)
        for fc in _fcurves(cam_obj) + _fcurves(cam_obj.data):
            for kp in fc.keyframe_points:
                kp.interpolation = "SINE"
    else:
        # A slow 4% push-in so nothing is perfectly static.
        start = cam_obj.location.copy()
        cam_obj.keyframe_insert("location", frame=1)
        cam_obj.location = start + (Vector(tgt) - start) * 0.04
        cam_obj.keyframe_insert("location", frame=max(2, frames))
    return {"loc": [round(x, 2) for x in loc], "target": [round(x, 2) for x in tgt], "lens": lens}


def _fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and act.fcurves is not None:
        try:
            return list(act.fcurves)
        except TypeError:
            pass
    out = []
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out += list(bag.fcurves)
    return out


def clear_camera(loc: Vector, target: Vector) -> Vector:
    """If the camera is inside a mesh (or a wall blocks it), step it toward the target until clear."""
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    d = loc - target
    dist = d.length
    if dist < 1e-3:
        return loc
    hit, pos, _n, _i, obj, _m = scene.ray_cast(dg, target + d.normalized() * 0.6, d.normalized(), distance=dist - 0.6)
    if hit and obj is not None and not obj.name.startswith(("FX_", "PRP_")) and "_face" not in obj.name:
        name = obj.name
        if any(name.startswith(p) for p in ("SET_", "BLD_", "STR_", "INT_")) or "_bd_" in name or True:
            new = pos - d.normalized() * 0.4
            if (new - target).length > 1.5:
                return new
    return loc


# ---------------------------------------------------------------- props

def build_prop(spec, coll, rigs, frames, fps, pad, job):
    pid = spec["id"]
    on = spec.get("on")
    rig = rigs.get(on)
    loc = Vector(spec.get("loc", (0, 0, 0)))
    kw = {k: spec[k] for k in ("value", "state", "role") if k in spec}
    if pid == "pct_tag" and "value" not in kw:
        kw["value"] = job.get("percentages", {}).get(on, 7)
    obj = PL.BUILDERS[pid](coll=coll, loc=(0, 0, 0), **kw)
    stack = spec.get("stack", 0)
    if rig is not None and pid in HEAD_SLOT_PROPS:
        top = head_point(rig, top=True)
        offset = {"pct_tag": Vector((0, 0, 1.0 + stack * 1.15)), "chance_button": Vector((2.4, 0, 1.0)),
                  "role_title": Vector((0, 0, 2.4)), "word_bubble": Vector((1.5, -0.2, 0.2)),
                  "empty_bubble": Vector((1.5, -0.2, 0.0)), "sweater": Vector((0, -0.05, 0.95))}[pid]
        obj.location = top + offset
        obj.parent = rig
        obj.matrix_parent_inverse = rig.matrix_world.inverted()
        face = obj.location
        obj.rotation_euler = (0, 0, rig.rotation_euler.z)
        _ = face
    elif rig is not None and pid in HAND_SLOT_PROPS:
        bpy.context.view_layer.update()
        side = spec.get("hand", "R")
        hand = hand_point(rig, side)
        obj.parent = rig
        obj.parent_type = "BONE"
        obj.parent_bone = f"Arm.{side}" if rig.pose.bones.get(f"Arm.{side}") else ""
        world = rig.matrix_world.copy()
        world.translation = hand + Vector((0, -0.45, -0.05))
        obj.matrix_world = world
    else:
        anchor = Vector(job.get("_center", (0, 0, 0)))
        obj.location = anchor + loc
    t_off = pad
    if spec.get("pop") is not None:
        PL.pop_in(obj, 1 + int(round((spec["pop"] + t_off) * fps)), fps)
    if spec.get("poof") is not None:
        bpy.context.view_layer.update()
        PL.make_poof(coll, obj.matrix_world.translation, frame_start=1 + int(round((spec["poof"] + t_off) * fps)),
                     fps=fps, scale=spec.get("poof_scale", 0.8))
    if spec.get("rise"):
        z0 = obj.location.z
        obj.keyframe_insert("location", frame=1)
        obj.location.z = z0 + spec["rise"]
        obj.keyframe_insert("location", frame=frames)
    if spec.get("fade") is not None:
        f = 1 + int(round((spec["fade"] + t_off) * fps))
        obj.keyframe_insert("scale", frame=f)
        s = obj.scale.copy()
        obj.scale = (0, 0, 0)
        obj.keyframe_insert("scale", frame=f + int(0.3 * fps))
        obj.scale = s
    if spec.get("gone_at") is not None:  # vanish instantly (used with a poof)
        f = 1 + int(round((spec["gone_at"] + t_off) * fps))
        s = obj.scale.copy()
        obj.keyframe_insert("scale", frame=f - 1)
        obj.scale = (0, 0, 0)
        obj.keyframe_insert("scale", frame=f)
        obj.scale = s
    if pid == "chance_button" and spec.get("state", "SPIN").upper() == "SPIN":
        # Spinning: a fast wobble about the vertical axis.
        for k in range(0, frames + 1, max(1, fps // 10)):
            obj.rotation_euler.z = math.radians(25 * math.sin(k * 1.7))
            obj.keyframe_insert("rotation_euler", frame=1 + k)
    if pid == "knife" and spec.get("bonk") is not None:
        rig_k = next((o for o in obj.children_recursive if o.type == "ARMATURE"), None)
        f0 = 1 + int(round((spec["bonk"] + t_off) * fps))
        if rig_k is not None:
            for df, amt in ((0, 0.0), (2, 1.0), (5, -0.45), (8, 0.2), (11, 0.0)):
                PL.set_knife_bend(rig_k, amt, frame=f0 + df)
    if pid == "knife" and spec.get("droop"):
        rig_k = next((o for o in obj.children_recursive if o.type == "ARMATURE"), None)
        if rig_k is not None:
            f0 = 1 + int(round(((spec.get("pop") or 0) + 0.3 + t_off) * fps))
            for df, amt in ((0, -0.3), (3, 0.6), (6, 0.25), (9, 0.35)):
                PL.set_knife_bend(rig_k, amt, frame=f0 + df)
    bpy.context.view_layer.update()
    return obj


# ---------------------------------------------------------------- main

def render_job(job: dict) -> dict:
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=job["set_blend"])
    scene = bpy.context.scene
    C.configure(job.get("look", {}))
    fps = job["fps"]
    frames = job["frames"]
    pad = job.get("pad_seconds", 0.0)
    scene.render.fps = fps
    scene.frame_start, scene.frame_end = 1, frames
    if job.get("sky", True):
        add_sky(scene)
    if job.get("backdrop"):
        add_backdrop(job)
    coll = bpy.data.collections.new("SHOT")
    scene.collection.children.link(coll)
    K.use_collection(coll)
    marks = sorted([o for o in bpy.data.objects if o.name.startswith("MARK_")], key=lambda o: o.name)
    if not marks:
        marks = []
    cam_hint = Vector(job["plate"]["loc"])
    rigs, colls, report = {}, {}, {"index": job["index"], "heads": {}, "blinks": 0}
    placed = 0
    behind = 0
    for member in job["cast"]:
        if member.get("generated"):
            mcoll, rig = build_generated(member)
        else:
            mcoll, rig = append_character(member)
        uid = member.get("uid", member["id"])
        rigs[uid] = rig
        colls[uid] = mcoll
        if member.get("pos"):
            rig.location = Vector(member["pos"])
        elif placed < len(marks):
            rig.location = marks[placed].location.copy()
            placed += 1
        else:
            base = marks[0].location if marks else Vector((0, 0, 0))
            rig.location = base + Vector((-3.0 + (behind % 4) * 2.0, 2.0 + 2.0 * (behind // 4), 0))
            behind += 1
        rig.location.z = (marks[0].location.z if marks else 0.0) + member.get("z", 0.0)
        if member.get("scale"):
            rig.scale = (member["scale"],) * 3
        face_camera(rig, member.get("face_toward") or cam_hint)
        if member.get("yaw") is not None:
            rig.rotation_euler.z += math.radians(member["yaw"])
    bpy.context.view_layer.update()
    center = sum((r.location for r in rigs.values()), Vector()) / max(1, len(rigs)) if rigs else Vector(job["plate"]["target"])
    job["_center"] = tuple(center)

    # Actions (toy-like keys) and faces.
    for act in job.get("actions", []):
        rig = rigs.get(act["who"])
        if rig is None:
            continue
        A.apply(rig, act["act"], start=1 + int(round((act.get("start", 0) + pad) * fps)),
                end=1 + int(round((act.get("end", job["content_seconds"]) + pad) * fps)), fps=fps,
                seed=job["index"] * 31 + len(act["who"]))
    for member in job["cast"]:
        uid = member.get("uid", member["id"])
        expr = job.get("expressions", {}).get(uid, member.get("expression", "neutral"))
        faces_dir = member.get("faces_dir")
        for fo in face_objects(colls[uid]):
            if faces_dir:
                set_face(fo, os.path.join(faces_dir, f"swap_{expr}.png"))
                report["blinks"] += add_blinks(fo, os.path.join(faces_dir, "swap_blink.png"), frames, fps,
                                               seed=job["index"] * 7 + len(uid), sleeping=expr == "sleeping")

    # Props.
    insert_point = None
    for spec in job.get("props", []):
        obj = build_prop(spec, coll, rigs, frames, fps, pad, job)
        if spec.get("insert"):
            insert_point = tuple(obj.matrix_world.translation)
    if insert_point is None and job.get("props"):
        first = job["props"][0]
        o = bpy.data.objects.get({"pct_tag": f"PCT_{first.get('value', '')}"}.get(first["id"], ""))
        if o is not None:
            insert_point = tuple(o.matrix_world.translation)
    job["_insert_point"] = insert_point

    # Clock: the minute hand clicks to 12.
    if job.get("clock_click") is not None:
        hand = bpy.data.objects.get("CLOCK_minute")
        if hand is not None:
            f = 1 + int(round((job["clock_click"] + pad) * fps))
            hand.rotation_euler.y = math.radians(-6)
            hand.keyframe_insert("rotation_euler", frame=max(1, f - 1))
            hand.rotation_euler.y = 0.0
            hand.keyframe_insert("rotation_euler", frame=f)
            for fc in _fcurves(hand):
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"

    # Camera.
    cam_data = bpy.data.cameras.new("SHOTCAM")
    cam_data.clip_end = 800
    cam = bpy.data.objects.new("SHOTCAM", cam_data)
    scene.collection.objects.link(cam)
    focus = rigs.get(job.get("focus")) if job.get("focus") else None
    other = rigs.get(job.get("other")) if job.get("other") else None
    if focus is None and job["shot"] not in ("WIDE", "LOOP", "TOP-DOWN") and rigs:
        focus = next(iter(rigs.values()))
    report["camera"] = place_camera(job, rigs, cam, job["shot"], frames, fps, focus, other)
    if job.get("shake_at") is not None:
        f = 1 + int(round((job["shake_at"] + pad) * fps))
        base = cam.location.copy()
        cam.keyframe_insert("location", frame=f - 1)
        cam.location = base + Vector((0.12, 0, -0.08))
        cam.keyframe_insert("location", frame=f)
        cam.location = base
        cam.keyframe_insert("location", frame=f + 1)
    scene.camera = cam

    # Projected heads: faces 20-60% from the top, hidden heads outside the frame.
    scene.frame_set(1 + int(frames / 2))
    for uid, rig in rigs.items():
        p = world_to_camera_view(scene, cam, head_point(rig))
        report["heads"][uid] = {"x": round(p.x, 3), "y_from_top": round(1 - p.y, 3), "in_front": p.z > 0}
    for hid in job.get("hidden", []):
        rig = rigs.get(hid)
        if rig is None:
            continue
        for attempt in range(8):
            ok = True
            for f in range(1, frames + 1, max(1, frames // 6)):
                scene.frame_set(f)
                p = world_to_camera_view(scene, cam, head_point(rig, top=False))
                if p.z > 0 and -0.05 <= p.x <= 1.05 and -0.05 <= p.y <= 1.05:
                    ok = False
                    break
            if ok:
                break
            for fc in _fcurves(cam):
                cam.animation_data.action = None
                break
            cam.location.z -= 0.6
            C.look_at(cam, hand_point(rig) + Vector((0, 0, -0.6)))
        report["hidden_head_outside"] = ok
        report["heads"][hid]["hidden"] = True

    # Render.
    w, h = job["resolution"]
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if job.get("engine") == "workbench":
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "TEXTURE"  # face decals show; plain materials keep their color
        scene.display.shading.show_shadows = True
        scene.display.shading.shadow_intensity = 0.35
        scene.display.shading.show_cavity = False
        try:
            scene.display.shading.background_type = "VIEWPORT"
            scene.display.shading.background_color = tuple(C.hex_to_linear(SKY)[:3])
        except (AttributeError, TypeError):
            pass
        scene.world.color = tuple(C.hex_to_linear(SKY)[:3])
    else:
        try:
            scene.eevee.taa_render_samples = job.get("samples", 16)
        except AttributeError:
            pass
    os.makedirs(job["out_dir"], exist_ok=True)
    step = job.get("frame_step", 1)
    for f in range(1, frames + 1, step):
        path = os.path.join(job["out_dir"], f"f{f:04d}.png")
        if os.path.exists(path):
            continue
        scene.frame_set(f)
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
    report["render_seconds"] = round(time.time() - t0, 1)
    report["frames"] = frames
    with open(os.path.join(job["out_dir"], "report.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    C.log(f"shot {job['index']}: {job['shot']} in {job['set_id']}, {frames} frames, {report['render_seconds']}s")
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", required=True)
    args = p.parse_args(C.script_args())
    with open(args.jobs, encoding="utf-8") as f:
        jobs = json.load(f)
    for job in jobs:
        render_job(job)


if __name__ == "__main__":
    main()
