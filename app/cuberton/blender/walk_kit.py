"""Walk kit (Aidan, Dec 7: "for the future we need walking animations for the characters too"). Runs in Blender.

People (R15 rigs: Hips, Torso, Head, Arm/Forearm, Leg/Shin): a Roblox-style walk or run keyed on every frame
from one continuous gait, so it never snaps between held poses:
- thighs swing +-A, the swing leg bends its knee at passing, the planted leg stays straight;
- the hips drop by L * (1 - cos(planted thigh)) so the planted foot stays on the ground (no float, no sink);
- arms swing opposite the legs, forearms bend (a little on a walk, a lot on a run), the torso counter-twists;
- the cycle is scaled to the leg length: period * sqrt(L / L_ref), so tall and short characters stride differently.
The root is moved by stage_shot.pin_feet from the planted foot (rig["pin_walk"]), so the feet never skate.

Dice (the dog rig has only Body and Head): rig_dog_legs() adds four leg bones at stage time (the master file is
unchanged) and trot() swings the diagonal pairs, bobs the body and head and wags the tail. The dog's root moves at
exactly its stride speed, so the paws don't slide either.
"""

import math

import bpy
from mathutils import Vector

R = math.radians
L_REF = 2.0  # Joe's hip height in units: the reference leg for the cycle timings below
GAITS = {  # frames per cycle at 30 fps for L_REF, thigh swing, knee at passing, forearm bend, torso lean, arm share
    # reviewer walk-kit v1 #4 (M8.12): shoulders swing 25-35 deg opposite the legs, forearms near straight down
    # ep12 stills: the 16-frame cadence covered ~6 u/s, so a "walks in and stops" left the frame; a story walk is a
    # calmer 20-frame cycle with a 22 deg stride (~4.5 u/s for Joe), arms at 1.4x (31 deg)
    "walk": {"period": 20, "swing": 22.0, "knee": 48.0, "forearm": -6.0, "lean": 2.0, "arm": 1.4, "twist": 5.0},
    "run": {"period": 10, "swing": 42.0, "knee": 95.0, "forearm": -85.0, "lean": 11.0, "arm": 1.1, "twist": 8.0},
}
DOG_TROT = {"period": 10, "swing": 32.0, "bob": 0.05}


def _key(pb, frame, x=0.0, y=0.0, z=0.0):
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = (R(x), R(y), R(z))
    pb.keyframe_insert("rotation_euler", frame=frame)


def leg_length(rig) -> float:
    b = rig.pose.bones.get("Leg.L")
    return max(0.3, (b.bone.head_local.z if b is not None else L_REF) * rig.scale.z)


def period_frames(rig, gait: str, fps: int) -> float:
    return GAITS[gait]["period"] * fps / 30.0 * math.sqrt(leg_length(rig) / L_REF)


def stride_speed(rig, gait: str, fps: int) -> float:
    """Units per second the root travels: one planted-foot sweep (2 L sin A) every half cycle."""
    g = GAITS[gait]
    return 2 * leg_length(rig) * math.sin(R(g["swing"])) / (period_frames(rig, gait, fps) / 2 / fps)


def walk(rig, start: int, end: int, fps: int, gait: str = "walk", phase: float = 0.0):
    """Key a walk or run on every frame from start to end. Returns the cycle length in frames."""
    g = GAITS[gait]
    P = period_frames(rig, gait, fps)
    L = leg_length(rig)
    pbs = {n: rig.pose.bones.get(n) for n in ("Hips", "Torso", "Head", "Arm.L", "Arm.R", "Forearm.L", "Forearm.R",
                                              "Leg.L", "Leg.R", "Shin.L", "Shin.R")}
    hips = pbs["Hips"]
    rest_y = hips.location.y if hips is not None else 0.0
    ramp = max(1, int(round(P / 4)))  # ease into the gait over a quarter cycle (no pop from the standing pose)
    sides = []  # L69: the planted foot per frame (0 = L, 1 = R), for stage_shot.pin_feet; the lower foot is ambiguous
    for f in range(start, end + 1):
        k = min(1.0, (f - start) / ramp) if f - start < ramp else 1.0
        k = k * k * (3 - 2 * k)
        ph = 2 * math.pi * ((f - start) / P + phase)
        thL, thR = g["swing"] * math.sin(ph) * k, -g["swing"] * math.sin(ph) * k
        # the swing leg (thigh moving forward) bends its knee most at passing; the planted leg stays straight
        kneeL = g["knee"] * max(0.0, math.cos(ph)) ** 1.5 * k
        kneeR = g["knee"] * max(0.0, -math.cos(ph)) ** 1.5 * k
        planted = thR if math.cos(ph) > 0 else thL
        # L69: the hips drop for the planted thigh; a swing thigh further out would put its foot through the ground
        # (heel strike), so that knee bends just enough to clear it (shin ~ half the leg)
        swing_th = thL if math.cos(ph) > 0 else thR
        pen = L * (math.cos(R(abs(planted))) - math.cos(R(abs(swing_th))))
        if pen > 0:
            need = math.degrees(math.acos(max(-1.0, 1.0 - pen / (0.5 * L)))) + 1.0
            if math.cos(ph) > 0:
                kneeL = max(kneeL, need)
            else:
                kneeR = max(kneeR, need)
        # the planted foot is the leg swinging back (its thigh angle falling), ramp included
        k2 = min(1.0, (f + 1 - start) / ramp)
        k2 = k2 * k2 * (3 - 2 * k2)
        ph2 = 2 * math.pi * ((f + 1 - start) / P + phase)
        dL = g["swing"] * math.sin(ph2) * k2 - thL
        dR = -g["swing"] * math.sin(ph2) * k2 - thR
        sides.append(1 if dR < dL else 0)
        for side, th, kn in (("L", thL, kneeL), ("R", thR, kneeR)):
            if pbs[f"Leg.{side}"] is not None:
                _key(pbs[f"Leg.{side}"], f, x=-th)
            if pbs[f"Shin.{side}"] is not None:
                _key(pbs[f"Shin.{side}"], f, x=kn)
        for side, th, s in (("L", thR, -1), ("R", thL, 1)):  # each arm swings with the opposite leg
            if pbs[f"Arm.{side}"] is not None:
                _key(pbs[f"Arm.{side}"], f, x=-th * g["arm"], z=s * 4 * k)
            if pbs[f"Forearm.{side}"] is not None:
                fb = g["forearm"] * k * (1.0 + 0.25 * math.sin(ph) * s)
                _key(pbs[f"Forearm.{side}"], f, x=fb)
        if pbs["Torso"] is not None:
            _key(pbs["Torso"], f, x=-g["lean"] * k, y=g["twist"] * math.sin(ph) * k)
        if pbs["Head"] is not None:  # the head steadies against the twist and the lean
            _key(pbs["Head"], f, x=g["lean"] * 0.6 * k, y=-g["twist"] * 0.7 * math.sin(ph) * k)
        if hips is not None:
            hips.location = (hips.location.x, rest_y - L * (1 - math.cos(R(abs(planted)))), hips.location.z)
            hips.keyframe_insert("location", index=1, frame=f)  # the Hips bone points up: its local Y is world up
    # back to the standing pose over a quarter cycle after the walk ends
    for n, pb in pbs.items():
        if pb is not None and n != "Hips":
            _key(pb, end + ramp)
    if hips is not None:
        hips.location = (hips.location.x, rest_y, hips.location.z)
        hips.keyframe_insert("location", index=1, frame=end + ramp)
    rig["pin_walk"] = (start, end + ramp)
    # settling (L70): both legs return to rest and the root holds still (-1); pinning either foot here slid the
    # body back as that leg swung in
    rig["walk_planted"] = sides + [-1] * ramp
    rig["walk_gait"] = gait
    return P


DOG_LEGS = ("dog_leg0", "dog_leg1", "dog_leg2", "dog_leg3")  # front L, front R, back L, back R (x -, +; y -, +)


def rig_dog_legs(rig) -> list:
    """Add Leg.0-3 bones to a dog rig at stage time and parent each leg and paw mesh to its bone (world transform
    kept). Returns the new bone names; safe to call twice."""
    names = [f"Leg.{i}" for i in range(4)]
    if all(rig.data.bones.get(n) for n in names):
        return names
    prefix = rig.name[4:] if rig.name.startswith("RIG_") else "dog"
    legs = []
    for i in range(4):
        leg = bpy.data.objects.get(f"{prefix}_leg{i}") or next(
            (o for o in rig.children if o.name.split(".")[0].endswith(f"_leg{i}")), None)
        paw = bpy.data.objects.get(f"{prefix}_paw{i}") or next(
            (o for o in rig.children if o.name.split(".")[0].endswith(f"_paw{i}")), None)
        legs.append((leg, paw))
    if any(leg is None for leg, _ in legs):
        return []
    view = bpy.context.view_layer
    prev_active = view.objects.active
    for o in view.objects:
        o.select_set(False)
    view.objects.active = rig
    rig.select_set(True)
    hidden = rig.hide_get()
    rig.hide_set(False)
    bpy.ops.object.mode_set(mode="EDIT")
    inv = rig.matrix_world.inverted()
    body = rig.data.edit_bones.get("Body")
    for i, (leg, _) in enumerate(legs):
        top = inv @ (leg.matrix_world.translation + Vector((0, 0, leg.dimensions.z / 2)))
        eb = rig.data.edit_bones.new(names[i])
        eb.head = top
        eb.tail = Vector((top.x, top.y, 0.0))
        eb.parent = body
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.hide_set(hidden)
    for i, (leg, paw) in enumerate(legs):
        for o in (leg, paw):
            if o is None:
                continue
            mw = o.matrix_world.copy()
            o.parent = rig
            o.parent_type = "BONE"
            o.parent_bone = names[i]
            o.matrix_world = mw
    view.objects.active = prev_active
    return names


def trot(rig, start: int, end: int, fps: int, travel: bool = True):
    """Dice's trot: diagonal leg pairs swing together, the body bobs twice a cycle, the head nods, the tail wags.
    With travel the root moves forward (its -Y) at the stride speed."""
    names = rig_dog_legs(rig)
    if not names:
        return 0
    P = DOG_TROT["period"] * fps / 30.0
    A = DOG_TROT["swing"]
    pbs = [rig.pose.bones[n] for n in names]
    body, head = rig.pose.bones.get("Body"), rig.pose.bones.get("Head")
    leg_len = rig.data.bones[names[0]].head_local.z * rig.scale.z
    rest = body.location.copy() if body is not None else None
    for f in range(start, end + 1):
        ph = 2 * math.pi * (f - start) / P
        s = math.sin(ph)
        for i, pb in enumerate(pbs):
            sign = 1 if i in (0, 3) else -1  # front-left with back-right, front-right with back-left
            _key(pb, f, x=-A * s * sign)
        if body is not None:
            body.location = (rest.x, rest.y, rest.z - leg_len * (1 - math.cos(R(A * abs(s)))) + DOG_TROT["bob"] * abs(math.cos(ph)))
            body.keyframe_insert("location", frame=f)
        if head is not None:
            _key(head, f, x=3 * math.sin(2 * ph), z=4 * s)
    for pb in pbs:
        _key(pb, end + 3)
    if travel:
        speed = 2 * leg_len * math.sin(R(A)) / (P / 2 / fps)
        fwd = rig.matrix_world.to_3x3() @ Vector((0, -1, 0))
        fwd.z = 0
        fwd.normalize()
        loc0 = rig.location.copy()
        rig.keyframe_insert("location", frame=start)
        rig.location = loc0 + fwd * speed * (end - start) / fps
        rig.keyframe_insert("location", frame=end)
        rig.location = loc0
        for fc in _fcurves(rig):
            if fc.data_path == "location":
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
    rig["trot"] = (start, end)
    return P


def _fcurves(rig):
    ad = rig.animation_data
    if not ad or not ad.action:
        return []
    try:
        return list(ad.action.fcurves)
    except (AttributeError, TypeError):
        out = []
        for layer in getattr(ad.action, "layers", []):
            for strip in layer.strips:
                for bag in strip.channelbags:
                    out += list(bag.fcurves)
        return out
