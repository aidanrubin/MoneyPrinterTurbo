"""The action library (Paste 11 Step A). Runs inside Blender.

Stiff, snappy, toy-like motion: few keys, held poses, CONSTANT or short
linear in-betweens, no realistic follow-through. Every action works on every
cast rig because they share bone names (Hips, Torso, Head, Arm.L, Arm.R,
Leg.L, Leg.R); the dog rig has Body and Head.

Axis notes (measured on the Paste 4 rigs): an arm or leg bone points down,
so rotation X = -90 swings it forward toward the camera, Z = +90 (Arm.R) or
-90 (Arm.L) swings it out to the side; the head bone points up, so X = +30
tips the face down and Y turns the head left/right.
"""

import math
import random

R = math.radians

ACTION_NAMES = ("idle", "idle_still", "deadpan_idle", "walk_cycle", "turn_head_left", "turn_head_right", "look_down", "look_up",
                "point", "shrug", "wave", "talk_gesture", "sleep", "sit", "jump", "fall_over", "pet", "hold_item",
                "lift_overhead", "place_on", "write_ticket", "snip", "knit", "dice_wag", "dice_ears_up", "dice_sit", "dice_sat",
                "nod", "talk", "run", "cheer", "stare", "lean_in", "clap", "flip_book", "drop", "hands_up", "walk_by",
                "peek", "flex", "lift_reps", "shrug_loop", "hop", "circle_jump", "sit_still", "slow_look_up", "stand_still",
                "hop_travel", "wander", "jump_once", "stand_breathe", "sniff", "pat_arms", "look_around", "sip_mug")


# Per-character idle poses (review 3: nobody stands in the same stiff pose). Bone: (x, y, z) degrees; the
# upper-arm y twist swings a bent forearm across the body. Tuned on the R15 masters (pose sheet Dec 4).
IDLE_STYLES = {
    "hip": {"Arm.R": (0, -60, 25), "Forearm.R": (-80, 0, 0)},
    "hips_both": {"Arm.R": (0, -60, 25), "Forearm.R": (-80, 0, 0), "Arm.L": (0, 60, -25), "Forearm.L": (-80, 0, 0)},
    "crossed": {"Arm.R": (-15, -75, 0), "Forearm.R": (-105, 0, 0), "Arm.L": (-15, 75, 0), "Forearm.L": (-105, 0, 0)},
    "pocket": {"Arm.R": (-8, -30, -6), "Forearm.R": (-25, 0, 0)},
    "pocket_left": {"Arm.L": (-8, 30, 6), "Forearm.L": (-25, 0, 0), "Arm.R": (-20, 0, 0), "Forearm.R": (-45, 0, 0)},
    "bag": {"Arm.R": (-20, -35, 0), "Forearm.R": (-55, 0, 0), "Arm.L": (-20, 35, 0), "Forearm.L": (-55, 0, 0)},
    "talk": {"Arm.R": (-30, 0, 18), "Forearm.R": (-100, 0, 0)},
    "pin": {"Arm.R": (-25, 0, 0), "Forearm.R": (-70, 0, 0), "Arm.L": (0, 60, -25), "Forearm.L": (-80, 0, 0)},
    "sign_up": {"Arm.R": (-160, 0, 8), "Forearm.R": (-10, 0, 0), "Arm.L": (0, 60, -25), "Forearm.L": (-80, 0, 0)},
}
CAST_IDLE = {"marla": "hip", "brick": "crossed", "pip": "pocket_left", "pearl": "bag", "narrator_extra": "talk",
             "wren": "sign_up", "sal": "pocket", "bruno": "pin"}
EXTRA_IDLES = (None, "pocket", "crossed", "hip", None, "talk")


def idle_style(rig):
    """The rig's idle pose: a custom "idle_style" property wins, then the cast table, then a pick for extras."""
    if rig.get("idle_style") is not None:
        return rig["idle_style"] or None
    cid = rig.name[4:] if rig.name.startswith("RIG_") else rig.name
    if cid in CAST_IDLE:
        return CAST_IDLE[cid]
    if cid.startswith(("extra", "bg", "crowd")):
        return EXTRA_IDLES[sum(map(ord, cid)) % len(EXTRA_IDLES)]
    return None


def _pb(rig, name):
    pb = rig.pose.bones.get(name)
    if pb is not None:
        pb.rotation_mode = "XYZ"
    return pb


LOOK_UP_PITCH, LOOK_UP_EASE_S = 25.0, 0.67  # L65: degrees; 20 frames at 30 fps
HEAD_DOWN_MAX = 15.0  # L83 (p2 gate 04, shots 6/8): a person's head pitches down at most this far, so the eyes show
SIT_SETTLE_S, SIT_PITCH = 0.35, 18.0  # L77: Dice sits down on camera (s, degrees; the Body bone moves the whole mesh, so no drop)


def _key_rot(rig, bone, frame, x=0.0, y=0.0, z=0.0):
    pb = _pb(rig, bone)
    if pb is None:
        return
    if bone == "Head" and rig.pose.bones.get("Body") is None and not rig.get("head_down_ok"):
        x = min(x, HEAD_DOWN_MAX)  # L83: at 28 degrees the hair covered half of Joe's face (a "hair ball" on a phone)
    pb.rotation_euler = (R(x), R(y), R(z))
    pb.keyframe_insert("rotation_euler", frame=frame)


def _key_loc(rig, bone, frame, x=0.0, y=0.0, z=0.0):
    pb = rig.pose.bones.get(bone)
    if pb is None:
        return
    pb.location = (x, y, z)
    pb.keyframe_insert("location", frame=frame)


def _hold(rig, bone, start, end, **rot):
    _key_rot(rig, bone, start, **rot)
    _key_rot(rig, bone, end, **rot)


def _loop(rig, bone, start, end, period, poses, fps):
    """Alternate between poses every period/len(poses) seconds (held, snappy)."""
    step = max(1, int(round(period * fps / len(poses))))
    f, i = start, 0
    while f <= end:
        _key_rot(rig, bone, f, **poses[i % len(poses)])
        f += step
        i += 1


def _loop_smooth(rig, bone, start, end, period, poses, fps):
    """Like _loop, but the keys are spaced for a slow drift (breaths); _stepped's linear in-betweens keep it moving.
    L69: a shot shorter than one step still gets its second pose on the last frame (one key = frozen, L1)."""
    step = max(1, int(round(period * fps / len(poses))))
    if end - start < step:
        _key_rot(rig, bone, start, **poses[0])
        _key_rot(rig, bone, end, **poses[1 % len(poses)])
        return
    _loop(rig, bone, start, end, period, poses, fps)


def _hang_arms(rig, start, end, fps):
    """L69: arms hanging with a slight drift (the deadpan_idle arms), for head-only actions on people (L7)."""
    if rig.pose.bones.get("Forearm.R") is None:
        return
    for side, k in (("L", 1), ("R", -1)):
        _key_rot(rig, f"Arm.{side}", start, x=-4, z=k * 4)
        _key_rot(rig, f"Arm.{side}", start + max(2, min(end - start, int(1.4 * fps))), x=3, z=k * 5)
        _key_rot(rig, f"Forearm.{side}", start, x=-6)
        _key_rot(rig, f"Forearm.{side}", end, x=-10)


def _bob(rig, start, end, fps, amp=0.04, period=1.0, bone="Hips"):
    step = max(1, int(period * fps / 2))
    f, up = start, False
    while f <= end:
        _key_loc(rig, bone, f, 0, amp if up else 0.0, 0)  # bone-local Y is world up for Hips
        f += step
        up = not up


def apply(rig, act: str, start: int, end: int, fps: int, seed: int = 0):
    """Key one action on a rig between frames start and end."""
    end = max(end, start + 1)
    dog = rig.pose.bones.get("Body") is not None
    rnd = random.Random(seed)
    a = act
    forward = a in ("walk_by", "wander")  # walks the way they face (the rig is turned sideways)
    if forward:
        a = "walk_cycle"
    travel = a == "hop_travel"  # Aidan: Guests move around the town, not only hop in place
    if travel:
        a = "hop"
    once = a == "jump_once"  # Guest part 2: the blank Guest's one jump (a single hop, then it stands and breathes)
    if once:
        a = "hop"
    if a in ("idle",):
        # Alive, not frozen: a bob, a glance one way then the other, and a small arm sway.
        _bob(rig, start, end, fps, 0.05, rnd.uniform(0.8, 1.1), "Body" if dog else "Hips")
        side = rnd.choice((1, -1))
        span = end - start
        _key_rot(rig, "Head", start)
        _key_rot(rig, "Head", start + int(span * 0.3), y=18 * side, x=-4)
        _key_rot(rig, "Head", start + int(span * 0.7), y=-12 * side, x=3)
        _key_rot(rig, "Head", end, y=-12 * side, x=3)
        if not dog:
            pose = IDLE_STYLES.get(idle_style(rig) or "", {}) if rig.pose.bones.get("Forearm.R") else {}
            if "Arm.R" not in pose:
                _loop(rig, "Arm.R", start, end, rnd.uniform(1.4, 1.8), [{"x": -8}, {"x": 6}], fps)
            if "Arm.L" not in pose:
                _loop(rig, "Arm.L", start, end, rnd.uniform(1.4, 1.8), [{"x": 6}, {"x": -8}], fps)
            for bone, (x, y, z) in pose.items():  # held, with a small breathing drift so it never freezes
                k = 1 if bone.endswith(".R") else -1
                _loop(rig, bone, start, end, rnd.uniform(1.8, 2.4),
                      [{"x": x, "y": y, "z": z}, {"x": x - 4 * (1 if "Fore" in bone else 0) + 2, "y": y, "z": z + k}], fps)
            if pose:  # weight on one hip, head tilted the other way
                _hold(rig, "Torso", start, end, z=3 * side)
                _key_rot(rig, "Head", start, z=-6 * side)
                _key_rot(rig, "Head", start + int(span * 0.3), y=18 * side, x=-4, z=-6 * side)
                _key_rot(rig, "Head", start + int(span * 0.7), y=-12 * side, x=3, z=-6 * side)
                _key_rot(rig, "Head", end, y=-12 * side, x=3, z=-6 * side)
    elif a in ("idle_still", "stare"):
        for b in ("Head",):
            _hold(rig, b, start, end)
    elif a == "deadpan_idle":
        # director rev 3 (20.1): Joe in the dread hold. Arms hang (no idle-style talk arm), a slow breath and a
        # tiny arm drift so he never freezes (L1/L7), head level, looking out.
        _bob(rig, start, end, fps, 0.025, rnd.uniform(1.0, 1.2), "Hips")
        for side, k in (("L", 1), ("R", -1)):  # the Guest stand_still arms (gate-approved): hanging, a slight drift
            _key_rot(rig, f"Arm.{side}", start, x=-4, z=k * 4)
            _key_rot(rig, f"Arm.{side}", start + max(2, min(end - start, int(1.4 * fps))), x=3, z=k * 5)
            _key_rot(rig, f"Forearm.{side}", start, x=0)
            _key_rot(rig, f"Forearm.{side}", end, x=0)
        _hold(rig, "Head", start, end)
    elif a in ("walk_cycle", "run") and dog:  # walk kit: Dice trots (stage-time leg bones), paws don't slide
        import walk_kit

        walk_kit.trot(rig, start, end, fps)
    elif a in ("walk_cycle", "run"):
        # walk kit (Aidan, Dec 7): a continuous Roblox-style gait scaled to the leg length; the root follows the
        # planted foot (stage_shot.pin_feet), always along the way the character faces (L33: no crab walk)
        import walk_kit

        walk_kit.walk(rig, start, end, fps, gait="run" if a == "run" else "walk", phase=rnd.uniform(0, 1))
    elif a in ("turn_head_left", "turn_head_right"):
        y = 35 if a == "turn_head_left" else -35
        _key_rot(rig, "Head", start)
        _key_rot(rig, "Head", start + int(0.15 * fps), y=y)
        _key_rot(rig, "Head", end, y=y)
        _hang_arms(rig, start, end, fps)
    elif a == "look_down":
        _key_rot(rig, "Head", start)
        _key_rot(rig, "Head", start + int(0.15 * fps), x=28)
        _key_rot(rig, "Head", end, x=28)
        _hang_arms(rig, start, end, fps)
    elif a == "stand_still":  # a Guest standing for its close-up: a breath and a slight arm drift, never frozen (L1)
        _key_rot(rig, "Torso", start, x=0)
        _key_rot(rig, "Torso", start + max(2, min(end - start, int(1.2 * fps))), x=-3)
        for side, k in (("L", 1), ("R", -1)):
            _key_rot(rig, f"Arm.{side}", start, x=-4, z=k * 4)
            _key_rot(rig, f"Arm.{side}", start + max(2, min(end - start, int(1.4 * fps))), x=3, z=k * 5)
    elif a == "slow_look_up":  # beat 20: the head tilts up toward the space above Joe's head
        # L65 (gate 9, shot 42): the old keys rolled the head (z) and kept drifting for 3 s, so it read as a
        # tilt, not a look. Pitch only plus a yaw toward the target (rig["look_yaw"]), roll 0, eased in over
        # ~20 frames at 30 fps, then held dead still.
        yaw = float(rig.get("look_yaw", 0.0))
        _key_rot(rig, "Head", start)
        _key_rot(rig, "Head", start + max(2, int(round(LOOK_UP_EASE_S * fps))), x=-LOOK_UP_PITCH, y=yaw)
        _key_rot(rig, "Head", end, x=-LOOK_UP_PITCH, y=yaw)
    elif a == "stand_breathe":  # Guest part 2: the blank Guest. A slow breath loop, arms hanging, head level (L1)
        _loop_smooth(rig, "Torso", start, end, 3.2, [{"x": 0}, {"x": -3}], fps)
        for side, k in (("L", 1), ("R", -1)):
            _loop_smooth(rig, f"Arm.{side}", start, end, 3.2, [{"x": -2, "z": k * 3}, {"x": 2, "z": k * 4}], fps)
        # L78 (p2 gate 02): a held head left 21 identical frames in a locked close-up where the breath turned
        # round; a head drift on its own period keeps the frame alive between breaths
        _loop_smooth(rig, "Head", start, end, 2.3, [{"x": 0, "z": 0}, {"x": -3, "z": 3}], fps)
    elif a == "sniff" and dog:  # Dice dips his nose twice, quick, then looks up
        for k, d in enumerate((0.0, 0.35)):
            f0 = start + int(d * fps)
            _key_rot(rig, "Head", f0, x=0)
            _key_rot(rig, "Head", f0 + max(1, int(0.1 * fps)), x=22)
            _key_rot(rig, "Head", f0 + max(2, int(0.17 * fps)), x=14)
            _key_rot(rig, "Head", f0 + max(3, int(0.25 * fps)), x=22)
        _key_rot(rig, "Head", start + int(0.9 * fps), x=-8)
        _key_rot(rig, "Head", end, x=-8)
    elif a == "pat_arms":  # Joe checks he's still there: both hands pat his own sides/pockets, head down (L69:
        # the old cross-body pat put both hands inside the torso, L20)
        p = max(4, int(0.28 * fps))
        for side, k in (("R", -1), ("L", 1)):
            _key_rot(rig, f"Arm.{side}", start, x=-4, z=k * 4)
            _key_rot(rig, f"Forearm.{side}", start, x=-6)
        f = start + max(2, int(0.15 * fps))
        i = 0
        while f <= end:
            for side, k in (("R", -1), ("L", 1)):
                _key_rot(rig, f"Arm.{side}", f, x=-12 if i % 2 == 0 else -6, z=k * 10)
                _key_rot(rig, f"Forearm.{side}", f, x=-30 if i % 2 == 0 else -14)
            f += max(2, p // 2)
            i += 1
        _key_rot(rig, "Head", start, x=0)
        _key_rot(rig, "Head", start + p, x=24)  # looks down at himself
        _key_rot(rig, "Head", end, x=18)
    elif a == "look_around":  # a glance one way, then the other
        span = end - start
        _key_rot(rig, "Head", start)
        _key_rot(rig, "Head", start + max(2, int(span * 0.25)), y=30)
        _key_rot(rig, "Head", start + max(3, int(span * 0.6)), y=-28)
        _key_rot(rig, "Head", end, y=-28)
        _bob(rig, start, end, fps, 0.02, 1.1, "Hips")
        _hang_arms(rig, start, end, fps)
    elif a == "sip_mug":  # Joe holds a mug (stage_shot gives him one) and lifts it to his mouth once a cycle
        _key_rot(rig, "Arm.R", start, x=-35, y=-20)
        _key_rot(rig, "Forearm.R", start, x=-95)
        lift = start + max(3, int(0.6 * fps))
        _key_rot(rig, "Arm.R", lift, x=-35, y=-20)
        _key_rot(rig, "Arm.R", lift + max(2, int(0.25 * fps)), x=-60, y=-30)
        _key_rot(rig, "Forearm.R", lift + max(2, int(0.25 * fps)), x=-120)
        _key_rot(rig, "Head", lift + max(2, int(0.25 * fps)), x=-8)
        back = lift + max(5, int(0.9 * fps))
        _key_rot(rig, "Arm.R", back, x=-35, y=-20)
        _key_rot(rig, "Forearm.R", back, x=-95)
        _key_rot(rig, "Head", back, x=0)
        _key_rot(rig, "Arm.R", end, x=-33, y=-20)
        _key_rot(rig, "Forearm.R", end, x=-95)
        _loop_smooth(rig, "Arm.L", start, end, 2.2, [{"x": -4, "z": 4}, {"x": 2, "z": 5}], fps)
        _bob(rig, start, end, fps, 0.02, 1.2, "Hips")
        rig["mug"] = True
    elif a == "look_up":
        _key_rot(rig, "Head", start)
        _key_rot(rig, "Head", start + int(0.15 * fps), x=-22)
        _key_rot(rig, "Head", end, x=-22)
        _hang_arms(rig, start, end, fps)
    elif a in ("hop", "circle_jump") and not dog:
        # Everyone Is a Guest: the old-game newcomer jump. Crouch 3 f, launch, arms up at the top, land soft.
        # hop: one hop every ~0.55 s on the spot; circle_jump: hops while turning one full circle per 1.2 s.
        # motion study §9 (Roblox-default jump): 2 f crouch, 11 f parabolic air (12 f with the full spin), 2 f land
        # squash; ~15 f a cycle at 30 fps; height 1.2 +-10% per Guest; crowd phase offset 0-14 f
        k30 = fps / 30.0
        crouch, air, land = max(1, round(2 * k30)), max(3, round((12 if a == "circle_jump" else 11) * k30)), \
            max(1, round(2 * k30))
        period = crouch + air + land
        H = 1.2 * rnd.uniform(0.9, 1.1)
        # crowds never hop in lockstep; L69: a single jump starts on its cue (the offset skipped the only hop)
        f = start if once else start + rnd.randint(0, min(period - 1, round(14 * k30)))
        turn = 0.0
        airs = []  # (lift-off, apex, landing) frames: a travelling hop moves only while its feet are off the ground
        while f <= (start if once else end + period):
            up, down = f + crouch, f + crouch + air
            top = up + air // 2
            keys = [(f, 0.0, 0, 10), (up, -0.18, -25, 15)]
            for i in range(1, air):  # a real parabola, keyed every frame of the air
                u = i / air
                arm = 165 if 0.2 <= u <= 0.8 else 125  # gate 8.1: no arms-out-sideways A-pose between poses
                keys.append((up + i, 4 * H * u * (1 - u), -12, arm))
            keys += [(down, -0.12, -18, 20), (down + land, 0.0, 0, 10)]  # land squash, then stand
            for fr, h, leg, arm in keys:
                _key_loc(rig, "Hips", fr, 0, h, 0)
                for side, k in (("L", 1), ("R", -1)):
                    _key_rot(rig, f"Leg.{side}", fr, x=leg)
                    _key_rot(rig, f"Shin.{side}", fr, x=-2 * leg)
                    # gate 9.1: at the apex the upper arms spread ~35 deg so the hands clear the head's corners (gate rev 3)
                    # (rev 4: +z on Arm.L / -z on Arm.R swings outward; the old -k sign pulled the hands over the head)
                    _key_rot(rig, f"Arm.{side}", fr, x=-arm, z=k * (20 if arm > 100 else -arm * 0.06))  # abduct before raising (gate: hands never cross the face)
                if a == "circle_jump":  # one linear 360 spin per jump, only in the air
                    _key_rot(rig, "Hips", fr, y=turn + 360.0 * min(1.0, max(0.0, (fr - up) / air)))
            if a == "circle_jump":
                turn += 360.0
            airs.append((up, top, down))
            f += period
        if travel:  # hops forward the way the Guest faces, ~1.2 units a second, feet planted between hops
            import mathutils

            loc0 = rig.location.copy()
            step = rig.matrix_world.to_3x3() @ mathutils.Vector((0, -1, 0)) * 1.2 * period / fps
            pos = loc0.copy()
            rig.location = pos
            rig.keyframe_insert("location", frame=start)
            for up, top, down in airs:
                if up > end:
                    break
                if down - up < 3:
                    continue
                rig.location = pos
                # L33: moves only once both feet are well clear (halfway to the top), lands still
                rig.keyframe_insert("location", frame=max(start, up + max(1, (top - up) // 2)))
                pos = pos + step
                rig.location = pos
                rig.keyframe_insert("location", frame=down - 1)
            rig.location = loc0
        if once:  # then stand and breathe (never frozen, L1)
            land_f = start + period + 1
            _key_rot(rig, "Torso", land_f, x=0)
            _key_rot(rig, "Torso", land_f + max(2, min(end - land_f, int(1.3 * fps))), x=-3)
    elif a == "sit_still":  # the no-number Guest: sits on the mat, perfectly still but for one breath
        _hold(rig, "Leg.L", start, end, x=-90)
        _hold(rig, "Leg.R", start, end, x=-90)
        _hold(rig, "Shin.L", start, end, x=90)
        _hold(rig, "Shin.R", start, end, x=90)
        # gate G10: hands rest on the knees (upper arm down-forward, forearm bent onto the thigh); straight
        # forearms stuck out level and read as a couch
        _hold(rig, "Arm.R", start, end, x=-45, z=3)  # gate 20.1: hands reach the knees, forearms angle down
        _hold(rig, "Arm.L", start, end, x=-45, z=-3)
        _hold(rig, "Forearm.R", start, end, x=-12)
        _hold(rig, "Forearm.L", start, end, x=-12)
        _key_loc(rig, "Hips", start, 0, -1.25, 0)
        _key_loc(rig, "Hips", end, 0, -1.25, 0)
        # one slow breath (gate G1): a lean that always moves, even in a shot shorter than one breath
        _key_rot(rig, "Torso", start, x=0)
        _key_rot(rig, "Torso", start + max(2, min(end - start, int(1.2 * fps))), x=-3)
        if end - start > int(2.4 * fps):
            _key_rot(rig, "Torso", start + int(2.4 * fps), x=0)
            _key_rot(rig, "Torso", end, x=-2)
    elif a == "point":
        _key_rot(rig, "Arm.R", start)
        _key_rot(rig, "Arm.R", start + int(0.12 * fps), x=-90, z=12)
        _key_rot(rig, "Arm.R", end, x=-90, z=12)
    elif a == "shrug_loop":  # review 5: a shrug that keeps going ("except me")
        for side, z in (("Arm.R", 35), ("Arm.L", -35)):
            _loop(rig, side, start, end, 1.0, [{"x": -30, "z": z}, {"x": -12, "z": z * 0.4}], fps)
        _loop(rig, "Head", start, end, 1.0, [{"z": 10}, {"z": 2}], fps)
    elif a == "peek":  # duck down behind something and pop back up, on a loop
        step = max(1, int(round(0.6 * fps)))
        f, down = start, False
        while f <= end:
            _key_loc(rig, "Hips", f, 0, -1.3 if down else 0.0, 0)
            f += step
            down = not down
        _loop(rig, "Head", start, end, 1.2, [{"x": -6}, {"x": 4}], fps)
    elif a == "flex":  # both arms up in a double-biceps flex, pulsing
        for side, z in (("Arm.R", 85), ("Arm.L", -85)):
            _loop(rig, side, start, end, 0.8, [{"x": -15, "z": z}, {"x": -5, "z": z * 0.9}], fps)
    elif a == "lift_reps":  # pressing a bar up and down
        for side in ("Arm.R", "Arm.L"):
            _loop(rig, side, start, end, 1.0, [{"x": -170}, {"x": -95}], fps)
    elif a == "shrug":
        for side, z in (("Arm.R", 35), ("Arm.L", -35)):
            _key_rot(rig, side, start)
            _key_rot(rig, side, start + int(0.15 * fps), x=-30, z=z)
            _key_rot(rig, side, end, x=-30, z=z)
        _key_rot(rig, "Head", start + int(0.15 * fps), z=10)
    elif a == "wave":
        _key_rot(rig, "Arm.R", start)
        _loop(rig, "Arm.R", start + int(0.1 * fps), end, 0.5, [{"x": -10, "z": 150}, {"x": -10, "z": 120}], fps)
    elif a in ("talk_gesture",):
        _loop(rig, "Arm.R", start, end, 0.8, [{"x": -45}, {"x": -60, "z": 15}], fps)
    elif a == "talk":
        _loop(rig, "Head", start, end, 0.5, [{"x": -4}, {"x": 4}], fps)
        if not dog and rig.pose.bones.get("Forearm.R"):  # gate G7: arms in and swaying, never a stiff A-pose
            for side, k in (("L", 1), ("R", -1)):
                _loop(rig, f"Arm.{side}", start, end, 1.6, [{"x": -7, "z": k * 9}, {"x": 5, "z": k * 7}], fps)
                _loop(rig, f"Forearm.{side}", start, end, 1.6, [{"x": -14}, {"x": -6}], fps)
            _bob(rig, start, end, fps, 0.03, 1.6, "Hips")
    elif a == "nod":
        _loop(rig, "Head", start, end, 0.6, [{"x": 18}, {"x": -3}], fps)
    elif a == "sleep":
        if dog:
            _hold(rig, "Head", start, end, x=-20)
        else:
            rig["head_down_ok"] = True  # asleep: the face doesn't need to read
            _hold(rig, "Head", start, end, x=32, z=12)
            _hold(rig, "Torso", start, end, x=8)
            _hold(rig, "Arm.R", start, end, z=-6)
            _hold(rig, "Arm.L", start, end, z=6)
        _bob(rig, start, end, fps, 0.05, 2.0, "Body" if dog else "Hips")
    elif a == "sit":
        _hold(rig, "Leg.L", start, end, x=-90)
        _hold(rig, "Leg.R", start, end, x=-90)
        if rig.pose.bones.get("Shin.L") is None:  # R6: drop the hips; R15 is placed on the seat by the stager
            _key_loc(rig, "Hips", start, 0, -0.9, 0)
            _key_loc(rig, "Hips", end, 0, -0.9, 0)
        else:  # lean back a little, upper arms forward so the hands rest on the lap
            _hold(rig, "Torso", start, end, x=5)
            _hold(rig, "Arm.R", start, end, x=-30, y=-20, z=2)  # hands in the lap (review 3)
            _hold(rig, "Arm.L", start, end, x=-30, y=20, z=-2)
    elif a in ("jump", "cheer", "dice_ears_up"):
        if a == "cheer":
            _hold(rig, "Arm.R", start, end, z=160)
            _hold(rig, "Arm.L", start, end, z=-160)
        if a == "dice_ears_up":
            _key_rot(rig, "Head", start)
            _key_rot(rig, "Head", start + int(0.1 * fps), x=-25 if not dog else 0, z=0)
            _hold(rig, "Head", start + int(0.1 * fps), end, x=-25 if not dog else 0)
        bone = "Body" if dog else "Hips"
        mid = start + int(0.2 * fps)
        _key_loc(rig, bone, start, 0, 0, 0)
        _key_loc(rig, bone, mid, 0, 0.9 if not dog else 0.35, 0)
        _key_loc(rig, bone, mid + int(0.2 * fps), 0, 0, 0)
    elif a == "fall_over":
        rig.keyframe_insert("rotation_euler", frame=start)
        rz = rig.rotation_euler.copy()
        rig.rotation_euler = (R(-88), rz.y, rz.z)
        rig.keyframe_insert("rotation_euler", frame=start + int(0.25 * fps))
        rig.keyframe_insert("rotation_euler", frame=end)
        rig.rotation_euler = rz
    elif a == "pet":
        _hold(rig, "Torso", start, end, x=30)
        _loop(rig, "Arm.R", start, end, 0.5, [{"x": -60}, {"x": -40}], fps)
    elif a in ("hold_item",):
        _hold(rig, "Arm.R", start, end, x=-70)
    elif a in ("lift_overhead",):
        for side in ("Arm.R", "Arm.L"):
            _key_rot(rig, side, start, x=-60)
            _key_rot(rig, side, start + int(0.3 * fps), x=-170)
            _key_rot(rig, side, end, x=-170)
    elif a == "place_on":
        for side in ("Arm.R", "Arm.L"):
            _key_rot(rig, side, start, x=-150)
            _key_rot(rig, side, start + int(0.35 * fps), x=-80)
            _key_rot(rig, side, end, x=-80)
    elif a == "write_ticket":
        _hold(rig, "Arm.L", start, end, x=-55)
        _loop(rig, "Arm.R", start, end, 0.3, [{"x": -60, "z": 4}, {"x": -55, "z": -4}], fps)
        _hold(rig, "Head", start, end, x=20)
    elif a == "snip":
        _loop(rig, "Arm.R", start, end, 0.35, [{"x": -120}, {"x": -110, "z": 8}], fps)
    elif a == "knit":
        _loop(rig, "Arm.R", start, end, 0.4, [{"x": -70, "z": -10}, {"x": -60, "z": -4}], fps)
        _loop(rig, "Arm.L", start, end, 0.4, [{"x": -60, "z": 4}, {"x": -70, "z": 10}], fps)
        _hold(rig, "Head", start, end, x=18)
    elif a == "dice_wag":
        _loop(rig, "Body", start, end, 0.25, [{"z": 7}, {"z": -7}], fps)
        _bob(rig, start, end, fps, 0.08, 0.5, "Body")
    elif a == "dice_sat":  # already sitting (a later shot of the same sit): held tilt, breath and head drift
        _hold(rig, "Body", start, end, x=-SIT_PITCH)
        _loop_smooth(rig, "Head", start, end, 2.4, [{"x": 0, "z": 0}, {"x": -4, "z": 3}], fps)
    elif a == "dice_sit":  # L69: sitting, with a slow breath and a small head drift (a held pose froze him, L1)
        # L77 (part 2 gate 01): a sit that starts already held never reads as "sat down", least of all from the front.
        # Dice now settles from standing: the body tips back over SIT_SETTLE_S, then holds
        s1 = min(end, start + max(2, int(round(SIT_SETTLE_S * fps))))
        _key_rot(rig, "Body", start, x=0)
        _key_rot(rig, "Body", s1, x=-SIT_PITCH)
        _key_rot(rig, "Body", end, x=-SIT_PITCH)
        _loop_smooth(rig, "Head", start, end, 2.4, [{"x": 0, "z": 0}, {"x": -4, "z": 3}], fps)
    elif a == "lean_in":
        _key_rot(rig, "Torso", start)
        _key_rot(rig, "Torso", start + int(0.25 * fps), x=18)
        _key_rot(rig, "Torso", end, x=18)
    elif a == "clap":
        _loop(rig, "Arm.R", start, end, 0.3, [{"x": -70, "z": -20}, {"x": -70, "z": 5}], fps)
        _loop(rig, "Arm.L", start, end, 0.3, [{"x": -70, "z": 20}, {"x": -70, "z": -5}], fps)
    elif a == "flip_book":
        _hold(rig, "Arm.L", start, end, x=-60)
        _loop(rig, "Arm.R", start, end, 0.5, [{"x": -60, "z": -30}, {"x": -60, "z": 20}], fps)
    elif a == "drop":
        _key_rot(rig, "Arm.R", start, x=-70)
        _key_rot(rig, "Arm.L", start, x=-70)
        _key_rot(rig, "Arm.R", start + int(0.15 * fps), x=0)
        _key_rot(rig, "Arm.L", start + int(0.15 * fps), x=0)
    elif a == "hands_up":
        _hold(rig, "Arm.R", start, end, z=165)
        _hold(rig, "Arm.L", start, end, z=-165)
    else:
        raise KeyError(a)
    if not dog and rig.pose.bones.get("Forearm.R") is not None and a not in ("walk_cycle", "run"):
        # L69: the walk kit keys its own knees and elbows every frame; the old _joints walk loop overwrote some of
        # those frames, so the feet jumped (a foot moved 1.4 units in one frame) and the root stepped back
        _joints(rig, a, start, end, fps, rnd)
    _stepped(rig)


def _joints(rig, a, start, end, fps, rnd):
    """R15 elbows and knees: bend the forearms and shins with each action so limbs never move as stiff
    sticks. Forearm x < 0 bends the hand forward and up; Shin x > 0 bends the foot back."""
    if a in ("walk_cycle", "run"):
        period = 16 / 30 if a == "walk_cycle" else 8 / 30  # v2 3b: walk 16 f, sprint 8 f per cycle
        bend = 40 if a == "walk_cycle" else 70
        half = max(1, int(round(period * fps / 4)))  # the knee folds as that leg swings back
        _loop(rig, "Shin.L", start + half, end, period, [{"x": bend}, {"x": 5}], fps)
        _loop(rig, "Shin.R", start, end, period, [{"x": bend}, {"x": 5}], fps)
        _loop(rig, "Forearm.L", start, end, period, [{"x": -25}, {"x": -50 if a == "run" else -35}], fps)
        _loop(rig, "Forearm.R", start, end, period, [{"x": -35 if a == "walk_cycle" else -50}, {"x": -25}], fps)
    elif a == "idle":
        pose = IDLE_STYLES.get(idle_style(rig) or "", {})
        if "Forearm.R" not in pose:
            _loop(rig, "Forearm.R", start, end, rnd.uniform(1.4, 1.8), [{"x": -8}, {"x": -18}], fps)
        if "Forearm.L" not in pose:
            _loop(rig, "Forearm.L", start, end, rnd.uniform(1.4, 1.8), [{"x": -16}, {"x": -6}], fps)
        _hold(rig, "Shin.L", start, end, x=6 if pose else 3)
    elif a == "flex":
        for side in ("Forearm.R", "Forearm.L"):
            _loop(rig, side, start, end, 0.8, [{"x": -120}, {"x": -100}], fps)
    elif a == "lift_reps":
        for side in ("Forearm.R", "Forearm.L"):
            _loop(rig, side, start, end, 1.0, [{"x": -5}, {"x": -80}], fps)
    elif a in ("talk_gesture",):
        _loop(rig, "Forearm.R", start, end, 0.8, [{"x": -35}, {"x": -55, "z": -10}], fps)
        _hold(rig, "Forearm.L", start, end, x=-12)
    elif a == "wave":
        _hold(rig, "Forearm.R", start, end, x=-45)
    elif a in ("hold_item", "write_ticket", "flip_book", "knit", "snip", "pet"):
        _hold(rig, "Forearm.R", start, end, x=-30)
        _hold(rig, "Forearm.L", start, end, x=-30)
    elif a in ("shrug", "hands_up", "clap"):
        _hold(rig, "Forearm.R", start, end, x=-40)
        _hold(rig, "Forearm.L", start, end, x=-40)
    elif a in ("jump", "cheer"):
        crouch = int(0.12 * fps)
        for s in ("Shin.L", "Shin.R"):
            _key_rot(rig, s, start, x=0)
            _key_rot(rig, s, start + crouch, x=35)
            _key_rot(rig, s, start + 2 * crouch, x=0)
            _key_rot(rig, s, end, x=0)
        if a == "cheer":
            _loop(rig, "Forearm.R", start, end, 0.5, [{"x": -10}, {"x": -40}], fps)
            _loop(rig, "Forearm.L", start, end, 0.5, [{"x": -40}, {"x": -10}], fps)
    elif a == "sit":
        _hold(rig, "Shin.L", start, end, x=90)
        _hold(rig, "Shin.R", start, end, x=90)
        _hold(rig, "Forearm.R", start, end, x=-40)
        _hold(rig, "Forearm.L", start, end, x=-40)


def _stepped(rig):
    """Toy look: snappy linear in-betweens (no ease-in/out follow-through)."""
    ad = rig.animation_data
    if not ad or not ad.action:
        return
    act = ad.action
    curves = []
    try:
        curves = list(act.fcurves)
    except (AttributeError, TypeError):
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for bag in strip.channelbags:
                    curves += list(bag.fcurves)
    for fc in curves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
