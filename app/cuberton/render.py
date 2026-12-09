"""Automatic shot renderer, project side (Paste 11 Steps B and C).

The visuals stage for schema 2 episodes. For each shot in order:
1. a hand-made drop-in assets/cuberton/epNNN/shot_KK.(mp4|png) wins;
2. else overrides/epNNN.json may point the shot at a drop-in or change its
   camera offset, lens, actions or timing;
3. else Blender renders it (blender/stage_shot.py) from the beat data.

Renders are cached by a hash of (shot job, set file checksum, action library
version, render settings); a second identical run re-renders nothing. Each
render becomes a contract clip (1080x1920, H.264, 30 fps) with its sidecar.
Writes the shot list work order and a numbered contact sheet.
"""

import glob
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import time

from loguru import logger
from PIL import Image, ImageDraw, ImageFont

from app.cuberton import assets, settings, shot_types
from app.cuberton.blender_build import R6, LOOK, _run_blender

ACTION_LIB_VERSION = "1"
WIDTH, HEIGHT, FPS = 1080, 1920, 30
PREVIEW_SCALE, PREVIEW_FPS, PREVIEW_SAMPLES = 0.5, 15, 4

# Paste 11 Step B.3: the fixed verb table (action text -> action), first match wins.
VERB_TABLE = [
    (r"writes? (a )?ticket|ticket", "write_ticket"),
    (r"trims?|snips?", "snip"),
    (r"knits?", "knit"),
    (r"pets?|pats?", "pet"),
    (r"sleep|asleep|sleeping", "sleep"),
    (r"lifts?", "lift_overhead"),
    (r"sets? .* on|moves? .* onto|moves? onto", "place_on"),
    (r"looks? down|looking down", "look_down"),
    (r"turns? (to look|their heads|heads)|town turns|turns", "turn_head_left"),
    (r"holds?|holding", "hold_item"),
    (r"stands? still|standing still|still", "idle_still"),
    (r"walks?|walking|strolls?", "walk_cycle"),
    (r"runs?|running|rush", "run"),
    (r"points?|pointing", "point"),
    (r"waves?|waving", "wave"),
    (r"nods?|nodding", "nod"),
    (r"talks?|says|said|opens? (their|his|her|my) mouth|speaks?", "talk"),
    (r"bark", "dice_wag"),
    (r"tail", "dice_wag"),
    (r"ears? (go )?up", "dice_ears_up"),
    (r"jumps?|hops?", "jump"),
    (r"falls?|fall over", "fall_over"),
    (r"shrugs?", "shrug"),
    (r"flips?|flipping", "flip_book"),
    (r"drops?", "drop"),
    (r"hands up|puts? (her|his|their) hands up", "hands_up"),
    (r"stares?|looks? (right )?(at|into) the camera", "stare"),
    (r"leans?", "lean_in"),
    (r"claps?|cheers?", "cheer"),
    (r"sits?|rocking|rocks", "sit"),
    # Paste 11 extras: verbs Ep 8 used that fell back to a frozen idle.
    (r"whistles?|hums?|sings?|clears? (his|her|their)? ?throat|ahem|coughs?|announces?|reads?|bubble|yells?|"
     r"shouts?|asks?|answers?|whispers?|calls?", "talk_gesture"),
    (r"swaps?|swapping|trades?|hands? (over|out)|gives?|passes?|offers?|shows?", "hold_item"),
    (r"gasps?|shocked|stunned|freezes?|blinks?", "hands_up"),
    (r"laughs?|celebrates?|dances?|bounces?", "cheer"),
    (r"waits?|watches?|listens?|stands?|smiles?|thinks?", "idle"),
    (r"sighs?|droops?|slumps?|deflates?|poofs?|pops?", "look_down"),
]


class RenderError(RuntimeError):
    pass


def derive_actions(text: str, cast: list[str], seconds: float, warnings: list) -> list[dict]:
    """Action text -> [{who, act, start, end}] for the shot's cast (first verb wins).
    Unknown verb: idle plus a warning, never a crash."""
    text_l = (text or "").lower()
    act = None
    for pattern, name in VERB_TABLE:
        if re.search(pattern, text_l):
            act = name
            break
    out = []
    for i, who in enumerate(cast):
        a = act
        if who == "dog":
            a = "dice_ears_up" if act == "dice_ears_up" else ("sleep" if act == "sleep" else "dice_wag")
        elif who == "narrator_extra" and act in (None, "idle"):
            a = "idle_still"
        elif act is None:
            a = "idle"
        if act is None and i == 0 and text_l.strip():
            warnings.append(f"no verb in the table for {text!r}; using idle")
        if i > 0 and a in ("write_ticket", "snip", "knit", "lift_overhead", "place_on", "pet", "flip_book") \
                and who not in text_l:
            a = "idle"  # the verb belongs to the lead; others stand by
        out.append({"who": who, "act": a, "start": 0.0, "end": seconds})
    return out


def episode_out_dir(episode_no: int) -> str:
    return os.path.join(assets.assets_root(), f"ep{episode_no:03d}")


def dropin_for(episode_no: int, k: int) -> str | None:
    for ext in (".mp4", ".png"):
        p = os.path.join(episode_out_dir(episode_no), f"shot_{k:02d}{ext}")
        if os.path.isfile(p):
            return p
    return None


def _checksum(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _faces_dir(char_id: str) -> str:
    return os.path.join(assets.char_dir(char_id), "faces")


GENERATED_DIR = "_generated"
EXTRA_SKIN = ("#F0C8A0", "#E8B08A", "#C68863", "#9A6B4F", "#7A4A21", "#5C3A21")
EXTRA_SHIRT = ("#A8E6CF", "#FFD3E0", "#B5D8FF", "#FFF1C1", "#FFB38A", "#C9B6F2", "#E85D75", "#3B5B8C", "#3FA34D")
EXTRA_LEGS = ("#33333A", "#3B5B8C", "#5C3A21", "#26282E")


def generated_faces(mouth: str = "flat") -> tuple[str, str]:
    """A face decal + swap set for generated townsfolk (written once)."""
    from app.cuberton import faces

    d = os.path.join(assets.masters_dir(), GENERATED_DIR, mouth)
    os.makedirs(os.path.join(d, "faces"), exist_ok=True)
    decal = os.path.join(d, "face_decal.png")
    if not os.path.exists(decal):
        faces.draw_face(mouth, "neutral").save(decal)
    faces.render_swap_set(d, mouth)
    return decal, os.path.join(d, "faces")


CROWD_LOOKS = (
    {"hair": "messy_fringe", "layer": "hoodie", "pants_kind": "denim"},
    {"hair": "ponytail", "layer": "sweater", "pants_kind": "fabric"},
    {"hair": "buzz", "layer": "jacket", "pants_kind": "denim"},
    {"hair": "long_wavy", "layer": "none", "pants_kind": "sweats"},
    {"hair": "spiky", "layer": "hoodie", "pants_kind": "sweats"},
    {"hair": "layered_bob", "layer": "jacket", "pants_kind": "fabric"},
)


CROWD_LOOK_WORDS = {"frat": r"\bfrat\b"}


def crowd_look(shot: dict) -> str | None:
    """A themed crowd from what we see: "frat guys" wear pastel polos and backwards caps (Ep 10 extras spec)."""
    text = (shot.get("action") or "") + " " + (shot.get("crowd_look") or "")
    return next((k for k, rx in CROWD_LOOK_WORDS.items() if re.search(rx, text, re.I)), None)


FRAT_POLOS = ("#F7B6C8", "#9FD3F2", "#A8E6CF", "#FFF1C1")


def extra_spec(seed: int, look: str | None = None) -> dict:
    if look == "frat":
        rnd = random.Random(seed)
        polo = FRAT_POLOS[seed % len(FRAT_POLOS)]
        return {"mouth": rnd.choice(("smile", "small_smile")), "height_scale": rnd.uniform(0.98, 1.08),
                "colors": {"head": rnd.choice(EXTRA_SKIN), "torso": polo, "arms": polo, "legs": "#D9C9A3"},
                "r15": {"hair": "buzz", "hair_color": rnd.choice(("#23272E", "#5C3A21", "#E8C27A")), "layer": "none",
                        "pants_kind": "fabric", "sneakers": "#FFFFFF"},
                "parts": [{"name": "cap", "shape": "box", "size": [1.3, 1.3, 0.4], "color": "#3B5B8C",
                           "anchor": "head_top", "bone": "Head"},
                          {"name": "cap_brim", "shape": "box", "size": [1.1, 0.55, 0.08], "color": "#3B5B8C",
                           "anchor": "head_top", "offset": [0, 0.85, -0.12], "bone": "Head"}]}
    rnd = random.Random(seed)
    skin = rnd.choice(EXTRA_SKIN)
    shirt = rnd.choice(EXTRA_SHIRT)
    hair = rnd.choice(("#23272E", "#5C3A21", "#8B5A3C", "#E8C27A"))
    # goopie review: a varied R15 crowd (six looks), never the same box-hair extra twice in a row
    look = CROWD_LOOKS[seed % len(CROWD_LOOKS)]
    r15 = dict(look, hair_color=hair, sneakers=rnd.choice(("#FFFFFF", "#26282E", "#EF3E36", "#3B6FD8")))
    return {"mouth": rnd.choice(("smile", "flat", "small_smile")),
            "height_scale": rnd.uniform(0.86, 1.08), "r15": r15,
            "colors": {"head": skin, "torso": shirt, "arms": shirt, "legs": rnd.choice(EXTRA_LEGS)},
            "parts": [{"name": "hair", "shape": "box", "size": [1.25, 1.25, rnd.choice((0.3, 0.5, 0.8))],
                       "color": hair, "anchor": "head_top", "bone": "Head"}]}


MURDERER_SPEC = {"mouth": "flat", "colors": {"head": "#5A5F66", "torso": "#2A2D33", "arms": "#2A2D33", "legs": "#1E2024"},
                 "parts": [{"name": "hood", "shape": "box", "size": [1.4, 1.4, 1.3], "color": "#2A2D33",
                            "anchor": "head_top", "offset": [0, 0.1, -0.9], "bone": "Head"}]}


def cast_members(cast: list[str], shot_index: int, crowd_size: int, registry_chars: dict, look: str | None = None) -> list[dict]:
    members = []
    ids = list(cast)
    if "fern" in ids and "dog" in ids:
        ids.remove("dog")  # Willa's master already walks Dice
    used_tags = {c.split("#", 1)[1] for c in ids if c.startswith("guest#")}
    tag_rnd = random.Random(shot_index * 7919 + 11)
    for c in ids:
        if (c == "guests" or c.startswith("guest#")) and "guest" in registry_chars:
            # Everyone Is a Guest: one Guest model, instanced; each carries a number tag (or an empty one)
            n = crowd_size if c == "guests" else 1
            for j in range(n):
                m = dict(registry_chars["guest"])
                if c == "guests":
                    tag = None
                    while tag is None or tag in used_tags:
                        tag = str(tag_rnd.randint(1, 9999) // (10 ** tag_rnd.randint(0, 3)) or 1)
                    used_tags.add(tag)
                    m["uid"] = f"guest{j}"
                else:
                    tag = c.split("#", 1)[1]
                    m["uid"] = f"g_{tag or 'empty'}"
                    tag = "" if tag == "empty" else tag
                m["tag"] = tag
                members.append(m)
            continue
        if c in ("extra", "crowd", "murderer"):
            n = crowd_size if c == "crowd" else 1
            for j in range(n):
                spec = MURDERER_SPEC if c == "murderer" else extra_spec(shot_index * 101 + j, look if c == "crowd" else None)
                decal, faces_dir = generated_faces(spec["mouth"])
                uid = c if c == "murderer" else f"{c}{j}"
                members.append({"id": c, "uid": uid, "generated": True, "spec": spec, "r6": R6,
                                "face_png": decal, "faces_dir": faces_dir})
            continue
        if c in registry_chars:  # approved new characters (Paste 15)
            members.append(registry_chars[c])
            continue
        members.append({"id": c, "uid": c, "blend": assets.char_blend(c), "collection": f"CHAR_{c}",
                        "rig": f"RIG_{c}", "faces_dir": _faces_dir(c),
                        "expression": "deadpan" if c == "narrator_extra" else "neutral"})
    return members


def plate_for(shot: dict) -> str:
    if shot.get("plate"):
        return shot["plate"]
    return shot_types.LOCATION_PLATE.get(shot["location"], "corner_wide")


BG_CROWD = {"WIDE": 8, "LOOP": 6, "MEDIUM": 5, "LOW ANGLE": 6, "HIGH ANGLE": 6, "REACTION": 3, "CLOSE-UP": 3,
            "OVER-SHOULDER": 4, "PULL-BACK REVEAL": 8}


def background_crowd_size(shot: dict, cast: list) -> int:
    """How many background townspeople a shot gets; none for inserts, top-downs, the dog's-eye shot, crowd shots,
    hidden-cast shots, the town-wide aerial, or when the prompt says crowd: 0."""
    if shot.get("bg_crowd") is not None:
        return int(shot["bg_crowd"])
    if "crowd" in cast or shot.get("hands_only") or shot.get("location") in ("town_wide",):
        return 0
    return BG_CROWD.get((shot.get("shot") or "").upper(), 0)


WOW_WORDS = re.compile(r"\b(reveal|reveals|glow|glows|sparkl\w*|gasp\w*|wow|found|shin\w*|biggest|huge|gold\w*)\b", re.I)
IMPACT_SFX = re.compile(r"thud|slam|crash|bonk|boom|achoo", re.I)


def fx_bursts(shot: dict, actions: list, dur: float) -> list[dict]:
    """FX kit one-shots for a shot (times from the shot's first visible frame): sparkles on reveals and "wow"
    beats, an impact puff on falls, drops, jumps and thuds. A shot's own "bursts" list wins."""
    if shot.get("bursts") is not None:
        return list(shot["bursts"])
    out = []
    kind = (shot.get("shot") or "").upper()
    if kind == "REVEAL HOLD" or WOW_WORDS.search(shot.get("action") or ""):
        out.append({"kind": "sparkles", "at": round(min(dur * 0.5, 1.0 if kind == "REVEAL HOLD" else 0.25), 2)})
    if shot.get("punch_at") is not None:  # review 4: a gag FX loop on the gag (the punch) shot
        out.append({"kind": "sparkles", "at": round(float(shot["punch_at"]), 2)})
    hit = next((a for a in actions if a.get("act") in ("fall_over", "drop", "jump")), None)
    if hit is not None:
        out.append({"kind": "impact", "at": round(min(dur - 0.3, float(hit.get("start", 0)) + 0.35), 2)})
    elif any(IMPACT_SFX.search(c.get("file", "")) for c in shot.get("sfx", []) or []):
        out.append({"kind": "impact", "at": 0.1})
    return out


def sky_preset_for(episode: dict, shot: dict) -> str:
    """One sky change per episode: sunset from the twist beat on. The LOOP shot goes back to day so the
    last frame still matches the first. A shot's own sky_preset wins."""
    if shot.get("light"):  # cinematic director's mood presets (stage_shot SKY_PRESETS)
        return shot["light"]
    if shot.get("sky_preset"):
        return shot["sky_preset"]
    if (shot.get("shot") or "").upper() == "LOOP":
        return "day"
    twist = next((b for b in episode.get("beats", []) if b.get("twist")), None)
    if twist is not None and twist.get("id") is not None and shot.get("beat") is not None \
            and int(shot["beat"]) >= int(twist["id"]):
        return "sunset"
    return "day"


FIRST_PERSON = re.compile(r"\b(I|I'm|I've|my|me|mine|myself)\b")


def _kit_blend(prop_id: str) -> str | None:
    """The approved registry build of a kit prop, as an absolute .blend path."""
    from app.cuberton import registry

    hit = registry.resolve(prop_id)
    if not hit or not hit[1].get("approved"):
        return None
    f = hit[1].get("file") or ""
    path = f if os.path.isabs(f) else os.path.join(os.path.dirname(os.path.dirname(assets.assets_root())), f)
    if not path.endswith(".blend"):
        cand = [os.path.join(path, x) for x in os.listdir(path)] if os.path.isdir(path) else []
        path = next((c for c in cand if c.endswith(".blend")), path)
    return path if os.path.isfile(path) else None


def _cast_mouth(char_id: str) -> str:
    try:
        with open(assets.build_spec_path(), encoding="utf-8") as f:
            spec = json.load(f)
        chars = spec["characters"]
        chars = chars if isinstance(chars, list) else list(chars.values())
        return next((c.get("mouth") for c in chars if c.get("id") == char_id), None) or "flat"
    except (OSError, KeyError, ValueError):
        return "flat"


def _talk_faces(member: dict, expression: str) -> list[str]:
    from app.cuberton import faces

    mouth = (member.get("spec") or {}).get("mouth") or _cast_mouth(member["id"])
    return faces.talk_faces(member["faces_dir"], mouth, expression)


def fly_schedule(fps: int) -> dict:
    """v2 2d fly-through: the per-frame zoom rate (at 30 fps) ramps exponentially 0.2% -> 25%, then cruises at
    25% until the camera lands. Returns the distance multiplier per 30 fps frame (landing = 1.0) and the
    seconds where the rate is above 10% (speed lines on)."""
    # motion study 9c (measured goopie open): an 8 f settle-in push (~+8%), a 0.2%/f creep hold to ~frame 24 so
    # the street reads, then ONE dive ramping 0.5 -> 24 %/f and a fast 3 f ease-out onto Joe's MEDIUM
    settle = [0.021, 0.012, 0.010, 0.008, 0.008, 0.004, 0.005, 0.002]
    rates = settle + [0.002] * 16 + [0.005, 0.01, 0.02, 0.04, 0.07, 0.12, 0.18, 0.24] + [0.12, 0.05, 0.01]
    mult, m = [], 1.0
    for r in reversed(rates):
        m *= 1.0 + r
        mult.append(m)
    mult = list(reversed(mult)) + [1.0]
    fast = [i for i, r in enumerate(rates) if r > 0.10]
    return {"mult": [round(x, 4) for x in mult], "lines": [fast[0] / 30.0, (fast[-1] + 1) / 30.0],
            "dive": [len(settle) + 16, len(rates)], "lens_from": 20.0 / 35.0}  # lens 20 -> 35 mm over the dive


# Everyone Is a Guest: crowd slots per plate, front to back, staggered and at least 3 units apart so arms
# and number tags never overlap (test render 1: a 2-unit grid crossed arms and stacked tags into "54274").
def _scatter(xr, yr, n, seed, min_d=3.0, avoid=()):
    """Dispersed spots (Aidan, Dec 5: Guests "all over the town ... dispersed"), in a shuffled order so even a
    small crowd spreads out instead of filling the front row first."""
    rnd = random.Random(seed)
    pts, tries = [], 0
    while len(pts) < n and tries < 4000:
        tries += 1
        p = (round(rnd.uniform(*xr), 2), round(rnd.uniform(*yr), 2))
        if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 >= min_d ** 2 for q in pts + list(avoid)):
            pts.append(p)
    return pts


# Everyone Is a Guest: crowd slots per plate, at least 3 units apart so arms and number tags never overlap
# (test render 1: a 2-unit grid crossed arms and stacked tags into "54274"). main_street: the whole street
# between the shop fronts (x +-12) up to 45 units out; narrator_house: the yard, the neighbours' yards and
# the sidewalk ends, clear of the door, the mat and the doghouse.
GUEST_SLOTS = {
    "townhall_long": _scatter((-9.5, 9.5), (3.5, 45.0), 40, 11),
    "narrator_house": [(-7.4, -0.8), (5.6, -2.4), (-6.4, -4.2), (2.6, -5.6), (9.2, 1.2), (-9.6, 2.0),
                       (-15.5, 0.5), (16.0, 0.0), (-19.5, -2.0), (20.0, -2.5), (-11.0, -9.5), (11.5, -9.8),
                       (-17.0, -8.5), (17.5, -9.0)],
}


GUEST_ACTS = ("hop", "circle_jump", "sit_still", "slow_look_up", "stand_still", "hop_travel", "wander", "walk_cycle",
              "jump_once", "stand_breathe")
# Aidan (Dec 5): "do it so they move around as well, not just all hopping in place". Crowd Guests that would hop
# take turns from this mix; the movers turn sideways so they cross the frame (stage_shot keeps them apart, L31).
CROWD_MIX = ("hop_travel", "wander", "hop", "hop_travel", "circle_jump", "wander")


def crowd_motion(m: dict, act: str, j: int, shot_index: int) -> str:
    """A crowd Guest's act from the moving mix, and its sideways yaw when it travels."""
    if act != "hop":
        return act
    act = CROWD_MIX[(shot_index * 5 + j) % len(CROWD_MIX)]
    if act in ("hop_travel", "wander"):
        side = 1 if (shot_index + j) % 2 else -1
        m["yaw"] = side * (60 + (shot_index * 13 + j * 29) % 31)
    return act


def guest_layout(members: list[dict], shot: dict) -> list[dict]:
    """Pin crowd Guests to the plate's slots and named Guests to shot["guest_pos"]; drop extras with no slot."""
    plate = shot.get("plate", "")
    fixed = shot.get("guest_pos") or {}
    # L6: a crowd slot never lands on a pinned character (802 and a crowd Guest stood 1.6 apart)
    slots = [p for p in GUEST_SLOTS.get(plate, []) if all(math.dist(p, q[:2]) >= 3.0 for q in fixed.values())]
    out, k = [], 0
    for m in members:
        if m.get("uid") in fixed:
            m = dict(m, pos=list(fixed[m["uid"]]))
            m.pop("background", None)
            if m["uid"] in (shot.get("guest_yaw") or {}):  # director: turn a pinned character (20.1 sit reads 3/4)
                m["yaw"] = float(shot["guest_yaw"][m["uid"]])
            if m["uid"] in (shot.get("guest_face") or {}):  # L69: a walker faces a fixed point (walks a straight line)
                fx, fy = shot["guest_face"][m["uid"]][:2]
                m["face_toward"] = [float(fx), float(fy), 0.0]
        elif m.get("id") == "guest" and not str(m.get("uid", "")).startswith("g_") and slots:
            if k >= len(slots):
                continue
            x, y = slots[k]
            k += 1
            m = dict(m, pos=[x, y, 0.0])
            m.pop("background", None)
        out.append(m)
    return out


def build_job(episode: dict, shot: dict, work: str, preview: bool, bible, overrides: dict, registry_chars: dict) -> dict:
    from app.cuberton.blender.plates import PLATE_CAMERAS

    plate_id = plate_for(shot)
    cam = PLATE_CAMERAS[plate_id]
    set_id = cam["set"] if shot.get("location") in (None, cam["set"]) else shot["location"]
    if set_id != cam["set"]:
        plate_id = shot_types.LOCATION_PLATE.get(set_id, plate_id)
        cam = PLATE_CAMERAS[plate_id]
    fps = PREVIEW_FPS if preview else settings.render_fps()
    pad = 0.0 if preview else settings.shot_padding()
    dur = float(shot["duration"])
    frames = max(2, int(round((dur + 2 * pad) * fps)) + 1)
    scale = PREVIEW_SCALE if preview else settings.render_scale()
    warnings = []
    cast = [c for c in shot.get("cast", [])]
    crowd = int(shot.get("crowd", 6))
    # The LOOP shot reuses shot 1's extras so the last frame matches the first.
    seed_index = 1 if (shot.get("shot") or "").upper() == "LOOP" else shot["index"]
    members = cast_members(cast, seed_index, crowd, registry_chars, crowd_look(shot))
    for m in members:  # Everyone Is a Guest: a tag that pops in during the shot (seconds)
        if m.get("tag") is not None and m["uid"] in (shot.get("tag_pop") or {}):
            m["tag_pop"] = shot["tag_pop"][m["uid"]]
    actions = shot.get("actions") or derive_actions(shot.get("action", ""), [m["uid"] for m in members], dur, warnings)
    if shot.get("line_action") and not shot.get("actions"):  # review 5: an action that fits the line
        named = [m["uid"] for m in members if m["id"] not in ("dog",)]
        for a in actions:
            if a["who"] in named[:4] and a["act"] in ("idle", "idle_still", "stare"):
                a["act"] = shot["line_action"]
    for j, m in enumerate(members):
        if m["id"] == "guest":  # Guests are never frozen: they hop unless the shot says otherwise
            mine = [a for a in actions if a["who"] == m["uid"]]
            act = (shot.get("guest_acts") or {}).get(m["uid"], shot.get("guest_act", "hop"))
            if not str(m["uid"]).startswith("g_") and m["uid"] != shot.get("focus") and shot.get("crowd_mix", True):
                act = crowd_motion(m, act, j, shot["index"])  # crowd_mix false: a row hopping in place at camera
            for a in mine:  # L7/L1: a Guest only ever hops, circle-jumps or sits (a derived "jump" keyed hips only)
                if a["act"] not in GUEST_ACTS or (a["act"] == "hop" and act in ("hop_travel", "wander")):
                    a["act"] = act
            if not mine:
                actions.append({"who": m["uid"], "act": act, "start": 0, "end": dur})
        if m["id"] == "narrator_extra":  # L1/L7: Joe never freezes or bounces with the crowd; he stands and talks
            for a in actions:
                if a["who"] == m["uid"] and a["act"] in ("idle_still", "jump", "hop", "circle_jump", "stare", "hop_travel",
                                                               "wander", "cheer"):
                    a["act"] = "idle" if a["act"] == "idle_still" else "talk"
                # L69: Joe's walk_cycle stays a walk-kit walk (planted feet, L33). It used to become the crowd's
                # 1.6 u/s "wander", so a walk-kit Guest walking behind him caught up and walked into him.
        if m["id"] == "dog" and not any(a["who"] == m["uid"] for a in actions):
            actions.append({"who": m["uid"], "act": "dice_wag", "start": 0, "end": dur})
    # Background townspeople (Drizzle-Style-Specs: 5-15 per wide or medium shot), standing behind the action.
    n_bg = background_crowd_size(shot, cast)
    if n_bg:
        guests = bool(episode.get("everyone_guest"))
        bg = cast_members(["guests" if guests else "crowd"], shot["index"] * 7 + 3, n_bg, registry_chars)
        taken = {m.get("tag") for m in members if m.get("tag")}
        for j, m in enumerate(bg):
            m["uid"], m["background"] = f"bg{j}", True
            if m.get("tag") in taken:  # never two of the same number in one shot
                m["tag"] = str(int(m["tag"]) % 9999 + 1)
            acts = ("hop", "circle_jump", "hop", "hop", "circle_jump", "hop") if guests else \
                ("idle", "talk_gesture", "wave", "idle", "nod", "cheer", "idle", "point")
            act = acts[(shot["index"] + j) % len(acts)]
            if guests:
                act = crowd_motion(m, act, j + 20, shot["index"])
            if j % 3 == 1 and not guests:  # goopie review: a walking crowd, passers-by crossing behind the action
                act = "walk_by"
                m["yaw"] = 90 if (shot["index"] + j) % 2 else -90
            actions.append({"who": m["uid"], "act": act, "start": 0.0, "end": dur})
        members = members + bg
    if episode.get("everyone_guest"):
        members = guest_layout(members, shot)
    expressions = dict(shot.get("expressions", {}))
    for a in actions:
        if a["act"] == "sleep":
            expressions.setdefault(a["who"], "sleeping")
        # talkers keep their face; the talk mouth flaps over it in stage_shot (v2 3c)
    props = []
    for p in shot.get("props", []):
        p = {"id": p} if isinstance(p, str) else dict(p)
        if p.get("kit"):
            blend = _kit_blend(p["id"])
            if blend is None:
                warnings.append(f"kit prop {p['id']} has no approved build; left out")
                continue
            p["blend"] = blend
        props.append(p)
    focus = shot.get("focus")
    if shot.get("shot") == "DICE LOW":  # the dog's-eye shot is about Dice when he is in it
        dog = next((m["uid"] for m in members if m["id"] in ("dog", "fern")), None)
        focus = "dog" if any(m["id"] == "dog" for m in members) else (dog or focus)
    if not focus:
        named = [m["uid"] for m in members if m["id"] not in ("crowd", "extra")]
        focus = named[0] if named else (members[0]["uid"] if members else None)
    other = shot.get("other")
    if not other and shot.get("shot") == "OVER-SHOULDER":
        rest = [m["uid"] for m in members if m["uid"] != focus]
        other = rest[0] if rest else None
    # Generated townsfolk get numbered uids (extra0, crowd3): point 'extra' / 'crowd' at the first one.
    first_uid = {}
    for m in members:
        first_uid.setdefault(m["id"], m["uid"])

    def _uid(x):
        return first_uid.get(x, x) if x in ("extra", "crowd") or x not in {m["uid"] for m in members} else x

    focus = _uid(focus) if focus else focus
    other = _uid(other) if other else other
    camera = shot.get("camera") or "creep"
    lead = next((a for a in actions if a["who"] == focus), None)
    if camera in ("locked", "establish") and lead is not None and lead["act"] in ("idle", "idle_still", "stare") \
            and not str(lead["who"]).startswith(("dog", "bg")):
        # v2 3a: on a locked camera the subject always has a looping action (Joe talks his line, others gesture)
        lead["act"] = "talk" if lead["who"] == "narrator_extra" else "talk_gesture"
    mute = {m["uid"] for m in members if m.get("id") == "guest"}  # Guests never speak: no lip flap, ever
    talkers = sorted({a["who"] for a in actions if a["act"] in ("talk", "talk_gesture")
                      and not str(a["who"]).startswith("bg") and a["who"] not in mute})
    if any(m["uid"] == "narrator_extra" for m in members) and FIRST_PERSON.search(shot.get("line") or ""):
        talkers = sorted(set(talkers) | {"narrator_extra"})  # Joe's own lines: his mouth flaps (v2 3c)
    if shot.get("no_lip_flap"):  # director rev 5 (20.1): a closed deadpan mouth for the whole shot
        talkers = []
    talk_faces = {}
    for m in members:
        if m["uid"] in talkers and m.get("faces_dir"):
            talk_faces[m["uid"]] = _talk_faces(m, expressions.get(m["uid"], m.get("expression", "neutral")))
    for p in props:
        if p.get("on"):
            p["on"] = _uid(p["on"])
    for a in actions:
        a["who"] = _uid(a["who"])
    hidden = list(shot.get("cast_hidden", [])) if shot.get("hands_only") else []
    set_blend = assets.set_blend(set_id)
    job = {
        "index": shot["index"], "set_id": set_id, "set_blend": set_blend, "set_checksum": _checksum(set_blend),
        "backdrop": set_id in ("corner", "bakery", "green", "townhall"), "sky": True,
        "plate": {"id": plate_id, "loc": cam["loc"], "target": cam["target"], "lens": cam["lens"]},
        "shot": shot.get("shot") or "WIDE", "fps": fps, "frames": frames, "pad_seconds": pad,
        "content_seconds": dur, "cast": members, "focus": focus, "other": other, "actions": actions,
        "expressions": expressions, "props": props, "hidden": hidden,
        "percentages": bible.raw.get("percentages", {}),
        "shake_at": shot.get("shake_at"), "clock_click": shot.get("clock_click"), "snap_zoom": bool(shot.get("snap_zoom")),
        "camera": camera, "punch_at": shot.get("punch_at"), "talkers": talkers, "talk_faces": talk_faces,
        # v2: speed lines only while a fly-through is fast (or when a shot asks for them), never on punches
        "speed_lines": bool(shot.get("speed_lines", camera == "fly")),
        "bursts": fx_bursts(shot, actions, dur),
        "resolution": [int(WIDTH * scale) // 2 * 2, int(HEIGHT * scale) // 2 * 2],
        "engine": settings.preview_engine() if preview else settings.render_engine(), "samples": PREVIEW_SAMPLES if preview else settings.render_samples(),
        "look": LOOK, "action_lib": ACTION_LIB_VERSION, "sky_preset": sky_preset_for(episode, shot),
        # Everyone Is a Guest: all Guests poof at once; Joe's faint empty tag flickers (seconds into the shot)
        "poof_all_at": shot.get("poof_all_at"), "poof_in_at": shot.get("poof_in_at"),
        "joe_tag_flicker": (dur + shot["joe_tag_flicker"]) if isinstance(shot.get("joe_tag_flicker"), (int, float))
        and shot["joe_tag_flicker"] < 0 else shot.get("joe_tag_flicker"),
    }
    if camera == "fly":
        job["fly"] = fly_schedule(fps)
        job["speed_lines_from"], job["speed_lines_seconds"] = job["fly"]["lines"]
    if job["shot"] == "LOOP":  # the last frame should match the first: frame it like the opening shot
        first = next((sh for b in episode.get("beats", []) for sh in b.get("shots", [])), {})
        job["loop_shot"] = first.get("shot") or "WIDE"
    ov = overrides.get(str(shot["index"]), {})
    for k in ("camera_offset", "lens_override", "actions", "focus", "shake_at"):
        if k in ov:
            job[k] = ov[k]
    job["invisible"] = list(shot.get("invisible", []))
    from app.cuberton import captions as _cap
    if _cap.caption_raised(shot):  # L46: captions sit above the face here; the preflight checks that band
        job["caption_band"] = list(_cap.caption_band(shot))
    for k in ("hide_tags", "show_tags", "wide_loc", "wide_target", "lens", "orbit", "cam", "creep_per_s", "wide_target_end", "gate_exempt", "frame_x", "poof_far", "cu_widen", "tag_flash", "reflection", "poof_keep"):  # only when set
        if shot.get(k):
            job[k] = shot[k]
    ov = (episode.get("set_overrides") or {}).get(job["set_id"])
    if ov:  # an episode-only recolour of set pieces; the shared set kit file is never changed
        job["set_override"] = ov
    if episode.get("everyone_guest"):
        job["guest_rev"] = 3  # hop arms, mute Guests, tag outline, capped fly start (Ep 11 self-check)
    values = sorted({str(m["tag"]) for m in job.get("cast", []) if m.get("tag") is not None})  # "" = EMPTY (L59)
    if job.get("reflection") and job["reflection"].get("tag", True) and "" not in values:
        values.append("")  # L80 (p2 gate 03): the reflection's EMPTY tag is the blank Guest's card, not a thin frame
    if job.get("joe_tag_flicker") and "" not in values:
        values.append("")  # L83 (p2 gate 04): Joe's flicker tag is the EMPTY card too
    if values:  # L52 (gate 06): number tags are 2D cards with a true offset outline, checked before the render
        from app.cuberton import tag_cards
        for v in values:
            tag_cards.ensure_card(v)  # draws and checks a new card; raises on a broken one
        job["tag_card_dir"] = tag_cards.card_dir()
        job["tag_cards"] = tag_cards.TAG_CARD_VERSION
    if job["shot"] not in ("WIDE", "LOOP", "TOP-DOWN") and any(
            m.get("uid") == job.get("focus") and m.get("tag") is not None for m in job.get("cast", [])):
        job["tag_room"] = 2  # stage_shot frames a tagged Guest with room for the tag (changes the picture)
    if int(job["fps"]) < FPS and job.get("camera") in ("fly", "track", "establish") and fast_motion(job):
        # L27: a fly/track can't be a flat 2D scale; render this one shot at the full 30 fps instead
        job["frames"] = int(round(job["frames"] * FPS / job["fps"]))
        job["fps"] = FPS
    if flat_move_needed(job):
        job["flat_move"] = True  # L27: Blender holds the camera, the comp does the push at 30 fps
        z = flat_move_zmax(job)  # reviewer: render the extra pixels so the end of the move is 1:1, not upscaled
        job["resolution"] = [int(r * z) // 2 * 2 for r in job["resolution"]]
    key = json.dumps({k: v for k, v in job.items() if k not in ("set_blend",)}, sort_keys=True, default=str)
    job["hash"] = hashlib.sha1(key.encode()).hexdigest()[:16]
    job["out_dir"] = os.path.join(settings.resolve_path("storage/cuberton/cache"), job["hash"])
    if shot.get("grade_ev"):  # L61: a comp-only exposure trim (outside the hash: the frames don't change)
        job["grade_ev"] = float(shot["grade_ev"])
    job["_warnings"] = warnings
    return job


PUNCH_PCT, PUNCH_FRAMES = 0.27, 5  # v2 2c (+10-30%); review 4: +27% so it reads, on single faces only


def punch_vf(job: dict) -> str:
    """The punch zoom as a 2D scale in the 30 fps comp (goopie's are flat frame zooms), so it keeps its full
    5-frame curve even when Blender renders at 15 fps. Empty when the shot has no punch."""
    if job.get("punch_at") is None:
        return ""
    t0 = float(job.get("pad_seconds", 0)) + float(job["punch_at"])
    span = PUNCH_FRAMES / FPS
    z = (f"if(lt(t,{t0:.4f}),1,if(lt(t,{t0 + span:.4f}),1+{PUNCH_PCT}*(1-cos(PI*(t-{t0:.4f})/{span:.4f}))/2,"
         f"{1 + PUNCH_PCT}))")
    cx, cy = punch_center(job)
    # L67: scale about the face centre (origin = centre * (zoomed - frame)). The crop's own in_w/in_h stay at the
    # unzoomed size, so the origin is computed from z(t) itself; it used to sit at the top-left and the face slid
    zw, zh = f"trunc({WIDTH}*({z})/2)*2", f"trunc({HEIGHT}*({z})/2)*2"
    return (f",scale=w='{zw}':h='{zh}':eval=frame:flags=bicubic,"
            f"crop={WIDTH}:{HEIGHT}:x='({zw}-{WIDTH})*{cx:.4f}':y='({zh}-{HEIGHT})*{cy:.4f}'")


def punch_center(job: dict) -> tuple[float, float]:
    """L49/L67: the punch zooms about the focus face centre: the punch box, else the focus's named face box,
    else the frame middle."""
    rep = os.path.join(job.get("out_dir", ""), "report.json")
    r = json.load(open(rep)) if os.path.isfile(rep) else {}
    box = r.get("punch_box") or next((b["box"] for b in r.get("named_face_boxes", []) if b.get("uid") == job.get("focus")),
                                     None)
    if not box:
        return 0.5, 0.5
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def punch_map(job: dict, z: float, b: list) -> list:
    """A frame-fraction box after a punch at zoom z, scaled about the face centre: the crop origin is
    centre * (z - 1), so the face stays put and the crop never leaves the frame (L67)."""
    cx, cy = punch_center(job)
    ox, oy = cx * (z - 1), cy * (z - 1)
    return [b[0] * z - ox, b[1] * z - oy, b[2] * z - ox, b[3] * z - oy]


def sparkle_avoid(job: dict) -> list:
    """L54: face boxes (frame fractions, as seen in the comp) that a sparkle burst keeps off. The punch box is
    mapped through the punch zoom and its face-centred crop; other faces come from preflight's face_boxes."""
    rep = os.path.join(job.get("out_dir", ""), "report.json")
    r = json.load(open(rep)) if os.path.isfile(rep) else {}
    # gate 07: every visible named face (Joe, the dog, any g_*), not only the focus (13's sparkles hid Joe)
    out = [b["box"] for b in r.get("face_boxes", [])] + [b["box"] for b in r.get("named_face_boxes", [])]
    if any(b.get("kind") == "sparkles" for b in job.get("bursts", [])) and "sparkle_boxes" not in r:
        # L64 guard: a plate staged before per-frame face/tag boxes existed can't place sparkles safely
        raise RenderError(f"L64 shot {job.get('index')}: sparkles but no per-frame face/tag boxes in report.json "
                          "(re-stage the shot)")
    out += [list(b) for b in r.get("sparkle_boxes", [])]  # L64: every face and tag, every burst frame
    pb = r.get("punch_box")
    if pb:
        out.append(list(pb))
    # L66 (gate 10): pad each box down and out, so a mouth or a dog's snout below the eye decal is covered too
    out = [[b[0] - 0.25 * (b[2] - b[0]), b[1] - 0.1 * (b[3] - b[1]), b[2] + 0.25 * (b[2] - b[0]),
            b[3] + 1.2 * (b[3] - b[1])] for b in out]
    if job.get("punch_at") is not None:
        # L66/L67: map through every step of the punch ramp (the stars hold still while the frame zooms under them)
        base = list(out)
        for k in range(1, PUNCH_FRAMES + 1):
            z = 1 + PUNCH_PCT * (1 - math.cos(math.pi * k / PUNCH_FRAMES)) / 2
            out += [punch_map(job, z, b) for b in base]
    return out
    return out


MOVING_CAMERAS = ("creep", "pull", "track", "fly", "establish")


FAST_ACTS = ("hop", "circle_jump", "jump", "run", "walk_by", "walk_cycle", "dice_jump", "cheer", "hop_travel", "wander")


def fast_motion(job: dict) -> bool:
    """Any action fast enough that motion-compensated in-betweens tear it apart (more than ~0.05 units a frame)."""
    return any(a.get("act") in FAST_ACTS for a in job.get("actions", []))


CREEP_PER_S, PULL_PER_S = 0.05, 0.06  # keep equal to stage_shot.py's


def flat_move_needed(job: dict) -> bool:
    """L27 (reviewer, G8 follow-up): a hop shot can't use optical flow (ghost limbs, L23), and plain doubling
    makes a moving 15 fps camera judder (FIX #4). So on those shots the camera move becomes a 2D scale in the
    30 fps comp, like the punch zoom: smooth push, and the hops keep their clean 15 fps frames."""
    return int(job.get("fps", FPS)) < FPS and job.get("camera") in ("creep", "pull") and fast_motion(job)


def flat_move_zmax(job: dict) -> float:
    total = max(1, int(job["frames"]) - 1) / float(job["fps"])
    return 1.0 + (PULL_PER_S if job.get("camera") == "pull" else CREEP_PER_S) * total


def _base_size(job: dict) -> tuple[int, int]:
    z = flat_move_zmax(job) if job.get("flat_move") else 1.0
    return int(WIDTH * z) // 2 * 2, int(HEIGHT * z) // 2 * 2


# L29 (gate): blacks rendered lifted (frame floor ~33, face-decal eyes ~51 luma, R-B wants crisp black eyes) from
# bloom spill and bounce light. A toe curve pulls the floor down; midtones and highlights stay where they were.
BLACK_CURVE = "curves=all='0/0 0.13/0.04 0.5/0.5 1/1'"
EYE_LUMA_MAX = 40  # darkest 1% of a front-facing face must be at most this luma


def _base_scale(job: dict) -> str:
    """The first scale of the comp: the 1080x1920 frame, or for a flat move the frame at its largest zoom, so
    flat_move_vf only ever scales down (sharp at the end of the push)."""
    w, h = _base_size(job)
    return f"scale={w}:{h}:flags=lanczos,{BLACK_CURVE}"


def flat_move_vf(job: dict) -> str:
    """The creep (5%/s scale up, stopping at a punch) or pull (lens widen from the planned framing) as a
    per-frame 2D scale. Blender renders the shot's first creep frame or the pull's widest lens."""
    if not job.get("flat_move"):
        return ""
    total = max(1, int(job["frames"]) - 1) / float(job["fps"])
    if job.get("camera") == "pull":
        z0 = flat_move_zmax(job)  # lens(t) / lens_end, linear in t like the Blender lens keys
        z = f"({z0:.5f}-{z0 - 1:.5f}*min(t,{total:.4f})/{total:.4f})"
    else:
        stop = total
        if job.get("punch_at") is not None:
            stop = min(total, float(job.get("pad_seconds", 0)) + float(job["punch_at"]))
        z = f"(1+{CREEP_PER_S}*min(t,{stop:.4f}))"
    return (f",scale=w='trunc({WIDTH}*{z}/2)*2':h='trunc({HEIGHT}*{z}/2)*2':eval=frame:flags=bicubic,"
            f"crop={WIDTH}:{HEIGHT}")


def _to30(job: dict) -> str:
    """Review 4: 15 fps renders made every camera move stutter (each frame shown twice). Moving-camera shots
    get motion-compensated in-between frames (ffmpeg minterpolate, on the small render before upscaling)."""
    if int(job.get("fps", FPS)) >= FPS or job.get("camera") not in MOVING_CAMERAS:
        return ""
    if fast_motion(job):  # gate G8 / L23: optical flow ghosts fast limbs (doubled arms on hops); plain doubled frames
        return ""
    return f"minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,"


PLATE_CODE_FILES = ("blender/stage_shot.py", "blender/actions.py", "blender/common.py", "blender/r15.py",
                    "blender/build_cast.py")


def plate_code() -> str:
    """L30: a fingerprint of the Blender code that draws the picture. Job hashes leave code out (a code change
    must not silently invalidate hours of renders), so a plate rendered before a fix was reused after it
    (shot 22 kept its tag shadow after G9). A clip counts as cached only when its stamp matches."""
    h = hashlib.sha1()
    base = os.path.dirname(__file__)
    for rel in PLATE_CODE_FILES:
        p = os.path.join(base, rel)
        if os.path.isfile(p):
            h.update(open(p, "rb").read())
    return h.hexdigest()[:12]


def plate_fresh(job: dict) -> bool:
    p = os.path.join(job["out_dir"], "plate_code.txt")
    return os.path.isfile(p) and open(p).read().strip() == plate_code()


def stamp_plate(job: dict) -> None:
    with open(os.path.join(job["out_dir"], "plate_code.txt"), "w") as f:
        f.write(plate_code())


def grade_vf(job: dict) -> str:
    """L61 (set thread, batch 6): an exposure trim in stops, applied in linear light (sRGB ~ gamma 2.2), so a
    too-bright shot matches its neighbours without a re-render. Empty when the shot has none."""
    ev = float(job.get("grade_ev") or 0.0)
    if abs(ev) < 1e-6:
        return ""
    f = 2.0 ** ev
    e = f"clip(255*pow(pow(val/255,2.2)*{f:.4f},1/2.2),0,255)"  # quoted, so the commas need no escape
    return f",lutrgb=r='{e}':g='{e}':b='{e}'"


def grade_of_clip(job: dict) -> float:
    p = os.path.join(job["out_dir"], "grade.txt")
    try:
        return float(open(p).read().strip())
    except (OSError, ValueError):
        return 0.0


def encode(job: dict, out_mp4: str) -> str:
    """PNG frames (render fps, maybe scaled) -> the 1080x1920 30 fps H.264 contract clip."""
    from app.cuberton import upscale

    pattern = upscale.frames(job, _base_size(job)) or os.path.join(job["out_dir"], "f%04d.png")
    vf = f"{_to30(job)}{_base_scale(job)},fps={FPS}{flat_move_vf(job)}{punch_vf(job)}{grade_vf(job)},format=yuv420p"
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(job["fps"]), "-i", pattern, "-vf", vf,
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-r", str(FPS), "-movflags", "+faststart", out_mp4]
    if job.get("speed_lines") or job.get("bursts"):
        from app.cuberton import fx

        cache = os.path.dirname(job["out_dir"])
        pad = float(job.get("pad_seconds", 0))
        inputs, chain, last = [], [f"[0:v]{_to30(job)}{_base_scale(job)},fps={FPS}{flat_move_vf(job)}{punch_vf(job)}{grade_vf(job)}[v0]"], "v0"
        if job.get("speed_lines"):
            sl = fx.speed_lines_dir(WIDTH, HEIGHT, cache)
            t0 = pad + float(job.get("speed_lines_from", 0.0))
            t1 = pad + float(job.get("speed_lines_seconds", 0.4))
            inputs += ["-stream_loop", "-1", "-framerate", "12", "-i", os.path.join(sl, "sl_%d.png")]
            k = len(inputs) // 6
            chain += [f"[{k}:v]fps={FPS},format=rgba[o{k}]",
                      f"[{last}][o{k}]overlay=0:0:shortest=0:enable='between(t,{t0:.3f},{t1:.3f})'[v{k}]"]
            last = f"v{k}"
        for b in job.get("bursts", []):  # FX kit one-shots: sparkles, impact puff
            bd = fx.burst_dir(b["kind"], WIDTH, HEIGHT, cache, avoid=sparkle_avoid(job))
            t0 = pad + float(b.get("at", 0.0))
            inputs += ["-framerate", str(fx.BURST_FPS), "-start_number", "0", "-i", os.path.join(bd, "b_%03d.png")]
            k = len(inputs) // 6
            chain += [f"[{k}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB[o{k}]",
                      f"[{last}][o{k}]overlay=0:0:eof_action=pass[v{k}]"]
            last = f"v{k}"
        chain[-1] = chain[-1][: chain[-1].rindex("[")] + ",format=yuv420p[v]"
        cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(job["fps"]), "-i", pattern, *inputs,
               "-filter_complex", ";".join(chain), "-map", "[v]", "-t", f"{(job['frames'] - 1) / job['fps']:.3f}",
               "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-r", str(FPS), "-movflags", "+faststart", out_mp4]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RenderError(f"encode failed for shot {job['index']}: {proc.stderr[-600:]}")
    with open(os.path.join(job["out_dir"], "grade.txt"), "w") as gf:  # L61: what this clip was graded with
        gf.write(str(float(job.get("grade_ev") or 0.0)))
    bad = face_black_errors(job, pattern) + night_luma_errors(job, out_mp4) + sparkle_face_hits(job) + \
        frozen_frame_errors(job, out_mp4) + hoodie_hue_errors(job, pattern)
    if bad and os.environ.get("CUBERTON_GATE", "fail") != "warn":
        raise RenderError("; ".join(bad))
    return out_mp4


def boxes_at(job: dict, t: float) -> list:
    """L66: the padded face/tag boxes in output-frame fractions at clip time t (pre-punch, or through the punch
    zoom about the face centre, like the comp)."""
    base = sparkle_avoid(dict(job, punch_at=None))
    if job.get("punch_at") is None:
        return base
    t0 = float(job.get("pad_seconds", 0)) + float(job["punch_at"])
    u = max(0.0, min(1.0, (t - t0) / (PUNCH_FRAMES / FPS)))
    z = 1 + PUNCH_PCT * (1 - math.cos(math.pi * u)) / 2
    return [punch_map(job, z, b) for b in base]


def sparkle_face_hits(job: dict) -> list[str]:
    """L66 post-encode check: every star pixel (overlay alpha > 60) of every sparkle burst frame, at its time in
    the clip, against the face and tag boxes at that same time. Returns one error per burst with hits."""
    from app.cuberton import fx

    errs = []
    cache = os.path.dirname(job["out_dir"])
    for b in job.get("bursts", []):
        if b.get("kind") != "sparkles":
            continue
        bd = fx.burst_dir("sparkles", WIDTH, HEIGHT, cache, avoid=sparkle_avoid(job))
        t0 = float(job.get("pad_seconds", 0)) + float(b.get("at", 0.0))
        hits = 0
        for k, f in enumerate(sorted(x for x in os.listdir(bd) if x.startswith("b_"))):
            a = Image.open(os.path.join(bd, f)).getchannel("A").resize((WIDTH // 4, HEIGHT // 4))
            w, h = a.size
            px = a.load()
            for x0, y0, x1, y1 in boxes_at(job, t0 + k / fx.BURST_FPS):
                for y in range(max(0, int(y0 * h)), min(h, int(y1 * h) + 1)):
                    for x in range(max(0, int(x0 * w)), min(w, int(x1 * w) + 1)):
                        hits += px[x, y] > 60
        if hits:
            errs.append(f"L66 shot {job['index']}: {hits} sparkle pixels on faces or tags (burst at {b.get('at')})")
    return errs


NIGHT_LUMA_MIN = 40  # L63: director/reviewer target 45-60 for the midnight wide (it measured 17)



FROZEN_SHARE_MAX, FROZEN_RUN_MAX = 0.6, 15  # L78: the reviewer's pixel gate (gate_pixels.sh) limits


def frozen_frame_errors(job: dict, mp4: str) -> list[str]:
    """L78: the encoded clip passes the pixel gate's frozen test: frame-to-frame mean luma difference under 0.05
    counts as identical; no more than 60% identical and no run longer than 15 frames (after the pad)."""
    if not os.path.isfile(mp4) or "L78" in (job.get("gate_exempt") or []):
        return []
    proc = subprocess.run(["ffmpeg", "-nostats", "-v", "error", "-ss", str(job.get("pad_seconds", 0.15)), "-i", mp4,
                           "-vf", "tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
                           "-f", "null", "-"], capture_output=True, text=True)
    vals = [float(ln.split("=", 1)[1]) for ln in proc.stdout.splitlines() if "YAVG" in ln]
    if not vals:
        return []
    run = worst = same = 0
    for v in vals:
        if v < 0.05:
            same += 1
            run += 1
            worst = max(worst, run)
        else:
            run = 0
    if same / len(vals) > FROZEN_SHARE_MAX or worst > FROZEN_RUN_MAX:
        return [f"L78 shot {job['index']}: {100 * same / len(vals):.0f}% identical frames, longest run {worst} f "
                f"(max {FROZEN_RUN_MAX}); it reads as a frozen frame"]
    return []



HOODIE_HUE, HOODIE_HUE_TOL, HOODIE_SAT_MIN = 31.0, 12.0, 0.10  # L81: Joe's tan #C9A27A is hue 31
HOODIE_SAT = (0.25, 0.60)  # L83: HSV saturation of tan (#C9A27A = 0.40) +-0.15
HOODIE_SKIN_V = 0.9  # L83: hoodie value at most this share of his skin's (materials: tan 0.79 vs skin 0.95 = 0.83; lit tests read 0.72-0.87)


def _px_hsv(src: str, hp: dict) -> tuple[float, float, float]:
    import colorsys

    from PIL import Image
    im = Image.open(src).convert("RGB")
    w, h = im.size
    cx, cy, r = int(hp["x"] * w), int(hp["y"] * h), max(2, w // 120)
    px = [im.getpixel((x, y)) for x in range(max(0, cx - r), min(w, cx + r + 1))
          for y in range(max(0, cy - r), min(h, cy + r + 1))]
    rr, gg, bb = (sum(p[i] for p in px) / len(px) / 255 for i in range(3))
    hue, sat, val = colorsys.rgb_to_hsv(rr, gg, bb)
    return hue * 360, sat, val


def hoodie_hue_errors(job: dict, pattern: str) -> list[str]:
    """L81 (p2 gate 03): on a night shot Joe's tan hoodie keeps its hue (the blue moon key alone turned it grey-mauve).
    L83 (p2 gate 04): on night AND dusk shots it also keeps tan's saturation and stays darker than his skin (shots
    19/29 washed it to skin tone, so he read as shirtless; 26 and dusk 15/16 burned it orange-brown).
    Reads small boxes of the rendered plate where preflight saw the hoodie and the skin (report.json)."""
    rep = os.path.join(job["out_dir"], "report.json")
    data = json.load(open(rep)) if os.path.isfile(rep) else {}
    hp, sp = data.get("hoodie_px"), data.get("skin_px")
    if job.get("sky_preset") in ("night", "dusk") and "narrator_extra" in {m.get("id") for m in job.get("cast", [])} \
            and data.get("heads", {}).get("narrator_extra") and not hp:
        return [f"L83 shot {job['index']}: Joe is on screen but preflight found no hoodie pixel to check"]
    if not hp:
        return []
    src = pattern % int(hp["frame"])
    if not os.path.isfile(src):
        return []
    hue, sat, val = _px_hsv(src, hp)
    errs = []
    dh = min(abs(hue - HOODIE_HUE), 360 - abs(hue - HOODIE_HUE))
    if dh > HOODIE_HUE_TOL:
        errs.append(f"L81 shot {job['index']}: Joe's hoodie reads hue {hue:.0f} (tan is {HOODIE_HUE:.0f}"
                    f" +-{HOODIE_HUE_TOL:.0f}); the warm face fill is missing or too weak")
    if not HOODIE_SAT[0] <= sat <= HOODIE_SAT[1]:
        errs.append(f"L83 shot {job['index']}: Joe's hoodie saturation {sat:.2f} (tan reads {HOODIE_SAT[0]}-"
                    f"{HOODIE_SAT[1]}): washed out to skin tone or burned orange")
    if sp:
        _, _, sval = _px_hsv(pattern % int(sp["frame"]), sp)
        if val > HOODIE_SKIN_V * sval:
            errs.append(f"L83 shot {job['index']}: Joe's hoodie (V {val:.2f}) isn't darker than his skin "
                        f"(V {sval:.2f}); he reads as shirtless")
    return errs


def night_luma_errors(job: dict, mp4: str) -> list[str]:
    """L63: a night shot's mean luma (middle frame of the encoded clip) must reach NIGHT_LUMA_MIN."""
    if job.get("sky_preset") != "night" or not os.path.isfile(mp4):
        return []
    t = max(0.0, (job["frames"] - 1) / job["fps"] / 2)
    proc = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", mp4, "-frames:v", "1", "-vf",
                           "scale=90:160,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    if not proc.stdout:
        return []
    mean = sum(proc.stdout) / len(proc.stdout)
    if mean < NIGHT_LUMA_MIN:
        return [f"L63 shot {job['index']}: night mean luma {mean:.0f} (min {NIGHT_LUMA_MIN})"]
    return []


def face_black_errors(job: dict, pattern: str) -> list[str]:
    """L29: on the frame preflight recorded, the darkest 1% of each front-facing face box (eyes, brows, mouth)
    must reach EYE_LUMA_MAX after the comp's black curve. Reads the plate (or its upscale) through the same curve."""
    rep = os.path.join(job["out_dir"], "report.json")
    boxes = json.load(open(rep)).get("face_boxes", []) if os.path.isfile(rep) else []
    errs = []
    for b in boxes:
        src = pattern % int(b["frame"])
        if not os.path.isfile(src):
            continue
        tmp = os.path.join(job["out_dir"], "_facecheck.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", f"{BLACK_CURVE},format=gray", tmp], check=True)
        im = Image.open(tmp)
        x0, y0, x1, y1 = b["box"]
        crop = im.crop((int(x0 * im.width), int(y0 * im.height), int(x1 * im.width) + 1, int(y1 * im.height) + 1))
        px = sorted(crop.getdata())
        os.remove(tmp)
        if not px:
            continue
        dark = px[max(0, len(px) // 100 - 1)]
        if dark > EYE_LUMA_MAX:
            errs.append(f"L29 shot {job['index']} frame {b['frame']}: {b['uid']}'s face darkest 1% at luma {dark} "
                        f"(eyes must be at most {EYE_LUMA_MAX})")
    return errs


def contact_sheet(entries: list[dict], out_png: str, cols: int = 8) -> str:
    thumbs = []
    for e in entries:
        tmp = out_png + f".{e['index']}.png"
        t = e["start_in_clip"] + e["duration"] / 2
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", e["clip"], "-frames:v", "1",
                        "-vf", "scale=180:320", tmp], capture_output=True)
        if os.path.isfile(tmp):
            thumbs.append((e["index"], tmp))
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 184 + 4, rows * 344 + 4), "#222222")
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(os.path.join(os.path.dirname(__file__), "..", "..", "resource", "fonts", "cuberton",
                                               "LilitaOne-Regular.ttf"), 22)
    except OSError:
        font = ImageFont.load_default()
    for i, (k, path) in enumerate(thumbs):
        x, y = 4 + (i % cols) * 184, 4 + (i // cols) * 344
        with Image.open(path) as im:
            sheet.paste(im.convert("RGB"), (x, y))
        draw.text((x + 6, y + 322), f"{k}", font=font, fill="#FFD84D")
        os.remove(path)
    sheet.save(out_png)
    return out_png


def write_shot_list(episode: dict, shots: list[dict], work: str) -> str:
    lines = [f"# Episode {episode['episode_no']} — SHOT LIST (schema 2, auto-rendered)", "",
             f"Hook: {episode['hook']}", "", shot_types.table_markdown(), "", "## Shots", ""]
    for s in shots:
        plate = plate_for(s)
        how = shot_types.SHOT_TYPES.get(s.get("shot") or "WIDE", ("",))[0]
        lines.append(f"- {s['index']:02d}. beat {s['beat']} | {s['start']:.2f}s +{s['duration']:.2f}s | "
                     f"CAM_{plate} ({assets.set_blend(shot_types.plate_location(plate))}) + {s.get('shot')} — {how} | "
                     f"cast {s.get('cast', [])} | {s.get('action', '')}")
    warn = shot_types.variety_lint([{"plate": plate_for(s), "shot": s.get("shot")} for s in shots])
    lines += ["", "## Variety lint (warnings)", ""] + [f"- {w}" for w in warn or ["none"]]
    path = os.path.join(work, "SHOT_LIST.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def run(ctx: dict) -> dict:
    from app.cuberton import registry

    episode, work = ctx["episode"], ctx["work_dir"]
    timing = ctx["timeline"]
    shots = timing["shots"]
    preview = bool(ctx.get("preview"))
    n = episode["episode_no"]
    ov_path = settings.resolve_path(os.path.join("overrides", f"ep{n:03d}.json"))
    overrides = json.load(open(ov_path, encoding="utf-8")).get("shots", {}) if os.path.isfile(ov_path) else {}
    registry_chars = registry.render_members()
    registry.check_episode_models(episode)
    shot_list = write_shot_list(episode, shots, work)
    rerender = set(ctx.get("rerender_shots", []))
    only = ctx.get("only_shot")
    clips_dir = os.path.join(work, "clips")
    os.makedirs(clips_dir, exist_ok=True)

    first_job = None
    jobs, entries, stats = [], [], {"dropins": 0, "cache_hits": 0, "rendered": 0, "warnings": []}
    for s in shots:
        k = s["index"]
        drop = dropin_for(n, k) or (overrides.get(str(k), {}).get("dropin"))
        if drop:
            entries.append({"index": k, "clip": settings.resolve_path(drop), "source": "drop-in", "start_in_clip": 0.0})
            stats["dropins"] += 1
            continue
        if s.get("shot") == "LOOP" or (episode.get("ending") == "loop" and k == shots[-1]["index"]):
            entries.append({"index": k, "loop_of": shots[0]["index"], "source": "loop"})
            continue
        job = build_job(episode, s, work, preview, ctx["bible"], overrides, registry_chars)
        stats["warnings"] += job.pop("_warnings")
        if s.get("warning"):
            stats["warnings"].append(s["warning"])
        clip = os.path.join(job["out_dir"], "clip.mp4")
        entries.append({"index": k, "clip": clip, "source": "blender", "start_in_clip": job["pad_seconds"],
                        "hash": job["hash"], "job": job})
        if k in rerender and os.path.isdir(job["out_dir"]):
            shutil.rmtree(job["out_dir"])
        if os.path.isfile(clip) and plate_fresh(job):
            if abs(grade_of_clip(job) - float(job.get("grade_ev") or 0.0)) > 1e-6 and \
                    len(glob.glob(os.path.join(job["out_dir"], "f*.png"))) >= job["frames"]:
                encode(job, clip)  # L61: the grade changed, the frames didn't: re-encode only
            stats["cache_hits"] += 1
            continue
        if os.path.isfile(clip):
            logger.info(f"shot {k}: plate drawn by older Blender code, re-rendering (L30)")
        if only and k != only:
            continue
        jobs.append(job)
        if first_job is None:
            first_job = job
    from app.cuberton import guards

    g_errs, g_warns = guards.check_jobs([e["job"] for e in entries if e.get("job")])
    if not preview:  # L36 (Aidan): 15 fps zooms looked glitchy; a final draws every frame, camera moves included
        slow = [e["index"] for e in entries if e.get("job") and int(e["job"]["fps"]) < FPS]
        if slow:
            g_errs.append(f"L36 shots {slow[:8]} render below {FPS} fps in a final (set [cuberton] render_fps = 30)")
    stats["warnings"] += g_warns
    if g_errs and not os.environ.get("CUBERTON_GATE") == "warn":
        raise RuntimeError("pre-render guards failed (app/cuberton/LESSONS.md):\n  " + "\n  ".join(g_errs[:20]))
    if jobs:
        jobs_file = os.path.join(work, "render_jobs.json")
        with open(jobs_file, "w", encoding="utf-8") as f:
            json.dump(jobs, f)
        t0 = time.time()
        logger.info(f"rendering {len(jobs)} shot(s) in Blender ({'preview' if preview else 'full'})")
        _run_blender("stage_shot.py", ["--jobs", jobs_file], f"shots for episode {n}")
        for job in jobs:
            stamp_plate(job)
            encode(job, os.path.join(job["out_dir"], "clip.mp4"))
        stats["rendered"] = len(jobs)
        stats["render_seconds"] = round(time.time() - t0, 1)
    # Resolve loop shots to the first shot's clip; collect per-shot reports.
    by_index = {e["index"]: e for e in entries}
    for e in entries:
        if e.get("source") == "loop":
            src = by_index[e["loop_of"]]
            e.update(clip=src["clip"], start_in_clip=src["start_in_clip"])
        rep = os.path.join(os.path.dirname(e["clip"]), "report.json")
        if e.get("source") == "blender" and os.path.isfile(rep):
            e["report"] = json.load(open(rep))
        e.pop("job", None)
    missing = [e["index"] for e in entries if not os.path.isfile(e["clip"])]
    if missing and not only:
        raise RenderError(f"shots without a clip: {missing}")
    timeline_by = {s["index"]: s for s in shots}
    for e in entries:
        s = timeline_by[e["index"]]
        e.update(beat=s["beat"], start=s["start"], duration=s["duration"], plate=plate_for(s), shot=s.get("shot"),
                 punch=bool(s.get("punch")), sfx=s.get("sfx", []), shake=s.get("shake_at"))
        side = {"beat": s["beat"], "shot": e["index"], "location": s["location"], "plate": e["plate"],
                "shot_type": s.get("shot"), "cast": s.get("cast", []), "source": "blender" if e["source"] != "drop-in"
                else "drop-in"}
        if os.path.isfile(e["clip"]) and e["source"] == "blender":
            with open(os.path.splitext(e["clip"])[0] + ".json", "w", encoding="utf-8") as f:
                json.dump(side, f, indent=1)
    sheet = contact_sheet([e for e in entries if os.path.isfile(e["clip"])], os.path.join(work, "contact_sheet.png"))
    shots_file = os.path.join(work, "shots.json")
    with open(shots_file, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=1)
    logger.info(f"visuals: {len(entries)} shots ({stats['rendered']} rendered, {stats['cache_hits']} cached, "
                f"{stats['dropins']} drop-ins); contact sheet {sheet}")
    for w in stats["warnings"]:
        logger.warning(w)
    return {"shots_file": shots_file, "shot_list": shot_list, "contact_sheet": sheet, "render_stats": stats}
