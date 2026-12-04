"""The master pack contract: what must exist under settings.assets_dir().

The pack is write-once. ``ensure_pack()`` lists missing paths; ``build_pack()``
builds only those pieces and never rebuilds or overwrites an existing file.
"""

import os

from app.cuberton import settings
from app.cuberton.bible import Bible, default_bible

TURNAROUND = ("front.png", "side.png", "back.png", "face.png")
EXPRESSIONS = ("neutral", "happy", "angry", "shocked", "sad")
SET_CAMERAS = ("wide", "medium")
WELCOME_SIGN = "welcome_sign"


def assets_root() -> str:
    return settings.resolve_path(settings.assets_dir())


def masters_dir() -> str:
    return os.path.join(assets_root(), "masters")


def char_dir(char_id: str) -> str:
    return os.path.join(masters_dir(), char_id)


def char_blend(char_id: str) -> str:
    return os.path.join(char_dir(char_id), f"{char_id}.blend")


def set_blend(location_id: str) -> str:
    return os.path.join(assets_root(), "sets", f"{location_id}.blend")


def plate_path(location_id: str, camera: str) -> str:
    return os.path.join(assets_root(), "plates", f"{location_id}_{camera}.png")


def welcome_sign_path() -> str:
    return os.path.join(assets_root(), "plates", f"{WELCOME_SIGN}.png")


def manifest_path() -> str:
    return os.path.join(masters_dir(), "build_manifest.json")


def build_spec_path() -> str:
    return os.path.join(assets_root(), "build_spec.json")


def character_files(char_id: str) -> list[str]:
    d = char_dir(char_id)
    files = [char_blend(char_id)]
    files += [os.path.join(d, name) for name in TURNAROUND]
    files.append(os.path.join(d, "face_decal.png"))
    files += [os.path.join(d, "faces", f"{e}.png") for e in EXPRESSIONS]
    return files


def location_files(location_id: str) -> list[str]:
    return [set_blend(location_id)] + [plate_path(location_id, cam) for cam in SET_CAMERAS]


# Paste 8 and 9 additions.
def prop_files() -> list[str]:
    from app.cuberton.blender_build import PROP_IDS

    return [os.path.join(assets_root(), "props", f"{p}.blend") for p in PROP_IDS] + \
           [os.path.join(assets_root(), "props", p, "front.png") for p in PROP_IDS]


def fx_files() -> list[str]:
    return [os.path.join(assets_root(), "fx", "poof.mov"), os.path.join(assets_root(), "fx", "pop_in.blend")]


def plate_still(plate_id: str) -> str:
    return os.path.join(assets_root(), "plates", f"{plate_id}.png")


def plate_files() -> list[str]:
    from app.cuberton.shot_types import PLATES

    return [plate_still(p) for p in PLATES]


def sfx_files() -> list[str]:
    from app.cuberton import sfx

    return sfx.sfx_files()


def pack_files(bible: Bible) -> list[str]:
    files = []
    for char_id in bible.cast_ids():
        files += character_files(char_id)
    for loc_id in bible.location_ids():
        files += location_files(loc_id)
    files.append(welcome_sign_path())
    files += prop_files() + fx_files() + plate_files() + sfx_files()
    files.append(manifest_path())
    return files


def ensure_pack(bible: Bible | None = None) -> list[str]:
    """Return every pack path that does not exist yet (empty list = complete pack)."""
    bible = bible or default_bible()
    return [p for p in pack_files(bible) if not os.path.isfile(p)]


def build_pack(bible: Bible | None = None) -> list[str]:
    """Build only the missing pieces, then write build_manifest.json. Returns files created."""
    from app.cuberton import blender_build

    bible = bible or default_bible()
    missing = ensure_pack(bible)
    if not missing:
        return []
    from app.cuberton import sfx

    sfx.build_missing()
    missing = ensure_pack(bible)
    if not missing:
        return []
    missing_chars = [c for c in bible.cast_ids() if any(p in missing for p in character_files(c))]
    missing_sets = [loc for loc in bible.location_ids() if any(p in missing for p in location_files(loc))]
    if welcome_sign_path() in missing:
        missing_sets.append(WELCOME_SIGN)
    extras = []
    from app.cuberton.blender_build import PROP_IDS

    props = [p for p in PROP_IDS if any(f in missing for f in (
        os.path.join(assets_root(), "props", f"{p}.blend"), os.path.join(assets_root(), "props", p, "front.png")))]
    if props:
        extras.append(("build_props.py", "props", ["--what", "props", "--only", ",".join(props)]))
    if any(f in missing for f in fx_files()):
        extras.append(("build_props.py", "poof fx", ["--what", "fx"]))
    if any(f in missing for f in plate_files()):
        extras.append(("build_props.py", "plate stills", ["--what", "plates"]))
    made = blender_build.build(bible, missing_chars, missing_sets, extras)
    from app.cuberton import registry

    registry.seed_existing(bible)  # Paste 13: the existing pack is version 1, approved
    return made
