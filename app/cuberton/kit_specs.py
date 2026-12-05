"""Plain-data kit specs (Paste 13 Step B, Paste 15 parts kit). No Blender here.

kit_character(spec) turns a short townsperson spec
    {id, name, skin, shirt, pants, hat, hat_color, hair_color, accessory, accessory_color, face, height}
into the Paste 4 BUILD_SPEC shape that blender/build_cast.py builds, so a new
townsperson has the same R6 rig, bone names and actions as the cast.
"""

import json
import os
import re

PALETTE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "palette.json")

SKIN_TONES = {"light": "#F0C8A0", "fair": "#E8B08A", "tan": "#C68863", "brown": "#9A6B4F", "deep": "#7A4A21",
              "dark": "#5C3A21"}
HATS = ("none", "cap", "beanie", "top_hat", "hair_block", "bun", "bob", "spiky", "bald")
ACCESSORIES = ("none", "mailbag", "bag", "scarf", "glasses", "apron", "badge", "bowtie", "backpack")
MOUTHS = ("smile", "flat", "small_smile", "wide_smile", "frown", "o")


def palette() -> dict:
    with open(PALETTE_FILE, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def color(value: str | None, default: str) -> str:
    """A palette name or a #hex; unknown names fall back to the default."""
    if not value:
        return default
    v = str(value).strip()
    if v.startswith("#") and len(v) == 7:
        return v.upper()
    p = palette()
    key = v.lower().replace(" ", "_")
    if key in p:
        return p[key].upper()
    if key in SKIN_TONES:
        return SKIN_TONES[key]
    named = {"red": "#E8433F", "blue": "#3B6FD8", "green": "#3FA34D", "yellow": "#FFD84D", "orange": "#FF8C1A",
             "purple": "#7C3AED", "pink": "#FFD3E0", "black": "#26282E", "white": "#FFFFFF", "grey": "#9AA0A6",
             "gray": "#9AA0A6", "brown": "#8B5A3C", "navy": "#3B5B8C", "teal": "#2F6F8F", "mint": "#A8E6CF",
             "lilac": "#C9B6F2", "cream": "#FFF1C1", "tan": "#C18B5A", "gold": "#F5C542", "khaki": "#B07D4F"}
    return named.get(key, default)


def _p(name, shape, size, color, anchor, bone, offset=None, **kw):
    d = {"name": name, "shape": shape, "color": color, "anchor": anchor, "bone": bone}
    if shape == "cylinder":
        d["radius"], d["height"] = size[0] / 2.0, size[2]
    else:
        d["size"] = list(size)
    if offset:
        d["offset"] = list(offset)
    d.update(kw)
    return d


# ---------------------------------------------------------------- Paste 15 parts kit (slot: head, face, torso, legs, back, hand)

def hat_parts(hat: str, c: str) -> list[dict]:
    H = "Head"
    table = {
        "none": [], "bald": [],
        "cap": [_p("cap", "box", (1.3, 1.3, 0.4), c, "head_top", H),
                _p("cap_brim", "box", (1.2, 0.6, 0.12), c, "head_top", H, (0, -0.8, -0.14))],
        "beanie": [_p("beanie", "box", (1.32, 1.32, 0.7), c, "head_top", H, (0, 0, -0.2)),
                   _p("beanie_pom", "sphere", (0.4, 0.4, 0.4), "#FFFFFF", "head_top", H, (0, 0, 0.3))],
        "top_hat": [_p("hat_brim", "cylinder", (1.7, 1.7, 0.12), c, "head_top", H),
                    _p("hat_crown", "cylinder", (1.1, 1.1, 1.1), c, "head_top", H, (0, 0, 0.1))],
        "bucket_hat": [_p("hat_brim", "cylinder", (1.8, 1.8, 0.1), c, "head_top", H),
                       _p("hat_crown", "cylinder", (1.3, 1.3, 0.5), c, "head_top", H, (0, 0, 0.05))],
        "hard_hat": [_p("hard_hat", "sphere", (1.4, 1.4, 0.8), c, "head_top", H, (0, 0, -0.2)),
                     _p("hard_hat_brim", "box", (1.5, 1.7, 0.08), c, "head_top", H, (0, -0.1, -0.35))],
        "chef_hat": [_p("chef_band", "cylinder", (1.3, 1.3, 0.3), "#FFFFFF", "head_top", H),
                     _p("chef_puff", "sphere", (1.5, 1.5, 1.2), "#FFFFFF", "head_top", H, (0, 0, 0.35))],
        "cowboy_hat": [_p("hat_brim", "box", (2.2, 1.8, 0.1), c, "head_top", H),
                       _p("hat_crown", "box", (1.1, 1.1, 0.7), c, "head_top", H, (0, 0, 0.05))],
        "crown": [_p("crown", "cylinder", (1.2, 1.2, 0.5), "#F5C542", "head_top", H)],
        "headband": [_p("headband", "box", (1.32, 1.32, 0.2), c, "head_top", H, (0, 0, -0.45))],
        "helmet": [_p("helmet", "sphere", (1.5, 1.5, 1.1), c, "head_top", H, (0, 0.05, -0.55))],
        "party_hat": [_p("party_hat", "cylinder", (0.7, 0.7, 1.0), c, "head_top", H, segments=4)],
        "hood": [_p("hood", "box", (1.45, 1.45, 1.35), c, "head_top", H, (0, 0.12, -0.95))],
        "paper_hat": [_p("paper_hat", "box", (1.0, 1.35, 0.45), c, "head_top", H),
                      _p("paper_hat_ridge", "box", (0.5, 1.35, 0.3), c, "head_top", H, (0, 0, 0.35))],
        "rain_hat": [_p("hat_brim", "box", (1.75, 2.0, 0.1), c, "head_top", H, (0, 0.15, 0)),
                     _p("hat_crown", "box", (1.35, 1.35, 0.55), c, "head_top", H, (0, 0, 0.05))],
        "visor": [_p("visor_band", "box", (1.34, 1.34, 0.18), c, "head_top", H, (0, 0, -0.25)),
                  _p("visor_brim", "box", (1.2, 0.6, 0.08), c, "head_top", H, (0, -0.85, -0.3))],
        "pointy_hat": [_p("hat_brim", "cylinder", (2.0, 2.0, 0.1), c, "head_top", H),
                       _p("hat_cone", "box", (0.9, 0.9, 1.3), c, "head_top", H, (0, 0, 0.1)),
                       _p("hat_tip", "box", (0.45, 0.45, 0.6), c, "head_top", H, (0, 0, 1.0))],
    }
    return [dict(x) for x in table.get(hat, [])]


def hair_parts(hair: str, c: str) -> list[dict]:
    H = "Head"
    table = {
        "none": [], "bald": [],
        "short": [_p("hair", "box", (1.25, 1.25, 0.45), c, "head_top", H)],
        "spiky": [_p(f"spike{i}", "box", (0.35, 0.35, 0.55), c, "head_top", H, (x, 0, 0)) for i, x in enumerate((-0.4, 0.0, 0.4))],
        "bun": [_p("hair", "box", (1.28, 1.28, 0.35), c, "head_top", H),
                _p("bun", "sphere", (0.7, 0.7, 0.7), c, "head_top", H, (0, 0.2, 0.3))],
        "long": [_p("hair", "box", (1.3, 1.3, 0.4), c, "head_top", H),
                 _p("hair_back", "box", (1.3, 0.4, 1.6), c, "head_back", H, (0, 0, -0.3))],
        "ponytail": [_p("hair", "box", (1.28, 1.28, 0.4), c, "head_top", H),
                     _p("ponytail", "box", (0.35, 0.35, 0.9), c, "head_back", H, (0, 0.2, -0.3))],
        "mohawk": [_p("mohawk", "box", (0.3, 1.2, 0.6), c, "head_top", H)],
        "afro_cube": [_p("afro", "box", (1.7, 1.6, 1.0), c, "head_top", H, (0, 0.1, -0.2))],
        "bob": [_p("hair", "box", (1.4, 1.35, 0.9), c, "head_top", H, (0, 0.08, -0.45))],
    }
    return [dict(x) for x in table.get(hair, table["short"])]


def face_parts(extra: str, c: str) -> list[dict]:
    H = "Head"
    table = {
        "glasses_round": [_p("glasses_l", "cylinder", (0.32, 0.32, 0.05), "#26282E", "face", H, (0.22, -0.02, 0.12), rotation=[90, 0, 0]),
                          _p("glasses_r", "cylinder", (0.32, 0.32, 0.05), "#26282E", "face", H, (-0.22, -0.02, 0.12), rotation=[90, 0, 0])],
        "glasses_square": [_p("glasses", "box", (0.95, 0.06, 0.25), "#26282E", "face", H, (0, -0.02, 0.12))],
        "sunglasses": [_p("sunglasses", "box", (1.0, 0.06, 0.28), "#111111", "face", H, (0, -0.02, 0.12))],
        "moustache": [_p("moustache", "box", (0.7, 0.1, 0.16), c, "face", H, (0, -0.02, -0.12))],
        "beard_block": [_p("beard", "box", (1.15, 0.4, 0.9), c, "face", H, (0, 0.05, -0.55))],
        "long_beard": [_p("beard", "box", (1.1, 0.4, 1.6), c, "face", H, (0, 0.05, -0.85))],
        "eyepatch": [_p("eyepatch", "box", (0.28, 0.05, 0.25), "#111111", "face", H, (-0.22, -0.02, 0.12))],
        "blush": [_p(f"blush{i}", "box", (0.18, 0.03, 0.1), "#FFB38A", "face", H, (x, -0.01, -0.05)) for i, x in enumerate((-0.35, 0.35))],
        "freckles": [_p(f"freckle{i}", "box", (0.05, 0.03, 0.05), "#8B5A3C", "face", H, (x, -0.01, 0.0)) for i, x in enumerate((-0.35, -0.28, 0.28, 0.35))],
    }
    return [dict(x) for x in table.get(extra, [])]


def torso_parts(kind: str, c: str, trim: str) -> list[dict]:
    T = "Torso"
    table = {
        "tshirt": [], "sweater": [], "shirt_collar": [_p("collar", "box", (1.2, 1.05, 0.2), "#FFFFFF", "torso_top_edge", T)],
        "hoodie": [_p("hood_back", "box", (1.5, 0.5, 0.6), c, "torso_back", T, (0, 0, 0.6)),
                   _p("pocket", "box", (1.2, 0.06, 0.45), trim, "torso_front", T, (0, 0, -0.55))],
        "striped_jacket": [_p("stripe", "box", (2.06, 1.06, 0.22), trim, "torso_top_edge", T, (0, 0, -1.0))] +
                          [_p(f"lapel{i}", "box", (0.45, 0.06, 1.9), c, "torso_front", T, (x, 0, 0)) for i, x in enumerate((-0.75, 0.75))],
        "jacket": [_p(f"lapel{i}", "box", (0.45, 0.06, 1.9), c, "torso_front", T, (x, 0, 0)) for i, x in enumerate((-0.75, 0.75))],
        "vest": [_p(f"vest{i}", "box", (0.6, 0.06, 1.7), c, "torso_front", T, (x, 0, -0.1)) for i, x in enumerate((-0.65, 0.65))],
        "apron": [_p("apron", "box", (1.7, 0.06, 1.8), c, "torso_front", T, (0, 0, -0.2)),
                  _p("apron_skirt", "box", (1.7, 0.06, 1.2), c, "hips", "Torso", (0, -0.55, -0.3))],
        "overalls": [_p("bib", "box", (1.2, 0.06, 1.0), c, "torso_front", T, (0, 0, -0.45))] +
                    [_p(f"strap{i}", "box", (0.2, 0.06, 1.0), c, "torso_front", T, (x, 0, 0.45)) for i, x in enumerate((-0.45, 0.45))],
        "dress": [_p("dress_skirt", "box", (2.3, 1.3, 1.4), c, "hips", T)],
        "robe": [_p("robe", "box", (2.3, 1.3, 1.95), c, "hips", T, (0, 0, -0.25))],
        "suit": [_p("tie", "box", (0.25, 0.06, 1.3), trim, "torso_front", T, (0, 0, 0.1))] +
                [_p(f"lapel{i}", "box", (0.45, 0.06, 1.9), c, "torso_front", T, (x, 0, 0)) for i, x in enumerate((-0.75, 0.75))],
        "uniform": [_p("badge", "box", (0.35, 0.06, 0.35), "#F5C542", "torso_front", T, (-0.5, 0, 0.45)),
                    _p("belt", "box", (2.05, 1.05, 0.25), "#26282E", "torso_top_edge", T, (0, 0, -1.75))],
        "lab_coat": [_p("coat_front", "box", (2.05, 0.08, 2.0), "#FFFFFF", "torso_front", T),
                     _p("coat_tail", "box", (2.1, 1.1, 1.0), "#FFFFFF", "hips", T)],
    }
    return [dict(x) for x in table.get(kind, [])]


def leg_parts(kind: str, c: str, skin: str) -> list[dict]:
    if kind == "shorts":
        return [_p(f"shorts_{s}", "box", (1.02, 1.02, 0.8), c, f"leg_{s}_top", f"Leg.{s.upper()}") for s in ("r", "l")]
    if kind == "skirt":
        return [_p("skirt", "box", (2.2, 1.2, 0.9), c, "hips", "Torso")]
    if kind == "waders":  # rubber trousers up to the chest, with straps and boots, all one color
        return ([_p(f"wader_boot_{x}", "box", (1.1, 1.15, 0.7), c, f"leg_{x}_foot", f"Leg.{x.upper()}") for x in ("r", "l")] +
                [_p("wader_bib", "box", (1.3, 0.06, 1.0), c, "torso_front", "Torso", (0, 0, -0.45))] +
                [_p(f"wader_strap{i}", "box", (0.2, 0.06, 1.0), c, "torso_front", "Torso", (x, 0, 0.45))
                 for i, x in enumerate((-0.45, 0.45))])
    if kind == "boots_block":
        return [_p(f"boot_{s}", "box", (1.1, 1.15, 0.7), "#5C3A21", f"leg_{s}_foot", f"Leg.{s.upper()}") for s in ("r", "l")]
    return []


def accessory_parts(acc: str, c: str, big: float = 1.0) -> list[dict]:
    T = "Torso"
    table = {
        "mailbag": [_p("bag_strap", "box", (0.25, 0.08, 2.4), c, "torso_front", T, (0.2, 0, 0.1)),
                    _p("mailbag", "box", (1.0 * big, 0.55 * big, 0.85 * big), c, "torso_front", T,
                       (0.6 + 0.45 * big, 0.25, -0.5 - 0.2 * big))],
        "bag": None, "backpack": [_p("backpack", "box", (1.4 * big, 0.6 * big, 1.4 * big), c, "torso_back", T)],
        "cape": [_p("cape", "box", (2.1, 0.12, 3.2), c, "torso_back", T, (0, 0, -0.6))],
        "scarf": [_p("scarf", "box", (2.05, 1.1, 0.35), c, "torso_top_edge", T),
                  _p("scarf_tail", "box", (0.35, 0.08, 0.9), c, "torso_front", T, (0.5, 0, 0.3))],
        "tool_belt": [_p("tool_belt", "box", (2.1, 1.1, 0.3), c, "torso_top_edge", T, (0, 0, -1.8))],
        "bowtie": [_p("bowtie", "box", (0.6, 0.08, 0.25), c, "torso_front", T, (0, 0, 0.8))],
        "necklace": [_p("necklace", "box", (0.25, 0.06, 0.25), "#F5C542", "torso_front", T, (0, 0, 0.5))],
        "wristwatch": [_p("watch", "box", (1.05, 1.05, 0.2), "#26282E", "arm_l_cuff", "Arm.L")],
        "glasses": None, "apron": None, "badge": None,
    }
    if table.get(acc) is None:
        return {"bag": accessory_parts("mailbag", c, big), "glasses": face_parts("glasses_square", c),
                "apron": torso_parts("apron", c, c), "badge": torso_parts("uniform", c, c)[:1]}.get(acc, [])
    return [dict(x) for x in table[acc]]


HELD_ITEMS = {  # simple held items built as parts on the right hand (Arm.R): the item a NEW CHARACTER holds
    "giant_spoon": [{"name": "spoon_handle", "shape": "box", "size": [0.18, 0.18, 1.6], "color": "#C9CDD2",
                     "anchor": "hand_r", "bone": "Arm.R", "offset": [0, 0, 0.3]},
                    {"name": "spoon_bowl", "shape": "sphere", "size": [0.7, 0.3, 0.9], "color": "#C9CDD2",
                     "anchor": "hand_r", "bone": "Arm.R", "offset": [0, 0, 1.4]}],
    "wand": [{"name": "wand", "shape": "box", "size": [0.12, 0.12, 1.4], "color": "#5C3A21", "anchor": "hand_r",
              "bone": "Arm.R", "offset": [0, 0, 0.3]}],
    "clipboard": [{"name": "clipboard", "shape": "box", "size": [0.9, 0.08, 1.2], "color": "#8B5A3C", "anchor": "hand_r",
                   "bone": "Arm.R"}],
    "flag": [{"name": "flag_pole", "shape": "box", "size": [0.1, 0.1, 2.2], "color": "#FFFFFF", "anchor": "hand_r",
              "bone": "Arm.R", "offset": [0, 0, 0.6]},
             {"name": "flag", "shape": "box", "size": [0.9, 0.05, 0.6], "color": "#FF8C1A", "anchor": "hand_r",
              "bone": "Arm.R", "offset": [0.45, 0, 1.4]}],
    "ice_cream_scoop": [{"name": "scoop_handle", "shape": "box", "size": [0.16, 0.16, 0.9], "color": "#C9CDD2",
                         "anchor": "hand_r", "bone": "Arm.R", "offset": [0, 0, 0.2]},
                        {"name": "scoop_bowl", "shape": "sphere", "size": [0.5, 0.5, 0.4], "color": "#C9CDD2",
                         "anchor": "hand_r", "bone": "Arm.R", "offset": [0, 0, 0.75]}],
    "fishing_rod": [{"name": "rod", "shape": "box", "size": [0.1, 0.1, 3.4], "color": "#5C3A21", "anchor": "hand_r",
                     "bone": "Arm.R", "offset": [0, -0.6, 1.4], "rotation": [-25, 0, 0]},
                    {"name": "rod_line", "shape": "box", "size": [0.03, 0.03, 1.6], "color": "#EDEDED",
                     "anchor": "hand_r", "bone": "Arm.R", "offset": [0, -1.35, 2.2]},
                    {"name": "rod_float", "shape": "sphere", "size": [0.3, 0.3, 0.3], "color": "#E8433F",
                     "anchor": "hand_r", "bone": "Arm.R", "offset": [0, -1.35, 1.4]}],
    "building_block": [{"name": "block", "shape": "box", "size": [0.7, 0.7, 0.7], "color": "#2BB3A3",
                        "anchor": "hand_r", "bone": "Arm.R", "offset": [0, -0.2, 0.1]},
                       {"name": "block_stud", "shape": "cylinder", "radius": 0.15, "height": 0.15, "color": "#2BB3A3",
                        "anchor": "hand_r", "bone": "Arm.R", "offset": [0, -0.2, 0.52]}],
    "stop_sign": [{"name": "sign_pole", "shape": "box", "size": [0.1, 0.1, 1.8], "color": "#C9CDD2", "anchor": "hand_r",
                   "bone": "Arm.R", "offset": [0, 0, 0.5]},
                  {"name": "sign", "shape": "cylinder", "radius": 0.5, "height": 0.08, "color": "#E8433F",
                   "anchor": "hand_r", "bone": "Arm.R", "offset": [0, 0, 1.6], "rotation": [90, 0, 0], "segments": 8}],
}

PART_WORDS = {
    "hat": ["top_hat", "bucket_hat", "hard_hat", "chef_hat", "cowboy_hat", "party_hat", "pointy_hat", "crown",
            "headband", "helmet", "hood", "beanie", "paper_hat", "rain_hat", "visor", "cap"],
    "hair": ["afro_cube", "ponytail", "mohawk", "spiky", "bun", "long", "bob", "bald", "short"],
    "face": ["glasses_round", "glasses_square", "sunglasses", "long_beard", "beard_block", "moustache", "eyepatch",
             "freckles", "blush"],
    "torso": ["lab_coat", "shirt_collar", "overalls", "uniform", "hoodie", "jacket", "sweater", "apron", "dress",
              "robe", "suit", "vest", "striped_jacket", "tshirt"],
    "legs": ["waders", "boots_block", "shorts", "skirt", "pants"],
    "accessory": ["tool_belt", "wristwatch", "necklace", "backpack", "mailbag", "bowtie", "scarf", "cape", "bag"],
}
WORD_ALIASES = {"chef hat": "chef_hat", "tall chef hat": "chef_hat", "top hat": "top_hat", "pointy hat": "pointy_hat",
                "wizard hat": "pointy_hat", "hard hat": "hard_hat", "bucket hat": "bucket_hat", "cowboy hat": "cowboy_hat",
                "party hat": "party_hat", "lab coat": "lab_coat", "beard": "beard_block", "long beard": "long_beard",
                "long white beard": "long_beard", "glasses": "glasses_square", "round glasses": "glasses_round",
                "tool belt": "tool_belt", "watch": "wristwatch", "boots": "boots_block", "robe": "robe",
                "spoon": "giant_spoon", "giant spoon": "giant_spoon", "mail bag": "mailbag", "bag": "mailbag",
                "stop sign": "stop_sign", "paper hat": "paper_hat", "rain hat": "rain_hat", "satchel": "mailbag",
                "ice cream scoop": "ice_cream_scoop", "silver ice cream scoop": "ice_cream_scoop", "scoop": "ice_cream_scoop",
                "fishing rod": "fishing_rod", "long fishing rod": "fishing_rod", "building block": "building_block",
                "teal building block": "building_block", "afro": "afro_cube", "pony tail": "ponytail"}


def parts_from_words(looks: str) -> dict:
    """Plain 'Looks:' words -> {hat, hair, face[], torso, legs, accessory[], held, colors{slot: hex}, big}."""
    t = " " + looks.lower().replace("-", " ") + " "
    for k, v in sorted(WORD_ALIASES.items(), key=lambda kv: -len(kv[0])):
        t = t.replace(f" {k} ", f" {v} ").replace(f" {k},", f" {v},")
    out = {"hat": None, "hair": None, "face": [], "torso": None, "legs": None, "accessory": [], "held": None,
           "colors": {}, "big": 1.0, "height": None}
    words = t.split()

    def color_before(token):
        i = next((k for k, w in enumerate(words) if w.strip(",.") == token), None)
        if i is None:
            return None
        for w in reversed(words[max(0, i - 3):i]):
            c = color(w.strip(",."), "")
            if c:
                return c
        return None

    for slot, names in PART_WORDS.items():
        for n in names:
            if re.search(rf"\b{n}\b", t):
                if slot in ("face", "accessory"):
                    out[slot].append(n)
                elif out[slot] is None:
                    out[slot] = n
                c = color_before(n)
                if c:
                    out["colors"][n] = c
    for item in HELD_ITEMS:
        if re.search(rf"\b{item}\b", t):
            out["held"] = item
    if re.search(r"\b(huge|giant|enormous|massive)\s+\w*\s*(mailbag|backpack)", t):
        out["big"] = 1.6
    m = re.search(r"\b(\w+)\s+(shirt|tshirt|sweater|hoodie|uniform|robe|dress|suit|jacket|outfit)\b", t)
    if m and color(m.group(1), ""):
        out["colors"]["shirt"] = color(m.group(1), "")
    if re.search(r"jacket with a (\w+) stripe", t):
        out["torso"] = "striped_jacket"
        c = color(re.search(r"jacket with a (\w+) stripe", t).group(1), "")
        if c:
            out["colors"]["trim"] = c
    if re.search(r"\b(kid|child)\b", t):
        out["height"] = 0.82
    m = re.search(r"\b(\w+)\s+(pants|shorts|skirt|jeans|waders)\b", t)
    if m and color(m.group(1), ""):
        out["colors"]["pants"] = color(m.group(1), "")
    return out


def kit_character(spec: dict) -> dict:
    """Short spec -> build_cast BUILD_SPEC entry (with id, name, signature_color).

    spec: {id, name, skin, shirt, pants, hat, hat_color, hair, hair_color, face_extras[], torso, legs,
           accessory | accessories[], accessory_color, held, face (mouth), height, signature_color, big}"""
    skin = color(spec.get("skin"), "#E8B08A")
    shirt = color(spec.get("shirt"), "#3B6FD8")
    pants = color(spec.get("pants"), "#33333A")
    hat = (spec.get("hat") or "none").lower()
    hair = (spec.get("hair") or ("none" if hat in ("hood", "helmet", "chef_hat", "top_hat", "pointy_hat", "crown",
                                                   "bucket_hat", "cowboy_hat") else "short")).lower()
    hair_c = color(spec.get("hair_color"), "#5C3A21")
    hat_c = color(spec.get("hat_color"), shirt)
    accs = spec.get("accessories") or ([spec["accessory"]] if spec.get("accessory") else [])
    acc_c = color(spec.get("accessory_color"), "#8B5A3C")
    torso = (spec.get("torso") or "tshirt").lower()
    legs = (spec.get("legs") or "pants").lower()
    sig = color(spec.get("signature_color"), shirt)
    mouth = spec.get("face") if spec.get("face") in MOUTHS else "smile"
    parts = hat_parts(hat, hat_c) + hair_parts(hair, hair_c)
    for fx in spec.get("face_extras", []):
        parts += face_parts(fx, color(spec.get("face_color"), hair_c))
    parts += torso_parts(torso, color(spec.get("torso_color"), shirt), color(spec.get("trim"), "#26282E"))
    parts += leg_parts(legs, pants, skin)
    for a in accs:
        parts += accessory_parts(a.lower(), acc_c, float(spec.get("big", 1.0)))
    if spec.get("held") in HELD_ITEMS:
        parts += [dict(x) for x in HELD_ITEMS[spec["held"]]]
    out = {
        "id": spec["id"], "name": spec.get("name", spec["id"].replace("_", " ").title()),
        "signature_color": sig, "mouth": mouth,
        "height_scale": float(spec.get("height", 1.0)),
        "colors": {"head": skin, "torso": shirt, "arms": skin if spec.get("bare_arms") else shirt,
                   "legs": skin if legs == "shorts" else pants},
        "parts": parts,
    }
    if isinstance(spec.get("r15"), dict):  # an explicit R15 look (hair, layer, shoes) rides along to build_cast
        out["r15"] = dict(spec["r15"])
    if spec.get("prop") in ("key", "lollipop", "scissors", "handbag", "dumbbell"):
        out["prop"] = {"type": spec["prop"], "bone": "Arm.R", "color": color(spec.get("prop_color"), "#F5C542")}
    return out


def kit_creature(spec: dict) -> dict:
    """Short creature spec -> build_cast BUILD_SPEC entry for the creature mold (Dice's dog rig, re-proportioned).

    spec: {id, name, kind: "creature", body_color, signature_color, face (mouth), body {scale, body, leg, head, legs,
           ears, tail, paws}, extras [parts]}"""
    body = color(spec.get("body_color"), "#D9A05B")
    extras = []
    for part in spec.get("extras", []):
        q = dict(part)
        q["color"] = color(part.get("color"), body)
        extras.append(q)
    b = dict(spec.get("body", {}))
    if b.get("paws"):
        b["paws"] = color(b["paws"], "#FFFFFF")
    return {
        "id": spec["id"], "name": spec.get("name", spec["id"].replace("_", " ").title()),
        "kind": "creature", "signature_color": color(spec.get("signature_color"), body),
        "mouth": spec.get("face") if spec.get("face") in MOUTHS else "small_smile",
        "colors": {"body": body}, "body": b, "extras": extras,
        "parts": [{"name": e["name"]} for e in extras],
    }


def kit_any(spec: dict) -> dict:
    """R6 townsperson or creature, by spec["kind"]."""
    return kit_creature(spec) if spec.get("kind") == "creature" else kit_character(spec)
