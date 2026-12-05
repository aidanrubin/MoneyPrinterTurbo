"""Project-side driver for the one-time Blender builds of the cast and sets.

Exports build_spec.json (the ONLY input the Blender scripts read), draws the
face decals, then runs Blender headless. Everything is write-once.
"""

import json
import os
import subprocess
import tempfile

from loguru import logger

from app.cuberton import assets, faces, setup_check
from app.cuberton.bible import Bible

BLENDER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender")

# Classic R6 spec. 1 stud = 1 Blender unit. *_studs are W x H x D (the R6
# convention); *_size are Blender (x, y, z) with the character facing -Y.
R6 = {
    "torso_studs": [2, 2, 1],
    "arm_studs": [1, 2, 1],
    "leg_studs": [1, 2, 1],
    "head_radius": 0.6,
    "head_height": 1.2,
    "head_sink": 0.05,
    "leg_size": [1, 1, 2],
    "leg_x": 0.5,
    "leg_z": 1.0,
    "torso_size": [2, 1, 2],
    "torso_z": 3.0,
    "arm_size": [1, 1, 2],
    "arm_x": 1.5,
    "arm_z": 3.0,
    "head_z": 4.55,
    "face_plane": [1.05, 0.59],
    "face_proud": 0.01,
    "bevel": 0.04,
    "roughness": 0.4,
}

# Render look for the whole pack. The spec's light rig (sun 2.5, world 0.82,
# an even fill) lights a camera-facing surface at ~1.5x its albedo; the
# exposure offset maps a front-lit surface back onto its hex so the flat
# palette colors render as themselves (measured: signature colors land within
# +/-26 per channel). specular 0.3 = slight satin sheen.
LOOK = {"exposure": -0.6, "specular": 0.3, "sun_energy": 2.5, "fill_energy": 0.6, "world": 0.82}

# Per-character build table, keyed by bible character id. Sizes in studs.
# "parts" are extra blocks: shape box|sphere|cylinder, an anchor on the body,
# an optional offset, and the bone they ride on. "pose" rotations (degrees,
# about X at the bone's pivot) are baked into the rest pose.
BUILD_SPEC = {
    "marla": {
        "mouth": "wide_smile",
        "height_scale": 1.08,
        "colors": {"head": "#7A4A21", "torso": "#7C3AED", "arms": "#7C3AED", "legs": "#33333A"},
        "parts": [
            {"name": "hair", "shape": "box", "size": [1.3, 1.25, 0.9], "color": "#7C3AED",
             "anchor": "head_top", "offset": [0, 0.15, 0], "bone": "Head"},
            {"name": "trim", "shape": "box", "size": [2.02, 1.02, 0.18], "color": "#F5C542",
             "anchor": "torso_top_edge", "bone": "Torso"},
        ],
        "prop": {"type": "key", "bone": "Arm.R", "color": "#F5C542"},
    },
    "bruno": {
        "mouth": "smile",
        "height_scale": 0.92,
        "torso": {"size": [2.5, 1.1, 2]},
        "legs": {"height": 1.6},
        "colors": {"head": "#E8B08A", "torso": "#E63946", "arms": "#E63946", "legs": "#B07D4F"},
        "parts": [
            # A unit (radius-1) sphere scaled (1.1, 0.55, 1.1): 2.2 x 1.1 x 2.2 studs.
            {"name": "belly", "shape": "sphere", "size": [2.2, 1.1, 2.2], "color": "#E63946",
             "anchor": "torso_front_lower", "bone": "Torso"},
            # The apron hangs from the chest and drapes over the belly.
            {"name": "apron", "shape": "box", "size": [1.4, 0.06, 1.5], "color": "#FFFFFF",
             "anchor": "torso_front", "drape_over": "belly", "bone": "Torso"},
            {"name": "hat", "shape": "cylinder", "radius": 0.62, "height": 0.65, "color": "#FFFFFF",
             "anchor": "head_top", "bone": "Head"},
            {"name": "hat_top", "shape": "sphere", "size": [1.56, 1.56, 0.858], "color": "#FFFFFF",
             "anchor": "head_top", "offset": [0, 0, 0.22], "bone": "Head"},
        ],
        "prop": {"type": "rolling_pin", "bone": "Arm.R", "color": "#B07D4F"},
        "pose": {"Arm.R": 145},
    },
    "brick": {
        "mouth": "grin",
        "torso": {"top_width": 3.0, "bottom_width": 2.0, "size": [3.0, 1, 2]},
        "legs": {"height": 1.0},
        "head": {"radius": 0.5, "height": 1.0},
        "colors": {"head": "#C68863", "torso": "#FF7A1A", "arms": "#C68863", "legs": "#17181C"},
        "parts": [
            {"name": "hair", "shape": "box", "size": [1.05, 1.05, 0.25], "color": "#17181C",
             "anchor": "head_top", "bone": "Head"},
        ],
        "prop": {"type": "dumbbell", "bone": "Arm.R", "color": "#8E949C"},
    },
    "pearl": {
        "mouth": "smile",
        "height_scale": 0.78,
        "torso": {"top_width": 1.5, "bottom_width": 2.2, "size": [2.2, 1, 1.9]},
        "legs": {"height": 0.7},
        "arms": {"height": 1.2},
        "colors": {"head": "#F0C8A0", "torso": "#A678E8", "arms": "#A678E8", "legs": "#A678E8"},
        "parts": [
            {"name": "bun", "shape": "box", "size": [0.55, 0.55, 0.55], "color": "#C9CDD2",
             "anchor": "head_top", "bone": "Head"},
        ],
        "prop": {"type": "handbag", "bone": "Arm.L", "color": "#C2187A"},
        "pose": {"Torso": 12},
    },
    "wren": {
        "mouth": "flat",
        "height_scale": 1.10,
        "torso": {"size": [1.6, 1, 2]},
        "legs": {"height": 2.5},
        "colors": {"head": "#5C3A21", "torso": "#3FA7F5", "arms": "#3FA7F5", "legs": "#3FA7F5"},
        "parts": [
            {"name": "cap", "shape": "box", "size": [1.3, 1.3, 0.35], "color": "#3FA7F5",
             "anchor": "head_top", "bone": "Head"},
            {"name": "brim", "shape": "box", "size": [1.3, 0.5, 0.08], "color": "#3FA7F5",
             "anchor": "head_top", "offset": [0, -0.85, 0], "bone": "Head"},
            {"name": "vest", "shape": "box", "size": [1.2, 0.06, 1.4], "color": "#C6F542",
             "anchor": "torso_front", "bone": "Torso"},
        ],
        "prop": {"type": "paddle", "bone": "Arm.R", "color": "#E63946", "handle_color": "#33333A"},
        "pose": {"Arm.R": -170},
    },
    "sal": {
        "mouth": "smile",
        "colors": {"head": "#D9A066", "torso": "#12B5A5", "arms": "#12B5A5", "legs": "#20242A"},
        "parts": [
            {"name": "hair", "shape": "box", "size": [1.25, 1.25, 1.0], "color": "#20242A",
             "anchor": "head_top", "bone": "Head"},
            {"name": "stripe", "shape": "box", "size": [0.5, 0.06, 1.8], "color": "#FFFFFF",
             "anchor": "torso_front", "bone": "Torso"},
        ],
        "prop": {"type": "scissors", "bone": "Arm.R", "color": "#C9CDD2"},
    },
    "pip": {
        "mouth": "flat",
        "height_scale": 0.55,
        "head": {"shape": "cube", "size": [1.6, 1.5, 1.4]},
        "torso": {"size": [1.8, 0.9, 1.4]},
        "arms": {"size": [0.8, 0.8, 1.1]},
        "legs": {"size": [0.8, 0.8, 0.9]},
        "colors": {"head": "#8A5A33", "torso": "#FFD23F", "arms": "#FFD23F", "legs": "#2D5DA6"},
        "parts": [
            {"name": "hair", "shape": "box", "size": [0.7, 0.7, 0.3], "color": "#2D5DA6",
             "anchor": "head_top", "bone": "Head"},
            {"name": "backpack", "shape": "box", "size": [1.5, 0.6, 1.5], "color": "#EF3E36",
             "anchor": "torso_back", "bone": "Torso"},
        ],
        "prop": {"type": "lollipop", "bone": "Arm.R", "color": "#EF3E36"},
    },
    "fern": {
        "mouth": "smile",
        "height_scale": 1.12,
        "torso": {"size": [1.7, 1, 2]},
        "legs": {"height": 2.5},
        "colors": {"head": "#F2C29B", "torso": "#2E9E5B", "arms": "#2E9E5B", "legs": "#23272E"},
        "parts": [
            {"name": "hair", "shape": "box", "size": [1.25, 0.35, 2.2], "color": "#23272E",
             "anchor": "head_back", "bone": "Head"},
        ],
        "prop": {"type": "leash", "bone": "Arm.R", "color": "#23272E", "with_dog": "dog"},
    },
    "dog": {
        "mouth": "small_smile",
        "kind": "dog",
        "colors": {"body": "#D9A05B"},
    },
    "narrator_extra": {
        "mouth": "flat",
        "colors": {"head": "#F0C8A0", "torso": "#C9A27A", "arms": "#C9A27A", "legs": "#33333A"},
        "parts": [
            {"name": "hair", "shape": "box", "size": [1.25, 1.25, 0.3], "color": "#5C3A21",
             "anchor": "head_top", "bone": "Head"},
        ],
    },
}

# Location builds live in blender/build_sets.py (one builder per bible id).
SET_BUILDERS = ("welcome_sign",)
# Paste 8 props (blender/props_lib.py builds them; build_props.py saves and previews them).
PROP_IDS = ("pct_tag", "chance_button", "role_title", "knife", "wand", "toy_gun", "ticket_pad", "ticket", "sweater",
            "needles", "word_bubble", "empty_bubble", "thesaurus", "word_cards", "old_sandwich", "pillows", "whistle")
# Paste 8: the bigger town (blender/build_sets_town.py).
TOWN_SET_BUILDERS = ("main_street", "town_wide", "barbershop", "opal_porch", "narrator_house", "townhall_clock",
                     "corner", "bakery", "green", "townhall", "playground", "gym")


class BuildError(RuntimeError):
    """The Blender build failed or a spec entry is missing."""


def export_build_spec(bible: Bible, path: str | None = None) -> str:
    """Write build_spec.json from the bible + BUILD_SPEC; unchanged content is not rewritten."""
    path = path or assets.build_spec_path()
    characters = []
    for char_id in bible.cast_ids():
        if char_id not in BUILD_SPEC:
            raise BuildError(f"bible character '{char_id}' has no BUILD_SPEC entry")
        char = bible.character(char_id)
        if not char.get("signature_color"):
            raise BuildError(f"bible character '{char_id}' has no signature_color")
        entry = {"id": char_id, "name": char["name"], "signature_color": char["signature_color"]}
        entry.update(BUILD_SPEC[char_id])
        characters.append(entry)
    locations = [
        {"id": loc_id, "name": bible.location(loc_id)["name"], "plate_prompt": bible.location(loc_id)["plate_prompt"]}
        for loc_id in bible.location_ids()
    ]
    for loc in locations:
        if loc["id"] not in SET_BUILDERS + TOWN_SET_BUILDERS:
            raise BuildError(f"bible location '{loc['id']}' has no set builder in blender/build_sets.py")
    spec = {"r6": R6, "look": LOOK, "characters": characters, "locations": locations}
    text = json.dumps(spec, ensure_ascii=False, indent=2) + "\n"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.isfile(path) or open(path, encoding="utf-8").read() != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return path


def _run_blender(script: str, args: list[str], label: str) -> str:
    blender = setup_check.blender_path()
    if not blender:
        raise BuildError("Blender not found; run python -m app.cuberton --check-setup")
    cmd = [blender, "--background", "--factory-startup", "--python", os.path.join(BLENDER_DIR, script), "--", *args]
    logger.info(f"blender {label}: {' '.join(cmd[-len(args):])}")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    log = (proc.stdout or "") + (proc.stderr or "")
    for line in log.splitlines():
        if line.startswith("[cuberton]"):
            logger.info(line)
    if proc.returncode != 0 or "Traceback" in log:
        tail = "\n".join(log.splitlines()[-40:])
        raise BuildError(f"blender {label} failed (exit {proc.returncode}). Log tail:\n{tail}")
    return log


def build(bible: Bible, char_ids: list[str], set_ids: list[str], extras: list | None = None) -> list[str]:
    before = set(assets.ensure_pack(bible))
    spec_path = export_build_spec(bible)
    out = assets.assets_root()

    with tempfile.TemporaryDirectory(prefix="cuberton_manifest_") as frag_dir:
        if char_ids:
            for char_id in char_ids:
                faces.render_face_set(assets.char_dir(char_id), BUILD_SPEC[char_id]["mouth"])
            _run_blender(
                "build_cast.py",
                ["--spec", spec_path, "--out", out, "--only", ",".join(char_ids), "--fragments", frag_dir],
                "cast build",
            )
        old_sets = [s for s in set_ids if s in SET_BUILDERS]
        town_sets = [s for s in set_ids if s in TOWN_SET_BUILDERS]
        if old_sets:
            _run_blender(
                "build_sets.py",
                ["--spec", spec_path, "--out", out, "--only", ",".join(old_sets), "--fragments", frag_dir],
                "set build",
            )
        if town_sets:
            _run_blender(
                "build_sets_town.py",
                ["--spec", spec_path, "--out", out, "--only", ",".join(town_sets), "--fragments", frag_dir],
                "town set build",
            )
        if extras:
            for script, label, args in extras:
                _run_blender(script, ["--spec", spec_path, "--out", out, "--fragments", frag_dir, *args], label)
        _write_manifest(bible, frag_dir)

    after = set(assets.ensure_pack(bible))
    if after:
        raise BuildError("build finished but pack is still missing:\n" + "\n".join(sorted(after)))
    return sorted(before - after)


def _write_manifest(bible: Bible, frag_dir: str):
    path = assets.manifest_path()
    manifest = {"characters": {}, "locations": {}, "props": {}, "fxs": {}, "plates": {}, "actions": {}, "sfxs": {}}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
    for name in sorted(os.listdir(frag_dir)):
        with open(os.path.join(frag_dir, name), encoding="utf-8") as f:
            frag = json.load(f)
        manifest.setdefault(frag["kind"] + "s", {})[frag["id"]] = frag["entry"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
