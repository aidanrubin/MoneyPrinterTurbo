"""The kit registry (Paste 13 Step C): every model, its versions, and approval.

assets/cuberton/kit_registry.json lists every model the town uses:
  {"models": {"<id>": {"type": ..., "versions": {"1": {file, spec, approved, checksum, request, built_at}},
                      "used_in": [episode numbers]}}}

Rules:
- A new or changed model is always a NEW version file; old versions stay.
- Nothing is used in an episode until its version is approved (--approve ID VERSION).
- An episode may pin versions with "models": {"diner": 2}; otherwise the newest
  approved version is used.
The existing pack (cast, sets, Paste 8 props) is registered as version 1, approved.
"""

import hashlib
import json
import os
import time

from app.cuberton import assets

TYPES = ("building", "prop", "character", "set", "street", "interior")


class RegistryError(RuntimeError):
    pass


def registry_path() -> str:
    return os.path.join(assets.assets_root(), "kit_registry.json")


def load() -> dict:
    path = registry_path()
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {"models": {}}
    data.setdefault("models", {})
    return data


def save(data: dict) -> str:
    path = registry_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path


def checksum(path: str) -> str | None:
    if not path or not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _rel(path: str) -> str:
    root = os.path.dirname(os.path.dirname(assets.assets_root()))
    try:
        return os.path.relpath(path, root)
    except ValueError:
        return path


def register(model_id: str, mtype: str, version: int, file: str, spec: dict | None = None, approved: bool = False,
             request: str | None = None, data: dict | None = None) -> dict:
    """Add a version. Refuses to overwrite an existing version (write-once)."""
    if mtype not in TYPES:
        raise RegistryError(f"unknown model type '{mtype}' (one of {', '.join(TYPES)})")
    own = data is None
    data = data or load()
    m = data["models"].setdefault(model_id, {"type": mtype, "versions": {}, "used_in": []})
    if str(version) in m["versions"]:
        raise RegistryError(f"{model_id} v{version} already exists; a change is a new version")
    m["versions"][str(version)] = {"file": _rel(file), "spec": spec or {}, "approved": bool(approved),
                                   "checksum": checksum(file), "request": request,
                                   "built_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if own:
        save(data)
    return m


def latest_version(model_id: str, data: dict | None = None) -> int:
    m = (data or load())["models"].get(model_id)
    return max((int(v) for v in m["versions"]), default=0) if m else 0


def next_version(model_id: str, data: dict | None = None) -> int:
    return latest_version(model_id, data) + 1


def approve(model_id: str, version: int) -> dict:
    data = load()
    m = data["models"].get(model_id)
    if not m or str(version) not in m["versions"]:
        raise RegistryError(f"no model {model_id} v{version} in {registry_path()}")
    m["versions"][str(version)]["approved"] = True
    m["versions"][str(version)]["approved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    save(data)
    return m["versions"][str(version)]


def resolve(model_id: str, pinned: int | None = None, data: dict | None = None) -> tuple[int, dict] | None:
    """(version, entry) for the pinned version, else the newest approved one; None if unregistered."""
    m = (data or load())["models"].get(model_id)
    if not m:
        return None
    if pinned:
        v = m["versions"].get(str(pinned))
        if v is None:
            raise RegistryError(f"episode pins {model_id} v{pinned}, which does not exist")
        return int(pinned), v
    approved = sorted((int(k) for k, v in m["versions"].items() if v.get("approved")), reverse=True)
    if approved:
        return approved[0], m["versions"][str(approved[0])]
    newest = max(int(k) for k in m["versions"])
    return newest, m["versions"][str(newest)]


def seed_existing(bible) -> list[str]:
    """Register the existing pack as version 1, approved (idempotent)."""
    data = load()
    added = []
    for cid in bible.cast_ids():
        if cid not in data["models"]:
            register(cid, "character", 1, assets.char_blend(cid), {"source": "Paste 4 cast"}, True, data=data)
            added.append(cid)
    for lid in bible.location_ids():
        f = assets.set_blend(lid)
        if lid not in data["models"] and os.path.isfile(f):
            register(lid, "set", 1, f, {"source": "Paste 4/8 set"}, True, data=data)
            added.append(lid)
    props_dir = os.path.join(assets.assets_root(), "props")
    if os.path.isdir(props_dir):
        for name in sorted(os.listdir(props_dir)):
            if not name.endswith(".blend"):
                continue
            pid, f = name[:-6], os.path.join(props_dir, name)
            if pid not in data["models"] and os.path.isfile(f):
                register(pid, "prop", 1, f, {"source": "Paste 8 prop"}, True, data=data)
                added.append(pid)
    if added:
        save(data)
    return added


def _abs(rel: str) -> str:
    root = os.path.dirname(os.path.dirname(assets.assets_root()))
    return rel if os.path.isabs(rel) else os.path.join(root, rel)


def render_members() -> dict:
    """Approved registry characters that are not in the Paste 4 cast, as renderer members."""
    out = {}
    from app.cuberton.bible import default_bible

    cast = set(default_bible().cast_ids())
    data = load()
    for mid, m in data["models"].items():
        if m["type"] != "character" or mid in cast:
            continue
        hit = resolve(mid, data=data)
        if not hit or not hit[1].get("approved"):
            continue
        blend = _abs(hit[1]["file"])
        out[mid] = {"id": mid, "uid": mid, "blend": blend, "collection": f"CHAR_{mid}", "rig": f"RIG_{mid}",
                    "faces_dir": os.path.join(os.path.dirname(blend), "faces"), "expression": "neutral",
                    "version": hit[0]}
    return out


def models_in_episode(episode: dict) -> set[str]:
    ids = set()
    for beat in episode.get("beats", []):
        ids.add(beat.get("location"))
        for shot in beat.get("shots", []):
            ids.update(shot.get("cast", []))
            for p in shot.get("props", []):
                ids.add(p if isinstance(p, str) else p.get("id"))
    ids.update((episode.get("models") or {}).keys())
    return {i for i in ids if i}


def check_episode_models(episode: dict) -> dict:
    """Fail when the episode uses an unapproved model, naming its request file."""
    data = load()
    pins = episode.get("models") or {}
    used, problems = {}, []
    for mid in sorted(models_in_episode(episode)):
        hit = resolve(mid, pins.get(mid), data)
        if hit is None:
            continue  # not a registry model (generated extras, built-in props)
        version, entry = hit
        if not entry.get("approved"):
            req = entry.get("request") or f"app/cuberton/requests/{mid}.md"
            problems.append(f"{mid} v{version} is not approved (request: {req}); "
                            f"preview it, then run python -m app.cuberton --approve {mid} {version}")
        used[mid] = version
    if problems:
        raise RegistryError(f"episode {episode.get('episode_no')} uses unapproved models:\n  - " + "\n  - ".join(problems))
    return used


def mark_used(episode_no: int, used: dict):
    data = load()
    for mid in used:
        m = data["models"].get(mid)
        if m is not None and episode_no not in m["used_in"]:
            m["used_in"].append(episode_no)
    save(data)
