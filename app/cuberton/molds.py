"""Save the Drizzle-style set molds as versioned kits (Dec 4 remodel, Set-Mold-Library.md).

python -m app.cuberton --save-molds corner,bakery,...  (empty = every built set)

Each mold's .blend and plates are copied to assets/cuberton/kit/sets/<id>/v<N>/ and registered as a new
unapproved "set" version. Aidan approves each mold (--approve <id> <N>) before an episode may use it.
"""

import glob
import os
import shutil

from app.cuberton import assets, registry

MOLD_NAMES = {
    "opal_porch": "HOUSE_COTTAGE (Grandma Opal)", "narrator_house": "HOUSE_COTTAGE (narrator, grey)",
    "bakery": "BAKERY_SHOP (Crumb & Sons)", "barbershop": "BARBER_SHOP (Vern's)", "townhall": "TOWN_HALL",
    "townhall_clock": "TOWN_HALL clock", "main_street": "MAIN_STREET", "corner": "MAIN_STREET corner (Main & 1st)",
    "green": "PARK (Cuberton Green)", "town_wide": "TOWN overview", "playground": "PLAYGROUND (park)", "gym": "GYM",
}


def save_set_molds(ids: list[str] | None = None, note: str = "Dec 4 Drizzle-style mold") -> list[str]:
    root = assets.assets_root()
    sets_dir = os.path.join(root, "sets")
    ids = ids or sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(sets_dir, "*.blend")))
    data = registry.load()
    saved = []
    for sid in ids:
        src = os.path.join(sets_dir, f"{sid}.blend")
        if not os.path.isfile(src):
            continue
        version = registry.next_version(sid, data)
        dst_dir = os.path.join(root, "kit", "sets", sid, f"v{version}")
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, f"{sid}.blend")
        shutil.copy2(src, dst)
        for plate in glob.glob(os.path.join(root, "plates", f"{sid}*.png")):
            shutil.copy2(plate, dst_dir)
        registry.register(sid, "set", version, dst, {"source": note, "mold": MOLD_NAMES.get(sid, sid)}, False, data=data)
        saved.append(f"{sid} v{version}")
    registry.save(data)
    return saved


def save_cast_molds(note: str = "Dec 4 R15 / pet remodel") -> list[str]:
    """Copy each main-cast master (R15 people, remodeled Dice) to assets/cuberton/kit/characters/<id>/v<N>/ and
    register it as a new unapproved character version."""
    from app.cuberton.bible import default_bible

    root = assets.assets_root()
    data = registry.load()
    saved = []
    for cid in default_bible().cast_ids():
        src_dir = os.path.join(root, "masters", cid)
        if not os.path.isfile(os.path.join(src_dir, f"{cid}.blend")):
            continue
        version = registry.next_version(cid, data)
        dst_dir = os.path.join(root, "kit", "characters", cid, f"v{version}", "masters", cid)
        shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
        registry.register(cid, "character", version, os.path.join(dst_dir, f"{cid}.blend"), {"source": note}, False,
                          data=data)
        saved.append(f"{cid} v{version}")
    registry.save(data)
    return saved
