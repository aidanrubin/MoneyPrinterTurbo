"""Plain-data kit specs (Paste 13 Step B, Paste 15 parts kit). No Blender here.

kit_character(spec) turns a short townsperson spec
    {id, name, skin, shirt, pants, hat, hat_color, hair_color, accessory, accessory_color, face, height}
into the Paste 4 BUILD_SPEC shape that blender/build_cast.py builds, so a new
townsperson has the same R6 rig, bone names and actions as the cast.
"""

import json
import os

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


def _hat_parts(hat: str, hc: str) -> list[dict]:
    if hat in (None, "", "none", "bald"):
        return []
    if hat == "cap":
        return [{"name": "cap", "shape": "box", "size": [1.3, 1.3, 0.4], "color": hc, "anchor": "head_top", "bone": "Head"},
                {"name": "cap_brim", "shape": "box", "size": [1.2, 0.6, 0.12], "color": hc, "anchor": "head_top",
                 "offset": [0, -0.8, -0.14], "bone": "Head"}]
    if hat == "beanie":
        return [{"name": "beanie", "shape": "box", "size": [1.32, 1.32, 0.7], "color": hc, "anchor": "head_top",
                 "offset": [0, 0, -0.2], "bone": "Head"},
                {"name": "beanie_pom", "shape": "sphere", "size": [0.4, 0.4, 0.4], "color": "#FFFFFF",
                 "anchor": "head_top", "offset": [0, 0, 0.3], "bone": "Head"}]
    if hat == "top_hat":
        return [{"name": "top_hat_brim", "shape": "cylinder", "radius": 0.85, "height": 0.12, "color": hc,
                 "anchor": "head_top", "bone": "Head"},
                {"name": "top_hat", "shape": "cylinder", "radius": 0.55, "height": 1.1, "color": hc,
                 "anchor": "head_top", "offset": [0, 0, 0.1], "bone": "Head"}]
    if hat == "bun":
        return [{"name": "hair", "shape": "box", "size": [1.28, 1.28, 0.35], "color": hc, "anchor": "head_top", "bone": "Head"},
                {"name": "bun", "shape": "sphere", "size": [0.7, 0.7, 0.7], "color": hc, "anchor": "head_top",
                 "offset": [0, 0.2, 0.3], "bone": "Head"}]
    if hat == "bob":
        return [{"name": "hair", "shape": "box", "size": [1.4, 1.35, 0.9], "color": hc, "anchor": "head_top",
                 "offset": [0, 0.08, -0.45], "bone": "Head"}]
    if hat == "spiky":
        return [{"name": f"spike{i}", "shape": "box", "size": [0.35, 0.35, 0.55], "color": hc, "anchor": "head_top",
                 "offset": [x, 0, 0], "bone": "Head"} for i, x in enumerate((-0.4, 0.0, 0.4))]
    return [{"name": "hair", "shape": "box", "size": [1.25, 1.25, 0.5], "color": hc, "anchor": "head_top", "bone": "Head"}]


def _accessory_parts(acc: str, ac: str) -> list[dict]:
    if acc in (None, "", "none"):
        return []
    if acc in ("mailbag", "bag"):
        return [{"name": "bag_strap", "shape": "box", "size": [0.25, 0.08, 2.4], "color": ac, "anchor": "torso_front",
                 "offset": [0.2, 0, 0.1], "bone": "Torso"},
                {"name": "bag", "shape": "box", "size": [1.0, 0.5, 0.8], "color": ac, "anchor": "torso_front",
                 "offset": [1.05, 0.25, -0.65], "bone": "Torso"}]
    if acc == "backpack":
        return [{"name": "backpack", "shape": "box", "size": [1.4, 0.6, 1.4], "color": ac, "anchor": "torso_back", "bone": "Torso"}]
    if acc == "scarf":
        return [{"name": "scarf", "shape": "box", "size": [2.05, 1.1, 0.35], "color": ac, "anchor": "torso_top_edge", "bone": "Torso"}]
    if acc == "glasses":
        return [{"name": "glasses", "shape": "box", "size": [1.0, 0.06, 0.12], "color": "#26282E", "anchor": "head_top",
                 "offset": [0, -0.62, -0.5], "bone": "Head"}]
    if acc == "apron":
        return [{"name": "apron", "shape": "box", "size": [1.7, 0.06, 1.8], "color": ac, "anchor": "torso_front",
                 "offset": [0, 0, -0.2], "bone": "Torso"}]
    if acc == "badge":
        return [{"name": "badge", "shape": "box", "size": [0.35, 0.06, 0.35], "color": "#F5C542", "anchor": "torso_front",
                 "offset": [-0.5, 0, 0.4], "bone": "Torso"}]
    if acc == "bowtie":
        return [{"name": "bowtie", "shape": "box", "size": [0.6, 0.08, 0.25], "color": ac, "anchor": "torso_front",
                 "offset": [0, 0, 0.8], "bone": "Torso"}]
    return []


def kit_character(spec: dict) -> dict:
    """Short spec -> build_cast BUILD_SPEC entry (with id, name, signature_color)."""
    skin = color(spec.get("skin"), "#E8B08A")
    shirt = color(spec.get("shirt"), "#3B6FD8")
    pants = color(spec.get("pants"), "#33333A")
    hat = (spec.get("hat") or "hair_block").lower()
    hat_c = color(spec.get("hat_color") or (shirt if hat in ("cap", "beanie") else spec.get("hair_color")), "#5C3A21")
    acc = (spec.get("accessory") or "none").lower()
    acc_c = color(spec.get("accessory_color"), "#8B5A3C")
    sig = color(spec.get("signature_color"), shirt)
    mouth = spec.get("face") if spec.get("face") in MOUTHS else "smile"
    out = {
        "id": spec["id"], "name": spec.get("name", spec["id"].replace("_", " ").title()),
        "signature_color": sig, "mouth": mouth,
        "height_scale": float(spec.get("height", 1.0)),
        "colors": {"head": skin, "torso": shirt, "arms": shirt if not spec.get("bare_arms") else skin, "legs": pants},
        "parts": _hat_parts(hat, hat_c) + _accessory_parts(acc, acc_c),
    }
    if spec.get("prop") in ("key", "lollipop", "scissors", "handbag", "dumbbell"):
        out["prop"] = {"type": spec["prop"], "bone": "Arm.R", "color": color(spec.get("prop_color"), "#F5C542")}
    return out
