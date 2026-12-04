"""TOWN REQUEST: "add or change X" in plain words -> a new, versioned, unapproved model (Paste 13 Step D).

python -m app.cuberton --town-request app/cuberton/requests/<name>.md

    TOWN REQUEST
    Type: add building | change building | add prop | change prop | add character | change character | add set | move something
    Name: diner
    Idea: a retro diner with a giant pie on the roof, red and white
    Where: Market St, across from Town Hall
    Must have: big front windows, a counter visible inside, two booths
    Must not: any text
    Used in episode: later
    Spec: {optional JSON kit spec; when present it wins over the words}

Each request: a plan (requests/<name>.plan.md), a NEW versioned build (never an
overwrite), previews, a style check, and a registry entry with approved: false.
"""

import copy
import json
import os
import re

from loguru import logger

from app.cuberton import assets, kit_specs, registry, settings, style_rules
from app.cuberton.blender_build import LOOK, _run_blender

REQUEST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requests")
FIELDS = ("type", "name", "idea", "where", "must have", "must not", "used in episode", "spec", "change", "kit spec")
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "a": 1, "an": 1}

# The town_wide grid (build_sets_town.build_town_wide): 6x6 blocks of 24 studs, roads 6.
# Cell centre = (b + 3) * 30 - 75. Named spots map plain "Where:" words to a free block.
WHERE_CELLS = [
    (r"town ?hall|market st", (1, 2)),
    (r"bakery|crumb|enzo", (2, 0)),
    (r"barber|vern", (-2, 0)),
    (r"green|pond|park", (1, -2)),
    (r"home|house|opal|willa|jett|narrator", (-2, -1)),
    (r"corner|main st", (2, -1)),
]
DEFAULT_CELL = (2, 2)

# Giant rooftop objects (each a kit_prop part list at unit scale; "diameter" 1).
ROOFTOP_OBJECTS = {
    "pie": [{"name": "tin", "shape": "cylinder", "size": [1.0, 1.0, 0.22], "color": "#C9CDD2"},
            {"name": "crust", "shape": "cylinder", "size": [0.96, 0.96, 0.16], "color": "#E8A65A", "offset": [0, 0, 0.17]},
            {"name": "filling", "shape": "cylinder", "size": [0.7, 0.7, 0.04], "color": "#B23A3A", "offset": [0, 0, 0.26]},
            {"name": "slice_gap", "shape": "wedge", "size": [0.3, 0.45, 0.17], "color": "#B23A3A", "offset": [0.2, -0.2, 0.17]}],
    "donut": [{"name": "dough", "shape": "cylinder", "size": [1.0, 1.0, 0.3], "color": "#E8A65A"},
              {"name": "icing", "shape": "cylinder", "size": [0.94, 0.94, 0.08], "color": "#FFD3E0", "offset": [0, 0, 0.18]},
              {"name": "hole", "shape": "cylinder", "size": [0.34, 0.34, 0.1], "color": "#26282E", "offset": [0, 0, 0.21]}],
    "cup": [{"name": "cup", "shape": "cylinder", "size": [0.7, 0.7, 0.8], "color": "#FFFFFF"},
            {"name": "coffee", "shape": "cylinder", "size": [0.6, 0.6, 0.05], "color": "#5C3A21", "offset": [0, 0, 0.38]},
            {"name": "handle", "shape": "box", "size": [0.12, 0.3, 0.4], "color": "#FFFFFF", "offset": [0.42, 0, 0.05]}],
    "burger": [{"name": "bun_bottom", "shape": "cylinder", "size": [1.0, 1.0, 0.2], "color": "#E8C27A"},
               {"name": "patty", "shape": "cylinder", "size": [1.04, 1.04, 0.16], "color": "#5C3A21", "offset": [0, 0, 0.18]},
               {"name": "lettuce", "shape": "cylinder", "size": [1.08, 1.08, 0.05], "color": "#3FA34D", "offset": [0, 0, 0.28]},
               {"name": "bun_top", "shape": "sphere", "size": [1.0, 1.0, 0.45], "color": "#E8C27A", "offset": [0, 0, 0.38]}],
    "ball": [{"name": "ball", "shape": "sphere", "size": [1.0, 1.0, 1.0], "color": "#E8433F", "offset": [0, 0, 0.5]}],
    "clock": [{"name": "face", "shape": "cylinder", "size": [1.0, 1.0, 0.15], "color": "#FAFAF7", "rotation": [90, 0, 0], "offset": [0, 0, 0.5]},
              {"name": "hand", "shape": "box", "size": [0.06, 0.05, 0.35], "color": "#111111", "offset": [0, -0.09, 0.62]}],
    "cake": [{"name": "tier1", "shape": "cylinder", "size": [1.0, 1.0, 0.35], "color": "#FFD3E0"},
             {"name": "tier2", "shape": "cylinder", "size": [0.65, 0.65, 0.3], "color": "#FFF1C1", "offset": [0, 0, 0.32]},
             {"name": "cherry", "shape": "sphere", "size": [0.16, 0.16, 0.16], "color": "#E8433F", "offset": [0, 0, 0.55]}],
    "ice_cream": [{"name": "cone", "shape": "cylinder", "size": [0.5, 0.5, 0.7], "color": "#E8C27A"},
                  {"name": "scoop", "shape": "sphere", "size": [0.65, 0.65, 0.6], "color": "#FFD3E0", "offset": [0, 0, 0.6]}],
    "hat": [{"name": "brim", "shape": "cylinder", "size": [1.0, 1.0, 0.06], "color": "#26282E"},
            {"name": "crown", "shape": "cylinder", "size": [0.6, 0.6, 0.6], "color": "#26282E", "offset": [0, 0, 0.3]}],
    "fish": [{"name": "body", "shape": "box", "size": [1.0, 0.3, 0.45], "color": "#F5C542", "offset": [0, 0, 0.3]},
             {"name": "tail", "shape": "wedge", "size": [0.4, 0.3, 0.45], "color": "#FF8C1A", "offset": [0.6, 0, 0.3]}],
    "shoe": [{"name": "sole", "shape": "box", "size": [1.0, 0.4, 0.12], "color": "#FFFFFF"},
             {"name": "upper", "shape": "box", "size": [0.7, 0.38, 0.35], "color": "#E8433F", "offset": [0.12, 0, 0.22]}],
    "tooth": [{"name": "tooth", "shape": "box", "size": [0.7, 0.45, 0.8], "color": "#FFFFFF", "offset": [0, 0, 0.4]}],
}


class RequestError(ValueError):
    pass


# ---------------------------------------------------------------- parsing

def parse(text: str) -> dict:
    if "TOWN REQUEST" not in text.upper():
        raise RequestError("not a TOWN REQUEST (first line must say TOWN REQUEST)")
    req, key = {}, None
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z ]+?)\s*:\s*(.*)$", line)
        if m and m.group(1).strip().lower() in FIELDS:
            key = m.group(1).strip().lower()
            req[key] = m.group(2).strip()
        elif key and line.strip() and not line.strip().upper().startswith("TOWN REQUEST"):
            req[key] += "\n" + line.strip()
    for k in ("type", "name"):
        if not req.get(k):
            raise RequestError(f"request is missing '{k.title()}:'")
    req["name"] = re.sub(r"[^a-z0-9_]+", "_", req["name"].lower()).strip("_")
    req["type"] = req["type"].lower().strip()
    for k in ("must have", "must not"):
        req[k] = [x.strip() for x in re.split(r",|;|\n", req.get(k, "")) if x.strip()]
    if req.get("kit spec"):  # the episode prompts' flow-style spec: {id: x, parts: [{shape: box, ...}]}
        try:
            import yaml

            ks = yaml.safe_load(req["kit spec"])
            req["kit spec"] = ks if isinstance(ks, dict) else None
        except Exception as e:  # noqa: BLE001 - a bad Kit spec falls back to the words, never a crash
            logger.warning(f"{req['name']}: Kit spec not readable ({e}); using the words")
            req["kit spec"] = None
    if req.get("spec"):
        try:
            req["spec"] = json.loads(req["spec"])
        except json.JSONDecodeError as e:
            raise RequestError(f"Spec: is not valid JSON: {e}") from e
    return req


def _colors_in(text: str) -> list[str]:
    found = []
    words = re.findall(r"[a-z_]+", text.lower())
    pal = kit_specs.palette()
    for w in words:
        hexc = None
        if w in pal:
            hexc = pal[w]
        else:
            c = kit_specs.color(w, "")
            hexc = c or None
        if hexc and hexc.upper() not in found:
            found.append(hexc.upper())
    return found


def _light(hexc: str) -> bool:
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) > 200


def _count(phrase: str, noun: str, default: int = 1) -> int:
    m = re.search(rf"(\d+|one|two|three|four|five|a|an)\s+(?:\w+\s+)?{noun}", phrase.lower())
    if not m:
        return default
    v = m.group(1)
    return int(v) if v.isdigit() else NUMBERS.get(v, default)


def building_spec(req: dict) -> dict:
    """Plain words -> kit_building spec. A Spec: JSON wins."""
    if isinstance(req.get("spec"), dict):
        return dict(req["spec"], id=req["name"])
    idea = req.get("idea", "")
    have = " ".join(req["must have"]).lower()
    words = (idea + " " + have).lower()
    colors = _colors_in(idea)
    lights = [c for c in colors if _light(c)]
    darks = [c for c in colors if not _light(c)]
    wall = (lights or ["#FFF1C1"])[0]
    trim = (darks or colors[1:] or ["#C4473A"])[0]
    storeys = 2 if re.search(r"two[- ]stor|2[- ]stor|tall", words) else (3 if re.search(r"three[- ]stor|tower", words) else 1)
    w = 18 if re.search(r"diner|restaurant|store|shop|market|cafe", words) else 14
    spec = {"id": req["name"], "footprint": [w, 12], "storeys": storeys, "wall": wall, "trim": trim,
            "roof": "gable" if "gable" in words else ("hip" if "hip roof" in words else "flat"), "roof_color": trim,
            "door": "shop" if re.search(r"inside|counter|shop|diner|store|cafe", words) else "plain",
            "windows": "round_top" if "round" in words else ("tall" if "tall window" in words else "square"),
            "awning": trim if re.search(r"awning|diner|cafe|shop|retro", words) else None,
            "stripes": bool(re.search(r"stripe|retro|diner", words)),
            "sign": bool(re.search(r"sign", words)) and "no sign" not in words,
            "sign_color": "#FFFFFF", "interior": []}
    if re.search(r"big (front )?windows|large windows|wide windows", words):
        spec["window_size"] = [4.6, 3.2]
        spec["window_xs"] = [-w * 0.3, w * 0.3]
        spec["windows"] = "square"
    for obj, parts in ROOFTOP_OBJECTS.items():
        if re.search(rf"\b{obj.replace('_', ' ')}s?\b", words):
            if re.search(rf"(giant|big|huge|on the roof|rooftop)[^.,]*{obj}|{obj}[^.,]*(on the roof|on top)", words):
                spec["rooftop_object"] = obj
                spec["rooftop_scale"] = round(w * 0.55, 2)
                break
    if "counter" in words:
        spec["interior"].append({"kind": "counter", "loc": [0, 2.5, 0], "args": [w * 0.5]})
        spec["open_door"] = True
    nb = _count(have, "booths?", 0) if "booth" in have else (2 if "booth" in words else 0)
    for i in range(nb):
        spec["interior"].append({"kind": "booth", "n": i, "loc": [(-1) ** i * (w * 0.3), -2.5, 0], "args": [trim]})
    if any("text" in m.lower() for m in req["must not"]):
        spec["no_text"] = True
    return spec


def expand_building(spec: dict) -> dict:
    """Spec -> what kit_building takes (rooftop object -> rooftop_prop parts)."""
    out = copy.deepcopy(spec)
    obj = out.pop("rooftop_object", None)
    scale = float(out.pop("rooftop_scale", 6.0))
    if obj:
        parts = []
        for p in ROOFTOP_OBJECTS[obj]:
            q = dict(p)
            q["size"] = [v * scale for v in p["size"]]
            q["offset"] = [v * scale for v in p.get("offset", (0, 0, 0))]
            q["offset"][2] += q["size"][2] / 2 if p["shape"] != "sphere" else 0
            parts.append(q)
        out["rooftop_prop"] = {"parts": parts}
    out.pop("no_text", None)
    return out


def apply_change(spec: dict, text: str) -> tuple[dict, list[str]]:
    """'make the pie bigger and add a blank sign board' -> edited copy + what changed."""
    s, notes = copy.deepcopy(spec), []
    t = text.lower()
    for obj in ROOFTOP_OBJECTS:
        if obj.replace("_", " ") in t and spec.get("rooftop_object") == obj:
            if re.search(r"bigger|larger|huge|giant", t):
                s["rooftop_scale"] = round(spec.get("rooftop_scale", 6.0) * 1.4, 2)
                notes.append(f"{obj} scale {spec.get('rooftop_scale')} -> {s['rooftop_scale']}")
            if re.search(r"smaller|tiny", t):
                s["rooftop_scale"] = round(spec.get("rooftop_scale", 6.0) * 0.7, 2)
                notes.append(f"{obj} scale {spec.get('rooftop_scale')} -> {s['rooftop_scale']}")
    if re.search(r"add (a )?(blank )?sign", t):
        s["sign"] = True
        notes.append("blank sign board added")
    if re.search(r"remove (the )?sign|no sign", t):
        s["sign"] = False
        notes.append("sign board removed")
    if re.search(r"add (a |another )?(storey|story|floor)|taller", t):
        s["storeys"] = spec.get("storeys", 1) + 1
        notes.append(f"storeys {spec.get('storeys', 1)} -> {s['storeys']}")
    if re.search(r"awning", t) and "remove" not in t:
        s["awning"] = s.get("awning") or s.get("trim", "#E8433F")
        notes.append("awning on")
    m = re.search(r"(?:paint|make) (?:it|the walls?) (\w+)", t)
    if m:
        c = kit_specs.color(m.group(1), "")
        if c:
            s["wall"] = c
            notes.append(f"wall -> {c}")
    for obj in ROOFTOP_OBJECTS:
        if re.search(rf"(put|add) a (giant |big )?{obj.replace('_', ' ')}", t):
            s["rooftop_object"] = obj
            s["rooftop_scale"] = round(s["footprint"][0] * 0.55, 2)
            notes.append(f"rooftop {obj}")
    if not notes:
        raise RequestError(f"could not turn the change into an edit: {text!r}. Add a 'Spec:' JSON line instead.")
    return s, notes


ENVELOPE = {"shape": "box", "size": [0.8, 0.5, 0.03], "color": "#FFFFFF"}


def _part_from_kit(part: dict, i: int) -> list[dict]:
    """One Kit spec part -> builder parts (colors resolved, counts expanded)."""
    import math
    import random

    col = kit_specs.color(part.get("color"), "#FFFFFF")
    size = [float(x) for x in (part.get("size") or [0.5, 0.5, 0.5])]
    off = [float(x) for x in (part.get("offset") or [0, 0, 0])]
    base = {"name": part.get("name", f"p{i}"), "shape": part.get("shape", "box"), "size": size, "color": col,
            "offset": off}
    if part.get("ref") == "envelope":  # a heap of envelopes: a cone of flat boxes, never 400 objects
        rnd = random.Random(7)
        n = min(int(part.get("count", 40)), 60)
        h = float(part.get("height", 2.0))
        out = []
        for k in range(n):
            lvl = k / n
            r = (1 - lvl) * h * 0.6
            a = rnd.uniform(0, 2 * math.pi)
            out.append(dict(ENVELOPE, name=f"env{k}", offset=[r * math.cos(a), r * math.sin(a), lvl * h],
                            rotation=[rnd.uniform(-25, 25), rnd.uniform(-25, 25), rnd.uniform(0, 180)]))
        return out
    if part.get("decal"):  # a simple blocky face picture made of boxes (no text, no image file)
        w = float((part.get("size") or [1.2, 1.2])[0])
        return [{"name": "face", "shape": "box", "size": [w * 0.7, 0.04, w * 0.7], "color": "#F2C9A0",
                 "offset": [0, -0.05, 0]},
                {"name": "hair", "shape": "box", "size": [w * 0.75, 0.05, w * 0.2], "color": "#5C3A21",
                 "offset": [0, -0.06, w * 0.33]},
                {"name": "eye_l", "shape": "box", "size": [0.1, 0.05, 0.16], "color": "#26282E",
                 "offset": [-w * 0.15, -0.08, w * 0.07]},
                {"name": "eye_r", "shape": "box", "size": [0.1, 0.05, 0.16], "color": "#26282E",
                 "offset": [w * 0.15, -0.08, w * 0.07]},
                {"name": "smile", "shape": "box", "size": [w * 0.3, 0.05, 0.06], "color": "#26282E",
                 "offset": [0, -0.08, -w * 0.15]}]
    if base["shape"] == "cylinder" and len(size) == 3 and abs(size[0] - size[2]) < 1e-6:
        base["size"] = [size[0], size[0], size[1]]  # prompts write [width, height, width]
    if base["shape"] == "box" and len(size) == 3 and size[1] > size[2] * 10 and part.get("held") is None:
        base["size"] = [size[0], size[2], size[1]]  # a flat board written [w, h, thin] stands up
    n = int(part.get("count", 1))
    if n > 1 and part.get("around"):
        out = []
        for k in range(n):
            a = 2 * math.pi * k / n
            out.append(dict(base, name=f"{base['name']}_{k}", offset=[0.3 * math.cos(a), 0.3 * math.sin(a), 0]))
        return out
    return [base]


def kit_spec_prop(req: dict) -> dict:
    ks = req["kit spec"]
    parts = []
    for i, p in enumerate(ks.get("parts") or []):
        if isinstance(p, dict):
            parts.extend(_part_from_kit(p, i))
    if not parts:
        raise RequestError(f"{req['name']}: Kit spec has no parts")
    return {"id": req["name"], "parts": parts, "held": bool(ks.get("held", True)), "grip_offset": [0, 0, 0]}


def prop_spec(req: dict) -> dict:
    if isinstance(req.get("spec"), dict):
        return dict(req["spec"], id=req["name"])
    if isinstance(req.get("kit spec"), dict):
        return kit_spec_prop(req)
    idea = (req.get("idea", "") + " " + " ".join(req["must have"])).lower()
    for obj, parts in ROOFTOP_OBJECTS.items():
        if obj.replace("_", " ") in idea:
            return {"id": req["name"], "parts": [dict(p) for p in parts], "held": True, "grip_offset": [0, 0, 0]}
    colors = _colors_in(idea) or ["#8B5A3C"]
    return {"id": req["name"], "parts": [{"name": "body", "shape": "box", "size": [0.6, 0.4, 0.6], "color": colors[0]}],
            "held": True, "grip_offset": [0, 0, 0]}


def where_cell(where: str) -> tuple[int, int]:
    for pat, cell in WHERE_CELLS:
        if re.search(pat, (where or "").lower()):
            return cell
    return DEFAULT_CELL


def cell_center(cell: tuple[int, int]) -> tuple[float, float]:
    return ((cell[0] + 3) * 30 - 75.0, (cell[1] + 3) * 30 - 75.0)


# ---------------------------------------------------------------- building

def model_dir(kind: str, model_id: str, version: int) -> str:
    return os.path.join(assets.assets_root(), "kit", kind, model_id, f"v{version}")


def _job(job: dict, label: str) -> dict:
    os.makedirs(job["out_dir"], exist_ok=True)
    job["result_json"] = os.path.join(job["out_dir"], "build_result.json")
    job["look"] = LOOK
    jf = os.path.join(job["out_dir"], "job.json")
    with open(jf, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    _run_blender("kit_build.py", ["--job", jf], label)
    with open(job["result_json"], encoding="utf-8") as f:
        return json.load(f)


def plan_markdown(req: dict, spec: dict, version: int, kind: str, notes: list[str] | None = None,
                  cell=None) -> str:
    lines = [f"# Plan: {req['type']} {req['name']} (v{version})", "", f"Idea: {req.get('idea', '')}", ""]
    if notes:
        lines += ["## Changes from the previous version", ""] + [f"- {n}" for n in notes] + [""]
    lines += ["## Spec", "", "```json", json.dumps(spec, indent=2), "```", ""]
    if kind == "building":
        w, d = spec["footprint"]
        lines += ["## Plain English", "",
                  f"- {spec['storeys']} storey(s), {w} x {d} studs, {spec['storeys'] * 9:.0f} studs tall plus the roof.",
                  f"- Walls {spec['wall']}, trim/roof {spec['trim']}; roof {spec['roof']}; door {spec['door']}.",
                  f"- Windows {spec.get('windows')} {spec.get('window_size', '')}; awning {spec.get('awning')}; "
                  f"sign board {'yes (blank)' if spec.get('sign') else 'no'}.",
                  f"- Rooftop: {spec.get('rooftop_object') or 'none'} at {spec.get('rooftop_scale', '-')} studs across.",
                  f"- Inside: {', '.join(i['kind'] for i in spec.get('interior', [])) or 'nothing'}.",
                  f"- Where: {req.get('where', '-')} -> town_wide block {cell}."]
    lines += ["", f"Must have: {', '.join(req['must have']) or '-'}", f"Must not: {', '.join(req['must not']) or '-'}",
              f"Used in episode: {req.get('used in episode', 'later')}", "",
              f"Approve with: python -m app.cuberton --approve {req['name']} {version}"]
    return "\n".join(lines) + "\n"


def run_request(req: dict, request_file: str | None = None) -> dict:
    kind_word = req["type"].split()[-1]
    verb = req["type"].split()[0]
    kind = {"building": "building", "prop": "prop", "character": "character", "set": "set", "something": "set"}.get(kind_word)
    if kind is None:
        raise RequestError(f"unknown request type {req['type']!r}")
    if kind == "character":
        from app.cuberton import characters

        return characters.run_request(req, request_file)
    if kind == "set" or verb == "move":
        raise RequestError("'add set' and 'move something' need a set builder in blender/build_sets_town.py; "
                           "write the set with the kit there (see STYLE.md), then register it")
    data = registry.load()
    notes, prev = None, None
    if verb == "change" or (req.get("change") and registry.latest_version(req["name"], data)):
        # A 'Change:' line on an existing model edits its latest version, whatever the Type says.
        prev_v = registry.latest_version(req["name"], data)
        if not prev_v:
            raise RequestError(f"nothing to change: {req['name']} is not in the registry")
        prev = data["models"][req["name"]]["versions"][str(prev_v)]
        spec, notes = apply_change(prev["spec"], req.get("change") or req.get("idea", ""))
    else:
        spec = building_spec(req) if kind == "building" else prop_spec(req)
    version = registry.next_version(req["name"], data)
    out_dir = model_dir(kind, req["name"], version)
    blend = os.path.join(out_dir, f"{req['name']}_v{version}.blend")
    if os.path.exists(blend):
        raise RequestError(f"{blend} already exists (write-once)")
    cell = None
    if kind == "building":
        cell = where_cell(req.get("where", ""))
        job = {"mode": "building", "spec": expand_building(spec), "out_blend": blend, "out_dir": out_dir,
               "town_wide_blend": assets.set_blend("town_wide"), "cell_center": cell_center(cell)}
    else:
        job = {"mode": "prop", "spec": spec, "out_blend": blend, "out_dir": out_dir}
    os.makedirs(REQUEST_DIR, exist_ok=True)
    plan = os.path.join(REQUEST_DIR, f"{req['name']}.plan.md" if version == 1 else f"{req['name']}.v{version}.plan.md")
    with open(plan, "w", encoding="utf-8") as f:
        f.write(plan_markdown(req, spec, version, kind, notes, cell))
    result = _job(job, f"{req['type']} {req['name']} v{version}")
    rep = style_rules.check(blend)
    if spec.get("no_text") and any("text object" in e for e in rep["errors"]):
        rep["passed"] = False
    registry.register(req["name"], kind, version, blend, spec, approved=False,
                      request=os.path.relpath(request_file, settings.resolve_path(".")) if request_file else plan)
    out = {"id": req["name"], "version": version, "blend": blend, "plan": plan, "previews": result["files"][1:],
           "style": rep, "notes": notes, "checksum": registry.checksum(blend)}
    if prev:
        out["previous_checksum_now"] = registry.checksum(registry._abs(prev["file"]))
        out["previous_checksum_registered"] = prev["checksum"]
    logger.info(f"{req['name']} v{version}: {blend}; style {'PASS' if rep['passed'] else 'FAIL'}; "
                f"approve with --approve {req['name']} {version}")
    return out


def run_file(path: str) -> dict:
    path = settings.resolve_path(path)
    with open(path, encoding="utf-8") as f:
        req = parse(f.read())
    out = run_request(req, path)
    print(json.dumps({k: v for k, v in out.items() if k != "style"}, indent=1))
    print(style_rules.summary(out["style"]))
    return out
