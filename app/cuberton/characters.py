"""Character creator (Paste 15): a NEW CHARACTER block in plain words -> a Cuberton R6 townsperson.

python -m app.cuberton --new-character app/cuberton/requests/<id>.md

    NEW CHARACTER
    Name: Mo
    Id: mo
    Looks: a nervous mail carrier, blue cap, blue shirt, shorts, a huge mailbag
    Signature item: the huge mailbag
    Personality: nervous, always early
    Lives or works: the post office near Town Hall
    Recurring: yes
    First episode: later
    Change: (for a change: "make the mailbag even bigger")

Each one: plan (requests/<id>.plan.md), a NEW versioned build (kit/characters/<id>/v<N>/), previews
(turnaround, line-up with three cast members, ACT_idle / walk_cycle / point / hold_item frames, faces),
style + readability checks, a pending bible entry, and a registry entry with approved: false.
New characters never speak; the narrator is the only voice.
"""

import copy
import json
import math
import os
import re
import shutil
import tempfile

from loguru import logger

from app.cuberton import assets, faces, kit_specs, registry, settings, style_rules
from app.cuberton.blender_build import BUILD_SPEC, LOOK, R6, _run_blender

FIELDS = ("name", "id", "looks", "signature item", "personality", "lives or works", "recurring", "first episode",
          "change", "spec")
READABLE_DE = 20.0  # signature color vs every cast main color (CIE76)
# Distinct colors to pick from when the Looks give none (far from the cast's main colors).
FALLBACK_COLORS = ("#FF8C1A", "#2F6F8F", "#3FA34D", "#C9B6F2", "#F5C542", "#E85D75", "#8B5A3C", "#B5D8FF")
ACTS = ("idle", "walk_cycle", "point", "hold_item")
FACE_PREVIEWS = ("happy", "surprised", "deadpan")


class CharacterError(ValueError):
    pass


# ---------------------------------------------------------------- color science (no Blender needed)

def lab(hexc: str) -> tuple[float, float, float]:
    h = hexc.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a: str, b: str) -> float:
    return math.dist(lab(a), lab(b))


def cast_main_colors() -> dict:
    return {cid: s["colors"]["torso"].upper() for cid, s in BUILD_SPEC.items() if s.get("colors", {}).get("torso")}


def readability(sig: str, silhouette: set) -> dict:
    mains = cast_main_colors()
    des = {cid: round(delta_e(sig, c), 1) for cid, c in mains.items()}
    closest = min(des, key=des.get)
    cast_sil = {}
    for cid, s in BUILD_SPEC.items():
        names = {p["name"] for p in s.get("parts", [])} | ({s["prop"]["type"]} if s.get("prop") else set())
        cast_sil[cid] = names
    same_sil = [cid for cid, names in cast_sil.items() if silhouette and silhouette <= names]
    return {"signature_color": sig, "closest_cast": closest, "delta_e": des[closest], "all": des,
            "color_ok": des[closest] >= READABLE_DE, "silhouette": sorted(silhouette),
            "silhouette_ok": bool(silhouette) and not same_sil, "same_silhouette_as": same_sil}


# ---------------------------------------------------------------- parsing and design

def parse(text: str) -> dict:
    if "NEW CHARACTER" not in text.upper():
        raise CharacterError("not a NEW CHARACTER block (first line must say NEW CHARACTER)")
    req, key = {}, None
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z ]+?)\s*:\s*(.*)$", line)
        if m and m.group(1).strip().lower() in FIELDS:
            key = m.group(1).strip().lower()
            req[key] = m.group(2).strip()
        elif key and line.strip() and "NEW CHARACTER" not in line.upper() and not line.strip().startswith("("):
            req[key] += " " + line.strip()
    if not req.get("name") and not req.get("id"):
        raise CharacterError("a NEW CHARACTER needs a Name:")
    cid = req.get("id") or re.sub(r"^(the|chef|mr|mrs|ms|dr)\s+", "", req["name"].lower())
    req["id"] = re.sub(r"[^a-z0-9_]+", "_", cid.lower()).strip("_")
    req["name"] = req.get("name") or req["id"].title()
    req["recurring"] = (req.get("recurring", "yes").lower().startswith("y"))
    if req.get("spec"):
        req["spec"] = json.loads(req["spec"])
    return req


def design(req: dict) -> tuple[dict, list[str]]:
    """Looks -> a kit_character short spec, picking the signature color and item. Returns (spec, notes)."""
    if isinstance(req.get("spec"), dict):
        spec = dict(req["spec"], id=req["id"], name=req["name"])
        if spec.get("kind") != "creature":  # fill the R6 slots the plan and kit expect
            for k, v in (("hat", "none"), ("face_extras", []), ("torso", "tshirt"), ("legs", "pants"),
                         ("accessories", []), ("shirt", "#3B6FD8"), ("pants", "#33333A"), ("big", 1.0)):
                spec.setdefault(k, v)
        spec.setdefault("signature_item", spec.get("held") or (spec.get("accessories") or [None])[0])
        return spec, ["spec given directly"]
    looks = req.get("looks", "")
    w = kit_specs.parts_from_words(looks + " " + req.get("signature item", ""))
    notes = []
    named_original = re.search(r"\b(mario|sonic|pikachu|spongebob|minecraft|fortnite|roblox noob|batman|spider)", looks, re.I)
    if named_original:
        notes.append(f"'{named_original.group(1)}' is another creator's character: building a generic version instead")
    colors = w["colors"]
    shirt = colors.get("shirt") or colors.get(w["torso"] or "") or None
    if not shirt:
        mains = cast_main_colors()
        shirt = max(FALLBACK_COLORS, key=lambda c: min(delta_e(c, m) for m in mains.values()))
        notes.append(f"no shirt color in the Looks: picked {shirt}, the palette color farthest from the cast")
    hat = w["hat"] or "none"
    spec = {
        "id": req["id"], "name": req["name"], "shirt": shirt, "skin": colors.get("skin") or "#E8B08A",
        "pants": colors.get("shorts") or colors.get("pants") or colors.get("skirt") or "#33333A",
        "hat": hat, "hat_color": colors.get(hat) or shirt,
        "hair": w["hair"], "hair_color": "#FFFFFF" if re.search(r"white (hair|beard)", looks, re.I) else
        ("#9AA0A6" if re.search(r"grey|gray", looks, re.I) and "hair" in looks else "#5C3A21"),
        "face_extras": w["face"], "face_color": "#FFFFFF" if re.search(r"white (beard|moustache)", looks, re.I) else None,
        "torso": w["torso"] or "tshirt", "torso_color": colors.get(w["torso"] or "") or None,
        "legs": w["legs"] or "pants", "accessories": w["accessory"], "accessory_color": "#8B5A3C",
        "held": w["held"], "big": w["big"], "trim": colors.get("trim"), "height": w.get("height") or 1.0, "face": "flat" if re.search(r"nervous|grumpy|serious|deadpan", looks + req.get("personality", ""), re.I) else "smile",
    }
    if w["legs"] == "waders":
        spec["pants"] = colors.get("waders") or colors.get("pants") or "#3FA34D"
    if "mailbag" in w["accessory"]:
        spec["accessory_color"] = "#8B5A3C"
    if any(x in w["face"] for x in ("moustache", "beard_block", "long_beard")):
        spec["face_color"] = spec["face_color"] or ("#FFFFFF" if "white" in looks.lower() else "#5C3A21")
    if spec["torso"] in ("apron", "lab_coat") and not colors.get("shirt"):
        spec["torso_color"] = colors.get(spec["torso"]) or "#FFFFFF"
    # Signature color: the shirt (or the robe/outfit), unless it reads too close to the cast.
    spec["signature_color"] = (spec["torso_color"] if spec["torso"] in ("robe", "dress", "apron", "lab_coat")
                               and spec["torso_color"] else shirt)
    # Signature item: the named one, else the biggest accessory, held item or hat.
    item = req.get("signature item") or ""
    sig_item = next((p for p in (w["held"], *w["accessory"], hat if hat != "none" else None) if p and
                     (not item or p.split("_")[0] in item.lower() or item.lower() in p)), None)
    sig_item = sig_item or w["held"] or (w["accessory"][0] if w["accessory"] else None) or (hat if hat != "none" else None)
    spec["signature_item"] = sig_item
    if spec["signature_color"] and spec["signature_color"].upper() in ("#9AA0A6",) and hat == "beanie":
        raise CharacterError("all grey with a grey beanie is the narrator's look; pick another color or hat")
    return spec, notes


def silhouette_of(spec: dict) -> set:
    built = kit_specs.kit_any(spec)
    big = {p["name"] for p in built["parts"]} | ({"creature"} if spec.get("kind") == "creature" else set())
    return {n for n in big if not n.startswith(("hair", "spike", "blush", "freckle"))}


# ---------------------------------------------------------------- build

def model_root(cid: str, version: int) -> str:
    return os.path.join(assets.assets_root(), "kit", "characters", cid, f"v{version}")


def _blender_job(job: dict, out_dir: str, label: str) -> dict:
    job["look"] = LOOK
    job["out_dir"] = out_dir
    job["result_json"] = os.path.join(out_dir, f"result_{job['mode']}.json")
    jf = os.path.join(out_dir, f"job_{job['mode']}.json")
    with open(jf, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    _run_blender("kit_build.py", ["--job", jf], label)
    with open(job["result_json"], encoding="utf-8") as f:
        return json.load(f)


def build(spec: dict, version: int) -> dict:
    """Build CHR_<id>_v<N> with kit_character. Never touches an existing version."""
    cid = spec["id"]
    root = model_root(cid, version)
    char_dir = os.path.join(root, "masters", cid)
    blend = os.path.join(char_dir, f"{cid}.blend")
    if os.path.exists(blend):
        raise CharacterError(f"{blend} already exists (write-once; a change is a new version)")
    os.makedirs(char_dir, exist_ok=True)
    built = kit_specs.kit_any(spec)
    faces.render_face_set(char_dir, built["mouth"])
    faces.render_swap_set(char_dir, built["mouth"])
    build_spec = {"r6": R6, "look": LOOK, "characters": [built], "locations": []}
    spec_file = os.path.join(root, "build_spec.json")
    with open(spec_file, "w", encoding="utf-8") as f:
        json.dump(build_spec, f, ensure_ascii=False, indent=1)
    with tempfile.TemporaryDirectory(prefix="cuberton_chr_") as frags:
        _run_blender("build_cast.py", ["--spec", spec_file, "--out", root, "--only", cid, "--fragments", frags],
                     f"new character {cid} v{version}")
    previews = [os.path.join(char_dir, f"{v}.png") for v in ("front", "side", "back", "face")]
    acts = [] if spec.get("kind") == "creature" else _blender_job({"mode": "act", "blend": blend, "collection": f"CHAR_{cid}", "rig": f"RIG_{cid}",
                         "acts": list(ACTS)}, char_dir, f"{cid} action frames")["files"]
    cast_pick = _lineup_cast(spec)
    members = [{"blend": blend, "collection": f"CHAR_{cid}"}] + [
        {"blend": assets.char_blend(c), "collection": f"CHAR_{c}"} for c in cast_pick]
    line = _blender_job({"mode": "lineup", "members": members}, char_dir, f"{cid} line-up")["files"]
    face_prev = []
    for e in FACE_PREVIEWS:
        src = os.path.join(char_dir, "faces", f"swap_{e}.png")
        dst = os.path.join(char_dir, f"face_{e}.png")
        if os.path.isfile(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)
        face_prev.append(dst)
    return {"blend": blend, "built_spec": built, "previews": previews + line + acts + face_prev, "lineup_with": cast_pick}


def _lineup_cast(spec: dict) -> list[str]:
    """The three cast members closest in color: the hardest comparison."""
    mains = cast_main_colors()
    have = [c for c in mains if os.path.isfile(assets.char_blend(c)) and c != "dog"]
    return sorted(have, key=lambda c: delta_e(spec["signature_color"], mains[c]))[:3]


def plan_markdown(req: dict, spec: dict, notes: list[str], read: dict, version: int) -> str:
    built = kit_specs.kit_any(spec)
    if spec.get("kind") == "creature":
        b = spec.get("body", {})
        part_lines = [f"- Creature mold (Dice's dog rig): scale {b.get('scale', 1.0)}, body {spec.get('body_color')}, "
                      f"ears {b.get('ears', 'block')}, tail {b.get('tail', 'block')}, paws {b.get('paws') or 'body color'}",
                      f"- Extras: {', '.join(e['name'] for e in spec.get('extras', [])) or 'none'}; mouth: {built['mouth']}", ""]
    else:
        part_lines = [
            f"- Hat: {spec['hat']}; hair: {spec.get('hair') or 'auto'}; face extras: {', '.join(spec['face_extras']) or 'none'}",
            f"- Torso: {spec['torso']} ({spec.get('torso_color') or spec['shirt']}); shirt {spec['shirt']}; legs: {spec['legs']} ({spec['pants']})",
            f"- Accessories: {', '.join(spec['accessories']) or 'none'}" + (f" (x{spec['big']} size)" if spec.get('big', 1) != 1 else ""),
            f"- Held: {spec.get('held') or 'none'}; mouth: {built['mouth']}", ""]
    return "\n".join([
        f"# Plan: {req['name']} ({req['id']} v{version})", "",
        f"Looks: {req.get('looks', '')}", f"Personality (for writing only, never on screen): {req.get('personality', '-')}",
        f"Lives or works: {req.get('lives or works', '-')}", f"Recurring: {'yes' if req['recurring'] else 'one-off'}",
        f"First episode: {req.get('first episode', 'later')}", "",
        "## Parts", ""] + part_lines + [
        "## Why it reads apart from the cast", "",
        f"- Signature color {read['signature_color']}: ΔE {read['delta_e']} from the closest cast member "
        f"({read['closest_cast']}); needs {READABLE_DE}+ -> {'OK' if read['color_ok'] else 'TOO CLOSE'}",
        f"- Signature item: {spec.get('signature_item')}; silhouette parts {', '.join(read['silhouette'])} -> "
        f"{'unique' if read['silhouette_ok'] else 'shared with ' + ', '.join(read['same_silhouette_as'])}", "",
        "## Notes", ""] + [f"- {n}" for n in notes or ["none"]] + [
        "", "## Spec", "", "```json", json.dumps(spec, indent=2), "```", "",
        f"Approve with: python -m app.cuberton --approve {req['id']} {version}", ""])


def add_pending_bible_entry(req: dict, spec: dict, version: int):
    path = settings.resolve_path(settings.town_bible_file())
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    pend = [p for p in data.get("pending_characters", []) if not (p["id"] == req["id"] and p["version"] == version)]
    pend.append({"id": req["id"], "name": req["name"], "personality": req.get("personality", ""),
                 "home": req.get("lives or works", ""), "signature_color": spec["signature_color"],
                 "signature_item": spec.get("signature_item"), "recurring": req["recurring"],
                 "first_episode": req.get("first episode", "later"), "version": version, "approved": False,
                 "never_speaks": True})
    data["pending_characters"] = pend
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def apply_change(spec: dict, text: str) -> tuple[dict, list[str]]:
    s, notes = copy.deepcopy(spec), []
    t = text.lower()
    for acc in list(s.get("accessories", [])) + ([s.get("held")] if s.get("held") else []):
        if acc and acc.split("_")[0] in t and re.search(r"bigger|larger|huge|giant", t):
            s["big"] = round(float(s.get("big", 1.0)) * 1.4, 2)
            notes.append(f"{acc} size x{spec.get('big', 1.0)} -> x{s['big']}")
    m = re.search(r"(?:make|change) (?:the |his |her |their )?(shirt|hat|pants|robe) (\w+)", t)
    if m:
        c = kit_specs.color(m.group(2), "")
        if c:
            key = {"shirt": "shirt", "hat": "hat_color", "pants": "pants", "robe": "torso_color"}[m.group(1)]
            s[key] = c
            notes.append(f"{m.group(1)} -> {c}")
    m = re.search(r"(?:give (?:him|her|them) |add )(?:a |an )?([a-z ]+)", t)
    if m:
        w = kit_specs.parts_from_words(m.group(1))
        if w["hat"]:
            s["hat"] = w["hat"]
            notes.append(f"hat -> {w['hat']}")
        for a in w["accessory"]:
            s.setdefault("accessories", []).append(a)
            notes.append(f"+ {a}")
        for fx in w["face"]:
            s.setdefault("face_extras", []).append(fx)
            notes.append(f"+ {fx}")
    if not notes:
        raise CharacterError(f"could not turn the change into an edit: {text!r} (add a Spec: line instead)")
    return s, notes


def run(req: dict, request_file: str | None = None) -> dict:
    data = registry.load()
    prev = registry.latest_version(req["id"], data)
    notes = []
    if req.get("change"):
        if not prev:
            raise CharacterError(f"nothing to change: {req['id']} is not in the registry")
        old = data["models"][req["id"]]["versions"][str(prev)]
        if isinstance(req.get("spec"), dict):  # a full Spec: line next to the Change: replaces the spec
            spec, notes = design(req)
            notes = [f"respec: {req['change']}"] + notes
        else:
            spec, notes = apply_change(old["spec"], req["change"])
        old_file, old_sum = registry._abs(old["file"]), old["checksum"]
    else:
        if prev:
            raise CharacterError(f"{req['id']} already exists (v{prev}); use a Change: line for a new version")
        spec, notes = design(req)
        old_file = old_sum = None
    version = (prev or 0) + 1
    read = readability(spec["signature_color"], silhouette_of(spec))
    os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "requests"), exist_ok=True)
    plan = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requests",
                        f"{req['id']}.plan.md" if version == 1 else f"{req['id']}.v{version}.plan.md")
    with open(plan, "w", encoding="utf-8") as f:
        f.write(plan_markdown(req, spec, notes, read, version))
    out = build(spec, version)
    style = style_rules.check(out["blend"], character=True)
    registry.register(req["id"], "character", version, out["blend"], spec, approved=False,
                      request=request_file or plan)
    add_pending_bible_entry(req, spec, version)
    result = {"id": req["id"], "version": version, "blend": out["blend"], "plan": plan, "previews": out["previews"],
              "readability": read, "style_passed": style["passed"], "style": style, "notes": notes,
              "checksum": registry.checksum(out["blend"])}
    if old_file:
        result["previous_checksum_now"] = registry.checksum(old_file)
        result["previous_checksum_registered"] = old_sum
    logger.info(f"{req['id']} v{version}: {out['blend']}; readability ΔE {read['delta_e']} vs {read['closest_cast']}; "
                f"approve with --approve {req['id']} {version}")
    return result


def run_request(town_req: dict, request_file: str | None = None) -> dict:
    """A TOWN REQUEST 'add/change character' routes here."""
    req = {"name": town_req["name"].replace("_", " ").title(), "id": town_req["name"],
           "looks": " ".join([town_req.get("idea", "")] + town_req.get("must have", [])),
           "lives or works": town_req.get("where", ""), "recurring": True,
           "first episode": town_req.get("used in episode", "later")}
    if town_req["type"].startswith("change"):
        req["change"] = town_req.get("change") or town_req.get("idea", "")
    if isinstance(town_req.get("spec"), dict):
        req["spec"] = town_req["spec"]
    return run(req, request_file)


def run_file(path: str) -> list[dict]:
    path = settings.resolve_path(path)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    blocks = [b for b in re.split(r"(?=NEW CHARACTER)", text) if "NEW CHARACTER" in b]
    results = []
    for b in blocks:
        r = run(parse(b), path)
        print(json.dumps({k: v for k, v in r.items() if k != "style"}, indent=1, ensure_ascii=False))
        print(style_rules.summary(r["style"]))
        results.append(r)
    return results


def new_character_stub(name: str, looks: str, episode, out_dir: str | None = None) -> str:
    """Paste 15 Step D: a beat names someone with no block -> write a NEW CHARACTER file to fill in."""
    cid = re.sub(r"[^a-z0-9]+", "_", re.sub(r"^the\s+", "", name.lower())).strip("_")
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "requests")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{cid}.md")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"NEW CHARACTER\nName: {name.strip().title()}\nId: {cid}\nLooks: {looks}\nSignature item:\n"
                    f"Personality:\nLives or works:\nRecurring: yes\nFirst episode: {episode}\n")
    return path


def remodel(ids: list[str] | None = None) -> list[dict]:
    """Dec 4 remodel: rebuild kit characters from their latest spec as a new unapproved version, on the current
    molds (R15 body for people, rounded glossy-eyed pets for creatures). Nothing else in the spec changes."""
    from app.cuberton.bible import default_bible

    data = registry.load()
    cast = set(default_bible().cast_ids())
    out = []
    for cid, m in sorted(data["models"].items()):
        if m["type"] != "character" or cid in cast or (ids and cid not in ids):
            continue
        prev = registry.latest_version(cid, data)
        spec = dict(m["versions"][str(prev)]["spec"])
        if not spec.get("id"):
            continue
        built = build(spec, prev + 1)
        registry.register(cid, "character", prev + 1, built["blend"], spec, approved=False,
                          request=m["versions"][str(prev)].get("request"))
        out.append({"id": cid, "version": prev + 1, "previews": built["previews"]})
        logger.info(f"{cid} v{prev + 1} remodeled; approve with --approve {cid} {prev + 1}")
    return out
