"""One prompt in, finished episode out (Paste 14).

python -m app.cuberton --make app/cuberton/prompts/epNNN.md [--preview] [--from STAGE] [--only-shot N]

1. Parse the EPISODE PROMPT into a schema 2 episode (names -> bible ids, places -> locations and plates,
   shot words -> shot types, 1-4 shots per beat so a cut lands every 0.5-2 s, punch on each gag's landing
   shot, sfx at the named words, props and actions from the "what we see" text).
2. Missing props / places / characters -> TOWN REQUEST files, run them, then STOP for --approve.
3. Run every stage; output/epNNN/ gets the final mp4, covers, caption.txt, contact sheet and report.md.
Rough mode: a prompt with only an idea (no Beat-by-beat) is expanded into a full prompt first and shown.
"""

import json
import os
import re
import shutil
import time

from loguru import logger

from app.cuberton import registry, settings, shot_types
from app.cuberton.bible import default_bible

FIELD_NAMES = ("episode", "title", "part", "continues from / into", "hook line", "story shape", "ending", "pace",
               "chant", "cast", "beat-by-beat", "new props or graphics", "new characters", "new places",
               "lore added", "cover text", "post caption", "idea", "reuse")
SHOT_WORDS = sorted(shot_types.SHOT_TYPES, key=len, reverse=True)
COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
SFX_SYNONYMS = {"door slam": "slam", "slam": "slam", "door": "door", "lock clunk": "click", "clunk": "click",
                "lock": "click", "ticks": "tick", "tick": "tick", "bing": "bing", "poof": "poof", "bonk": "bonk",
                "pop": "pop", "thud": "thud", "whoosh": "whoosh", "stamp": "stamp", "ding": "ding", "bark": "bark",
                "whistle": "whistle", "snip": "snip", "boing": "boing", "sizzle": "sizzle", "bubble": "bubble",
                "deflate": "deflate", "scratch": "scratch", "click": "click", "chime": "chime", "zipper": "zipper",
                "paper flap": "paper", "paper": "paper", "chair creak": "creak", "creak": "creak", "oven hum": "hum",
                "hum": "hum", "sniffle": "sniff", "sniff": "sniff", "paw steps": "steps", "footsteps": "steps",
                "steps": "steps", "wind": "wind", "crowd murmur": "murmur", "murmur": "murmur", "gasp": "gasp",
                "throat clear": "ahem", "clears her throat": "ahem", "ahem": "ahem",
                "rustle": "paper", "page turn": "paper", "rip": "rip", "tear": "rip", "splash": "splash",
                "drip": "drip", "reel": "reel", "crack": "crack", "coin": "coin", "coins": "coin",
                "heartbeat": "heartbeat", "snore": "snore", "jingle": "jingle", "engine": "engine",
                "munch": "munch", "chew": "munch", "hiss": "hiss", "clack": "clack", "register": "ding",
                "drawer": "slam", "knock": "door", "squeak": "pop", "puff": "poof", "achoo": "sniff",
                "cheer": "murmur", "crickets": "chime", "rumble": "thud", "heave": "thud", "birds": "chime",
                "pen": "scratch", "swish": "whoosh", "chair": "creak", "beep": "bing", "siren": "whistle",
                "clock bong": "clock_bong", "low bong": "low_bong", "bong": "low_bong", "paw taps": "paw_taps",
                "soft whine": "whine", "whine": "whine", "background boings": "boings_bg", "boings fade": "boings_bg",
                "boings": "boings_bg", "soft thump": "thud"}
SPECIAL_WORDS = [(r"\b(townsperson|customer|customers|kids|kid|stranger)\b", "extra"),
                 (r"\b(whole town|everyone|everybody|the town|crowd|the line|frat guys?|townsfolk|people)\b", "crowd"),
                 (r"\b(murderer|knife hands|the hands|whose hands|hands only)\b", "murderer")]
NARRATOR_WORDS = r"\b(i|me|my|mine|i'm|myself)\b"

# (regex on what-we-see, prop template, who: focus | named id | none)
PROP_RULES = [
    (r"empty bubble|comes out empty|bubble.{0,30}(droops|empty)", {"id": "empty_bubble", "pop": 0.15, "droop": True}, "focus"),
    (r"word bubble|bubble (rises|floats|float)|bubbles (flying|float)|bubbles float", {"id": "word_bubble", "pop": 0.15, "rise": 0.6}, "focus"),
    (r"thesaurus", {"id": "thesaurus", "hand": "R"}, "marla"),
    (r"word cards|blank word cards", {"id": "word_cards", "loc": [1.5, 0, 0]}, None),
    (r"sandwich", {"id": "old_sandwich", "hand": "R"}, "brick"),
    (r"pillows?", {"id": "pillows", "loc": [-2, -1, 0]}, None),
    (r"whistle", {"id": "whistle", "hand": "R"}, "wren"),
    (r"writes? a ticket|ticket", {"id": "ticket_pad", "hand": "L"}, "wren"),
    (r"knits?|sweater", {"id": "sweater"}, "pearl"),
    (r"tiny gun|gun poofed|the gun", {"id": "toy_gun", "hand": "R", "pop": 0.3, "poof": 0.3}, "pip"),
    (r"knife", {"id": "knife", "hand": "R"}, "murderer"),
    (r"mailbox", {"id": "mailbox", "loc": [0.0, -1.3, 0]}, None),
    (r"welcome mat|on the mat|the mat\b", {"id": "doormat", "loc": [0.0, -0.6, 0]}, None),
    (r"creatine|biggest bag", {"id": "creatine_bag", "hand": "R", "kit": True}, "focus"),
    (r"gym bag", {"id": "gym_bag", "hand": "R", "kit": True}, "focus"),
    (r"shakers?", {"id": "shaker", "hand": "R", "kit": True}, "focus"),
    (r"baggy|does bag|do bag|put down their bags|did bag|do it behind", {"id": "tiny_baggy", "hand": "R", "kit": True},
     "focus"),
]
ROLE_WORDS = {"innocent": "INNOCENT", "sheriff": "SHERIFF", "murderer": "MURDERER"}


class MakeError(RuntimeError):
    pass


class NeedsApproval(MakeError):
    pass


class UnknownPlace(MakeError):
    def __init__(self, beat: int, place: str):
        self.beat, self.place = beat, place
        super().__init__(f"beat {beat}: '{place}' is not a Cuberton place yet")


# ---------------------------------------------------------------- parsing

def parse_prompt(text: str) -> dict:
    if "EPISODE PROMPT" not in text.upper():
        raise MakeError("not an EPISODE PROMPT (the first line must say EPISODE PROMPT)")
    fields, key, blocks = {}, None, []
    for raw in text.splitlines():
        line = raw.rstrip()
        m = re.match(r"^([A-Za-z /-]+?)\s*:\s*(.*)$", line)
        in_request = key == "_request" and line.strip() and not re.match(
            r"^(Reuse|New characters|New places|New props|Lore added|Cover text|Post caption)\b", line.strip(), re.I)
        if m and m.group(1).strip().lower() in FIELD_NAMES and not in_request:  # "Idea:" inside a request stays there
            key = m.group(1).strip().lower()
            fields[key] = m.group(2).strip()
            continue
        if line.strip().upper() == "TOWN REQUEST":
            blocks.append([line.strip()])
            key = "_request"
            continue
        if key == "_request" and line.strip():
            if re.match(r"^(Reuse|New characters|New places|Lore added|Cover text|Post caption)\s*:", line.strip(), re.I):
                key = None
            else:
                blocks[-1].append(line.strip())
                continue
        if key and key != "_request":
            fields[key] = (fields.get(key, "") + "\n" + line).strip()
    fields["_town_requests"] = ["\n".join(b) for b in blocks]
    return fields


def _quoted(s: str) -> str:
    m = re.search(r"[\"“](.+?)[\"”]", s)
    return m.group(1).strip() if m else ""


def parse_beats(block: str) -> list[dict]:
    beats = []
    for line in block.splitlines():
        m = re.match(r"^\s*(\d+)\.\s*(.*)$", line)
        if not m:
            continue
        parts = [p.strip() for p in m.group(2).split("|")]
        while len(parts) < 5:
            parts.append("")
        tm = re.match(r"([\d.]+)\s*[-–]\s*([\d.]+)\s*s?\s*(HELD)?", parts[0], re.I)
        if not tm:
            raise MakeError(f"beat {m.group(1)}: time must look like '3-6 s', got {parts[0]!r}")
        beats.append({"n": int(m.group(1)), "t0": float(tm.group(1)), "t1": float(tm.group(2)),
                      "held": bool(tm.group(3)), "where": parts[1], "see": parts[2], "line": _quoted(parts[3]),
                      "sfx": parts[4]})
    if not beats:
        raise MakeError("no numbered beats under 'Beat-by-beat:'")
    return beats


# ---------------------------------------------------------------- names, places, shots

def name_aliases(bible) -> list[tuple[str, str]]:
    out = []
    for cid, c in bible.characters.items():
        if cid == "narrator_extra":
            continue
        name = c["name"].lower()
        out.append((name, cid))
        out.append((name.split()[-1], cid))
        out.append((name.split()[0], cid))
    approved = set(registry.render_members())
    for pc in bible.raw.get("pending_characters", []):
        if pc["id"] in approved:
            out += [(pc["name"].lower(), pc["id"]), (pc["name"].lower().split()[-1], pc["id"])]
    out = [(a, b) for a, b in out if a not in ("the", "mayor", "officer", "grandma", "chef")]
    return sorted(set(out), key=lambda x: -len(x[0]))


def cast_in(text: str, aliases, include_narrator: bool = True) -> list[str]:
    t = " " + text.lower() + " "
    found = []
    for alias, cid in aliases:
        for m in re.finditer(rf"\b{re.escape(alias)}('s)?\b", t):
            found.append((m.start(), cid))
    for pat, cid in SPECIAL_WORDS:
        for m in re.finditer(pat, t):
            found.append((m.start(), cid))
    if include_narrator:
        for m in re.finditer(NARRATOR_WORDS, t):
            found.append((m.start(), "narrator_extra"))
    out = []
    for _, cid in sorted(found):
        if cid not in out:
            out.append(cid)
    return out


def shots_from_where(where: str, location: str | None) -> tuple[list[dict], str | None, list[str]]:
    """'main_street CLOSE-UP, INSERT' -> [{plate, shot}, ...], the beat location, warnings."""
    warnings, shots = [], []
    w = where.strip()
    loc_ids = set(default_bible().location_ids())
    chunks = [c.strip() for c in re.split(r",|\bthen\b", w) if c.strip()]
    beat_loc = None
    for chunk in chunks:
        low = chunk.lower()
        plate, loc = None, None
        for tok in re.findall(r"[a-z_]+", low):
            if tok in shot_types.PLATES and tok not in loc_ids:
                plate, loc = tok, shot_types.plate_location(tok)
                break
            if tok in loc_ids:
                loc = tok
                break
        if loc and beat_loc is None:
            beat_loc = loc
        found = [s for s in SHOT_WORDS if re.search(rf"\b{re.escape(s.lower())}s?\b", low)]
        if not (plate or loc or found) and not re.search(r"cuts?|hands|black|loop|faster|then", low):
            warnings.append(f"UNKNOWN_PLACE:{chunk}")
            continue
        shot = found[0] if found else None
        n = 1
        m = re.search(r"\b(two|three|four|five|six|seven|eight|\d+)\b", low)
        if m:
            n = int(m.group(1)) if m.group(1).isdigit() else COUNT_WORDS[m.group(1)]
        elif re.search(r"\bcuts\b", low):
            n = 3
        if shot is None and re.search(r"\bcuts?\b", low):
            shot = "MEDIUM"
        if shot is None and (plate or loc):
            shot = "WIDE" if plate in ("overhead",) else "MEDIUM"
        if shot is None:
            continue
        for _ in range(n):
            shots.append({"plate": plate, "shot": shot, "_loc": loc})
    return shots, beat_loc, warnings


ALTERNATES = {"WIDE": "CLOSE-UP", "MEDIUM": "CLOSE-UP", "CLOSE-UP": "REACTION", "REACTION": "CLOSE-UP",
              "INSERT": "CLOSE-UP", "HIGH ANGLE": "CLOSE-UP", "LOW ANGLE": "REACTION", "DICE LOW": "REACTION",
              "TOP-DOWN": "INSERT", "OVER-SHOULDER": "CLOSE-UP"}


MAX_SHOT_S = 2.2  # Goopie-Motion-Specs v2: mean shot 1.6-1.9 s, median 1.4-1.5 s (measured over 210 shots)
MAX_SHOTS_PER_BEAT = 4
ESTABLISH_S = 1.6  # v2 2d: one wide establishing shot (1.3-2.6 s) under "In this town,"
DIVE_PLATES = ("overhead",)  # the establishing wide: the town from above


def opening_dive(shots: list[dict], dur: float) -> list[dict]:
    """Beat 1 (v2 2d): ONE wide establishing shot of the town under "In this town," (a small kick, then a slow
    creep), then ONE continuous accelerating fly-through that lands on the beat's own first shot. No string
    of cuts. The rest of the beat's shots follow as normal cuts."""
    own = next((o for o in shots if (o.get("plate") or shot_types.LOCATION_PLATE.get(o.get("_loc"))) == "overhead"
                and o["shot"] == "WIDE"), None)
    rest = [o for o in shots if o is not own]
    est = dict(own or {"plate": "overhead", "shot": "WIDE", "_loc": None}, _dive="establish")
    if not rest:
        return [est]
    return [est, dict(rest[0], _dive="fly")] + rest[1:]


def split_for_pace(shots: list[dict], dur: float, held: bool) -> list[dict]:
    """Add shots until each lasts at most MAX_SHOT_S (max 5 per beat); never the same shot twice in a row."""
    if held or not shots:
        return shots[:4]
    shots = shots[:MAX_SHOTS_PER_BEAT]
    while len(shots) < MAX_SHOTS_PER_BEAT and dur / len(shots) > MAX_SHOT_S:
        last = shots[-1]
        alt = ALTERNATES.get(last["shot"], "CLOSE-UP")
        shots.append(dict(last, shot=alt))
    # never the same plate+shot back to back inside a beat
    for i in range(1, len(shots)):
        if shots[i]["shot"] == shots[i - 1]["shot"] and shots[i].get("plate") == shots[i - 1].get("plate"):
            shots[i] = dict(shots[i], shot=ALTERNATES.get(shots[i]["shot"], "REACTION"))
    return shots


FIRST_PERSON_LINE = re.compile(r"\b(my name|i'm joe|except me|i go|i just|me\.)", re.I)
CLOSE_SHOTS = ("CLOSE-UP", "REACTION", "MEDIUM", "LOW ANGLE", "OVER-SHOULDER")
LINE_ACTIONS = [  # review 5: every shot gets one action that fits its line (first match wins)
    (r"except me", "shrug_loop"), (r"my name is", "talk"), (r"behind the|duck", "peek"),
    (r"\bgym\b|reps|bench|lift", "lift_reps"),
    (r"bigger|flex|arms", "flex"), (r"\bbag\b|bump", "hold_item"), (r"locked in", "nod"),
]


def picture_matches_words(shots: list[dict], line: str, aliases, held: bool) -> list[dict]:
    """Review 5 rule: the noun in the narration is on screen.
    - Joe's own words ("Except me. My name is Joe.") play over Joe: a close-up of him closes the beat when he is
      not already in it.
    - A beat that names two cast members gives its later close shots to the one named later (so "With Dozer"
      shows Dozer, not Joe again).
    - Each shot gets an action for its line when the outline gave none (a shrug on "except me")."""
    if not shots or held:
        return shots
    named = [c for c in cast_in(line, aliases) if c not in ("crowd", "extra")]
    if FIRST_PERSON_LINE.search(line) and not any("narrator_extra" in s.get("cast", []) for s in shots):
        last = shots[-1]
        joe = {"plate": last.get("plate"), "shot": "CLOSE-UP", "cast": ["narrator_extra"], "focus": "narrator_extra",
               "action": "Joe shrugs" if re.search(r"except me", line, re.I) else "Joe talks", "props": [], "sfx": []}
        if last.get("location"):
            joe["location"] = last["location"]
        shots = shots + [joe]
    if len(named) >= 2:
        k = 0
        for s in shots[1:]:
            if s.get("shot") in CLOSE_SHOTS and all(c in s.get("cast", []) for c in named[:2]):
                k += 1
                s["focus"] = named[min(k, len(named) - 1)]
    for s in shots:
        if s.get("actions") or not s.get("cast"):
            continue
        verbs = re.search(r"\b(shrugs?|talks?|peeks?|lifts?|flex(es)?|nods?|waves?|points?|runs?|walks?|sits?)\b",
                          s.get("action") or "", re.I)
        if verbs:
            continue
        joe = "narrator_extra" in s.get("cast", [])
        hit = next((a for pat, a in LINE_ACTIONS if re.search(pat, line, re.I)
                    and (joe or a not in ("shrug_loop", "talk"))), None)
        if hit:
            s["line_action"] = hit
    return shots


def parse_sfx(text: str, line: str, warnings: list, beat_no: int) -> list[dict]:
    """'poof on "once"', 'bark, bark', 'bing on each lock' -> cues (each: name, at, each)."""
    cues = []
    if not text.strip():
        return cues
    if re.search(r"cut to black", text, re.I):
        text = re.sub(r"cut to black[^,]*", "", text, flags=re.I)
    # "HUSS!" marks a chant point and "+ CARD value" a stat-card beat; build_episode reads both, not the sfx bus.
    text = re.sub(r"(\d),(\d{3})", r"\1\2", text)  # 9,000 -> 9000 before splitting on commas
    text = re.sub(r"\bHUSS!?\s*(x\s*\d+)?\s*(\+[^,]*)?", "", text, flags=re.I)
    text = re.sub(r"\bsilence\b", "", text, flags=re.I)  # deliberate silence: no cue, no warning
    for item in [x.strip() for x in text.split(",") if x.strip()]:
        low = item.lower()
        word = _quoted(item)
        name = None
        for k in sorted(SFX_SYNONYMS, key=len, reverse=True):
            if re.search(rf"\b{re.escape(k)}\b", low):
                name = SFX_SYNONYMS[k]
                break
        if name is None:
            warnings.append(f"beat {beat_no}: sfx '{item}' has no library sound; skipped")
            continue
        cue = {"file": f"{name}.wav", "at": f"word:{word.split()[-1]}" if word else "start"}
        if "each" in low:
            cue["each"] = True
        if re.search(r"on impact", low):
            cue["at"] = "impact"
        cues.append(cue)
    return cues


def props_for(see: str, line: str, cast: list[str], focus: str | None, dur: float) -> list[dict]:
    low = (see + " " + line).lower()
    props = []
    for pat, tmpl, who in PROP_RULES:
        if not re.search(pat, low):
            continue
        p = dict(tmpl)
        target = focus if who == "focus" else who
        if target and (target in cast or who == "focus"):
            p["on"] = target
        elif who not in (None, "focus"):
            continue  # the prop's owner is not in this shot
        if p["id"] == "word_bubble" and "poof" in low:
            p["poof"] = round(max(0.3, dur - 0.35), 2)
            p["gone_at"] = p["poof"]
        if p["id"] == "knife" and "bonk" in low:
            p["bonk"] = round(dur * 0.35, 2)
        if p["id"] == "knife" and "droop" in low:
            p["droop"] = True
        props.append(p)
        if p["id"] == "empty_bubble":
            props = [q for q in props if q["id"] != "word_bubble"] + ([] if "rises" not in low else [])
    if re.search(r"percentage|\d+%", low):
        for c in cast:
            if c not in ("crowd", "extra", "murderer"):
                props.append({"id": "pct_tag", "on": c})
    if re.search(r"button", low):
        role = next((v for k, v in ROLE_WORDS.items() if k in low), None)
        for c in [c for c in cast if c not in ("crowd", "extra")][:6]:
            props.append({"id": "chance_button", "on": c, "state": role or "SPIN", "pop": 0.1})
    return props


PROP_SFX = {"word_bubble": ("pop", "pop"), "empty_bubble": ("deflate", "pop"), "chance_button": ("tick", "pop"),
            "toy_gun": ("poof", "poof"), "pct_tag": ("pop", "pop")}


def auto_prop_sfx(shots: list[dict]):
    """Extra (research: top shorts run about one sound per shot): a shot with no cue gets the sound its prop makes."""
    for s in shots:
        if s.get("sfx"):
            continue
        for p in s.get("props", []):
            if p["id"] in PROP_SFX and p.get("pop") is not None:
                name, key = PROP_SFX[p["id"]]
                at = p.get("poof") if name == "poof" and p.get("poof") is not None else p["pop"]
                s.setdefault("sfx", []).append({"file": f"{name}.wav", "at": round(float(at), 2), "auto": True})
                break


ROLE_NOUNS = ("crossing guard", "guard", "mail carrier", "carrier", "mailman", "chef", "wizard", "firefighter",
              "teacher", "doctor", "janitor", "pilot", "farmer", "nurse", "painter", "plumber", "astronaut", "pirate",
              "robot", "alien", "king", "queen", "clown", "lifeguard", "librarian", "dentist", "magician", "ghost")


def unknown_characters(raw_beats: list[dict], known_names: set) -> list[tuple[str, str]]:
    """'the crossing guard' in a beat with no NEW CHARACTER block -> [(name, looks from the beat)]."""
    out = []
    for rb in raw_beats:
        text = rb["see"] + " " + rb["line"]
        for noun in ROLE_NOUNS:
            m = re.search(rf"\bthe ((?:\w+ )?{noun})\b", text, re.I)
            if m and not any(noun in k for k in known_names) and noun not in [o[0] for o in out]:
                out.append((noun, rb["see"]))
                break
    return out


def character_blocks(fields: dict) -> list[str]:
    text = fields.get("new characters", "")
    return ["NEW CHARACTER" + b for b in re.split(r"NEW CHARACTER", text)[1:]]


# ---------------------------------------------------------------- episode

def _ending(fields: dict) -> dict:
    e = fields.get("ending", "loop")
    if e.lower().startswith("cliff"):
        bridge = _quoted(e)
        m = re.search(r"cut on:?\s*[\"“]?(\w+)", e, re.I)
        tail = re.search(r"([\d.]+)\s*s of black", e)
        sfx = re.search(r"with (\w+)(\.wav)?", e)
        return {"ending": "cliffhanger", "bridge_line": bridge, "cut_on_word": m.group(1) if m else "",
                "tail_seconds": float(tail.group(1)) if tail else 2.0,
                "tail_sfx": f"{sfx.group(1)}.wav" if sfx else "tick.wav"}
    return {"ending": "loop"}


def build_episode(fields: dict, episode_no: int | None = None) -> tuple[dict, list[str]]:
    bible = default_bible()
    aliases = name_aliases(bible)
    warnings = []
    raw_beats = parse_beats(fields.get("beat-by-beat", ""))
    hook = _quoted(fields.get("hook line", "")) or raw_beats[0]["line"]
    ep_no = episode_no or int(re.sub(r"\D", "", fields.get("episode", "")) or 0)
    if not ep_no:
        raise MakeError("Episode: must be a number (or pass the number in the file name epNNN.md)")
    ending = _ending(fields)
    pace = "slow" if fields.get("pace", "town").lower().startswith("slow") else "town"
    hidden = ["murderer"] if re.search(r"murderer[^,]*hidden|hidden[^,]*murderer", fields.get("cast", ""), re.I) else []

    # the tail (black) and the loop beat
    tail = None
    if raw_beats and raw_beats[-1]["where"].lower().startswith("black"):
        tail = raw_beats.pop()
        ending["tail_seconds"] = round(tail["t1"] - tail["t0"], 2)
        cues = parse_sfx(tail["sfx"], "", warnings, tail["n"])
        if cues:
            ending["tail_sfx"] = cues[0]["file"]
    beats, prev_loc = [], None
    total = raw_beats[-1]["t1"]
    first_shot = None
    for i, rb in enumerate(raw_beats, start=1):
        dur = rb["t1"] - rb["t0"]
        where = rb["where"]
        is_loop = where.strip().upper().startswith("LOOP")
        hands = bool(re.search(r"hands only", where, re.I)) or bool(re.search(r"\bhands\b", rb["see"], re.I) and hidden)
        if is_loop:
            shots_spec, loc = [dict(first_shot, shot="LOOP")], beats[0]["location"]
        else:
            shots_spec, loc, w = shots_from_where(where, prev_loc)
            unknown = [x.split(":", 1)[1] for x in w if x.startswith("UNKNOWN_PLACE:")]
            if unknown:
                raise UnknownPlace(rb["n"], unknown[0])
            warnings += w
            loc = loc or prev_loc
            if loc is None:
                known = ", ".join(bible.location_ids())
                raise MakeError(f"beat {rb['n']}: no known place in {where!r} (known: {known}). "
                                f"A new place needs a TOWN REQUEST (Type: add set).")
            if not shots_spec:
                shots_spec = [{"plate": None, "shot": "CLOSE-UP" if hands else "MEDIUM", "_loc": loc}]
        prev_loc = loc
        cast_see = cast_in(rb["see"], aliases)
        cast_line = cast_in(rb["line"], aliases, include_narrator=False)
        cast = cast_see or cast_line
        if hands and "murderer" not in cast:
            cast.append("murderer")
        if not is_loop:
            shots_spec = split_for_pace(shots_spec, dur, rb["held"])
            if i == 1 and not rb["held"] and fields.get("opening dive", "yes").strip().lower() not in ("no", "off"):
                shots_spec = opening_dive(shots_spec, dur)
        segs = [s.strip() for s in re.split(r";", rb["see"]) if s.strip()] or [rb["see"]]
        shots = []
        n = len(shots_spec)
        for j, sp in enumerate(shots_spec):
            seg = segs[min(j * len(segs) // n, len(segs) - 1)] if n else rb["see"]
            seg_cast = cast_in(seg, aliases) or cast
            if sp.get("shot") == "LOOP":
                shots.append({k: v for k, v in sp.items() if not k.startswith("_")})
                continue
            if len(shots_spec) >= 3 and re.search(r"cuts|each", where + " " + rb["see"], re.I) and len(cast) >= n:
                seg_cast = [cast[j]]
            plate = sp["plate"] or shot_types.LOCATION_PLATE.get(sp.get("_loc") or loc)
            sdur = dur / n
            focus = next((c for c in seg_cast if c not in ("crowd", "extra")), seg_cast[0] if seg_cast else None)
            shot = {"plate": plate, "shot": sp["shot"], "cast": seg_cast, "action": seg, "focus": focus,
                    "props": props_for(seg, rb["line"], seg_cast, focus, sdur), "sfx": []}
            if sp.get("_loc") and sp["_loc"] != loc:
                shot["location"] = sp["_loc"]
            if "crowd" in seg_cast:
                shot["crowd"] = 8 if "WIDE" in sp["shot"] or "HIGH" in sp["shot"] else 4
            if sp.get("_dive") == "fly":
                shot["camera"] = "fly"  # speed lines come with the fast part of the flight (render.py)
            elif sp.get("_dive") == "establish":
                shot["camera"], shot["dur"] = "establish", min(ESTABLISH_S, max(0.8, dur * 0.5))
                if sp["plate"] in DIVE_PLATES and sp["shot"] == "WIDE" and sp.get("_loc") is None:
                    # an added establishing cut: the town, nobody posed in it
                    shot["cast"], shot["focus"], shot["props"] = [], None, []
                    from app.cuberton.blender.plates import PLATE_CAMERAS

                    shot["location"] = PLATE_CAMERAS[sp["plate"]]["set"]  # the plate's own set, not the beat's
            shots.append(shot)
        shots = picture_matches_words(shots, rb["line"], aliases, rb["held"])
        # sfx: word cues go where the word is said (the timeline finds it); "each" goes on every shot.
        huss_here = bool(re.search(r"\bHUSS\b", rb["sfx"], re.I))
        cues = parse_sfx(rb["sfx"], rb["line"], warnings, rb["n"])
        for k, cue in enumerate(cues):
            if cue.pop("each", False):
                for s in shots:
                    s.setdefault("sfx", []).append(dict(cue, at="end"))
                continue
            if cue["at"] == "impact":
                tgt = next((s for s in shots if any(p["id"] == "knife" for p in s.get("props", []))), shots[0])
                bonk = next((p.get("bonk") for p in tgt.get("props", []) if p.get("bonk") is not None), 0.3)
                tgt.setdefault("sfx", []).append(dict(cue, at=bonk))
                continue
            same = [q for q, c in enumerate(cues) if c["file"] == cue["file"]]
            if len(same) > 1 and cue["at"] == "start":  # 'poof, poof, poof' / 'bark, bark': spread them
                idx = same.index(k)
                if len(shots) == 1:  # one held shot: land them after the line, a beat apart
                    s, base = shots[0], (0.55 * dur if rb["line"] else 0.3)
                    at = base + 0.35 * idx
                else:
                    s, at = shots[min(idx, len(shots) - 1)], 0.25
                s.setdefault("sfx", []).append(dict(cue, at=round(min(at, dur - 0.1), 2)))
            else:
                shots[min(k, len(shots) - 1) if cue["at"] == "start" else 0].setdefault("sfx", []).append(cue)
        auto_prop_sfx(shots)
        for s in shots:
            if s.get("sfx") == []:
                s.pop("sfx")
        beat = {"id": i, "t_start": rb["t0"], "t_end": rb["t1"], "line": rb["line"], "location": loc,
                "held": rb["held"] or (not rb["line"] and not is_loop) or is_loop, "shots": shots}
        if huss_here:
            m = re.search(r"\bHUSS!?\s*x\s*(\d+)", rb["sfx"], re.I)
            beat["huss"] = int(m.group(1)) if m else 1
        if re.search(r"\bsilence\b", rb["sfx"], re.I):
            beat["silence"] = True
        if hands:
            beat["hands_only"] = True
            beat["cast_hidden"] = hidden or ["murderer"]
        if i > 1 and rb["line"].lower().startswith("in this town,"):
            beat["slow_open"] = True
        beats.append(beat)
        if first_shot is None:
            first_shot = {k: v for k, v in shots[0].items() if k in ("plate", "shot", "cast", "action", "focus")}
    # Twist: the held reveal after 60% of the runtime, else the beat starting nearest 72%.
    cands = [b for b in beats if b["held"] and b["line"] and b["t_start"] >= 0.6 * total]
    twist = cands[0] if cands else min((b for b in beats if b["line"]), key=lambda b: abs(b["t_start"] - 0.72 * total))
    twist["twist"] = True
    # Punch: the landing shot of each gag (last shot of every multi-shot ladder beat after the hook).
    for b in beats[1:]:
        if len(b["shots"]) >= 2 and not b["held"] and b["shots"][-1]["shot"] != "LOOP":
            b["shots"][-1]["punch"] = True
    cont = fields.get("continues from / into", "")
    into = re.search(r"into (\d+)", cont)
    part = fields.get("part", "").strip() or None
    episode = {
        "episode_no": ep_no, "schema": 2, "title": fields.get("title", "").strip(), "hook": hook,
        "pace": pace, "slow_open": "In this town," if hook.startswith("In this town,") else None,
        "chant": fields.get("chant", "no").lower().startswith("yes"), "beats": beats, **ending,
        "cover_text": fields.get("cover text", "").strip() or fields.get("title", ""),
        "post_caption": fields.get("post caption", "").strip(),
        "part": part, "continues_in": int(into.group(1)) if into else None,
        "lore_added": [x.strip("-• ").strip() for x in fields.get("lore added", "").splitlines() if x.strip("-• ").strip()],
        "stat_card": None, "source_prompt": True,
    }
    if not episode["slow_open"]:
        episode.pop("slow_open")
    if episode["chant"]:
        episode["chant_file"] = settings.chant_file()
    if ending["ending"] == "loop":
        last = beats[-1]["shots"][-1]
        if last.get("shot") != "LOOP":
            beats[-1]["shots"][-1] = dict(first_shot, shot=first_shot["shot"])
    return episode, warnings


# ---------------------------------------------------------------- checks (Paste 14 Step C)

def format_checks(episode: dict, words: int | None = None) -> tuple[list[str], list[str]]:
    """(fails, warnings) from the prompt alone; QC re-checks the rendered file."""
    fails, warns = [], []
    beats = episode["beats"]
    hook = episode["hook"]
    if not beats[0]["line"].startswith(hook.split(",")[0]) or beats[0]["t_start"] > 0.01:
        fails.append("the hook is not the first line at 0 s")
    if beats[0]["t_end"] > 4.0 and len(beats[0]["line"].split()) > 12:
        fails.append("the rule line is not fully spoken by 4.0 s")
    if sum(1 for b in beats if b["line"].lower().startswith("in this town,") and b.get("id") != 1
           and not b.get("slow_open")) > 0:
        fails.append("more than one rule is stated as the hook")
    from app.cuberton import script as script_mod

    names = script_mod.narrator_name_violations(" ".join(b["line"] for b in beats)) \
        if hasattr(script_mod, "narrator_name_violations") else []
    if names:
        fails.append(f"the narrator is named outside his intro: {names}")
    if episode.get("ending") not in ("loop", "cliffhanger"):
        fails.append("no ending set")
    end = beats[-1]["t_end"] + (episode.get("tail_seconds", 0) if episode.get("ending") == "cliffhanger" else 0)
    if end > 90:
        fails.append(f"runtime {end:.1f}s is over 90 s")
    if not 70 <= end <= 80:
        warns.append(f"length {end:.1f}s is outside 70-80 s")
    words = words or sum(len(b["line"].split()) for b in beats)
    held = sum(b["t_end"] - b["t_start"] for b in beats if b["held"])
    lo = 130 if held >= 8 else 150
    if episode.get("pace") == "slow":
        if not 110 <= words <= 150:
            warns.append(f"{words} words is outside 110-150 for slow pace")
    else:
        if not 170 <= words <= 200:
            warns.append(f"{words} words is outside 170-200 at town pace")
        if not lo <= words <= 210:
            fails.append(f"{words} words is outside the hard limits {lo}-210")
    twist = next((b for b in beats if b.get("twist")), None)
    if twist and not 0.65 <= twist["t_start"] / end <= 0.80:
        warns.append(f"twist at {twist['t_start']:.1f}s is outside 65-80% of runtime")
    conflict = next((b for b in beats if b.get("conflict")), beats[2] if len(beats) > 2 else beats[-1])
    if conflict["t_start"] > 5.0:
        warns.append(f"the first conflict/escalation line starts at {conflict['t_start']:.1f}s (after 5.0 s)")
    casts = {c for b in beats for s in b["shots"] for c in s.get("cast", [])}
    if "dog" not in casts and "fern" not in casts:
        warns.append("Dice is missing (Dice is in every episode)")
    plates = {s.get("plate") for b in beats for s in b["shots"] if s.get("plate")}
    kinds = {s.get("shot") for b in beats for s in b["shots"]}
    if len(plates) < 4:
        warns.append(f"only {len(plates)} plates (want 4+)")
    if len(kinds) < 6:
        warns.append(f"only {len(kinds)} shot types (want 6+)")
    for b in beats:
        n = len(b["shots"])
        per = (b["t_end"] - b["t_start"]) / n
        if not b["held"] and per > 2.5:
            warns.append(f"beat {b['id']}: shots of {per:.1f}s (non-held shots over 2.5 s)")
        if not b["held"] and not b.get("silence") and not b.get("huss") and not any(s.get("sfx") for s in b["shots"]):
            warns.append(f"beat {b['id']}: no sfx cue (top shorts run about one sound per shot)")
    return fails, warns


# ---------------------------------------------------------------- lore log

def lore_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "lore_log.json")


SEED_LORE = [
    "The narrator is Joe. He says it once, in beat 1: My name is Joe. Nobody in town has ever said it. Dice is his dog and lives at his house.",
    "Every morning at nine a chance button picks INNOCENT, SHERIFF or MURDERER; whoever gets an item has to use it.",
    "Nobody knows what the percentages are of.",
    "Grandma Opal has been at 2% for sixty years.",
    "Dice is at 100%.",
    "On Percentage Day Jett got sheriff and the tiny gun, and the knife was used on the narrator, who was fine.",
]
LOCKED = [{"fact": "The knife is a wizard's wand turned into a knife.", "locked_until_episode": 7}]


def load_lore() -> dict:
    p = lore_path()
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {"entries": [{"episode": 6, "fact": f, "source": "seed"} for f in SEED_LORE], "locked": LOCKED,
            "continuity": ["A part 2 reuses its part 1's poof, tick, bing and knife files at the same versions."]}


def append_lore(episode: dict):
    data = load_lore()
    have = {(e["episode"], e["fact"]) for e in data["entries"]}
    for fact in episode.get("lore_added", []):
        if (episode["episode_no"], fact) not in have:
            data["entries"].append({"episode": episode["episode_no"], "fact": fact})
    with open(lore_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def lore_conflicts(episode: dict) -> list[str]:
    """Locked facts shown before their episode."""
    out = []
    text = " ".join(b["line"] for b in episode["beats"]).lower()
    for lk in load_lore().get("locked", []):
        if episode["episode_no"] < lk["locked_until_episode"] and "wand" in text and "wand" in lk["fact"].lower():
            out.append(f"locked lore shown early: {lk['fact']} (locked until episode {lk['locked_until_episode']})")
    return out


# ---------------------------------------------------------------- missing assets

def _known_props() -> set:
    known = set(registry.load()["models"])
    try:
        from app.cuberton.blender_build import PROP_IDS
        known |= set(PROP_IDS)
    except ImportError:
        pass
    return known


def requests_for(fields: dict, ep_no: int) -> list[str]:
    """TOWN REQUEST blocks in the prompt for models that do not exist yet -> request files; returns paths."""
    from app.cuberton import town_request

    paths = []
    known = _known_props()
    os.makedirs(town_request.REQUEST_DIR, exist_ok=True)
    for block in fields.get("_town_requests", []):
        try:
            req = town_request.parse(block.replace("Kit spec:", "Idea-spec:"))
        except town_request.RequestError as e:
            logger.warning(f"skipping a TOWN REQUEST block: {e}")
            continue
        if req["name"] in known:
            continue
        path = os.path.join(town_request.REQUEST_DIR, f"{req['name']}.md")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(block + "\n")
        paths.append(path)
    return paths


def place_request(place: str, fields: dict) -> str:
    from app.cuberton import town_request

    name = re.sub(r"[^a-z0-9]+", "_", re.sub(r"^(the|a|an)\s+", "", place.lower().strip())).strip("_")
    os.makedirs(town_request.REQUEST_DIR, exist_ok=True)
    path = os.path.join(town_request.REQUEST_DIR, f"{name}.md")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"TOWN REQUEST\nType: add set\nName: {name}\nIdea: {place} (asked for by episode "
                    f"{fields.get('episode', '?')})\nWhere: near the corner\nMust have: CAM_wide, CAM_medium, "
                    f"MARK_1..3, the town visible behind it\nMust not: any text\nUsed in episode: "
                    f"{fields.get('episode', 'later')}\n")
    return path


# ---------------------------------------------------------------- rough mode

ROUGH_SYSTEM = """You write EPISODE PROMPTs for Cuberton, an original blocky-town short series in the "In this town"
format. Fill the template exactly. Rules: one hook said by the narrator in the first 2 s ("In this town, ..."); every
beat escalates that hook; recurring cast cameos (Mayor Petra, Enzo the baker, Dozer, Grandma Opal, Officer Rue, Vern
the barber, Jett, Willa, Dice the cube dog); a twist that keeps the premise; loop or cliffhanger ending; 70-80 s;
170-200 narrated words; the narrator is Joe: beat 1 ends "My name is Joe." right after the rule, nobody else ever
says his name, and he is the only voice; slow flat deadpan, never explain the joke.
Use only these places: corner, bakery, green, townhall, main_street, town_wide, barbershop, opal_porch,
narrator_house, townhall_clock, playground, gym; and these shot types: WIDE, MEDIUM, CLOSE-UP, REACTION, INSERT, HIGH ANGLE,
LOW ANGLE, DICE LOW, TOP-DOWN, OVER-SHOULDER, PULL-BACK REVEAL, REVEAL HOLD, LOOP."""


def rough(fields: dict, prompt_path: str) -> str:
    """Expand a one-line idea into a full EPISODE PROMPT, save it, and stop for review."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "TEMPLATE.md"), encoding="utf-8") as f:
        template = f.read().split("\n\nNotes for the importer")[0]
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "ep008.md"), encoding="utf-8") as f:
        example = f.read()
    idea = fields.get("idea") or fields.get("hook line") or ""
    ask = (f"{ROUGH_SYSTEM}\n\nTemplate:\n{template}\n\nA finished example:\n{example}\n\n"
           f"Write the full EPISODE PROMPT for episode {fields.get('episode', 'TBD')} from this idea: {idea}\n"
           f"Output only the EPISODE PROMPT.")
    try:
        from app.services import llm

        text = llm._generate_response(ask)
    except Exception as e:  # no LLM configured here: the builder chat writes it instead
        raise MakeError(f"rough mode needs an LLM (config [app] llm_provider) or the builder chat to write the full "
                        f"prompt from TEMPLATE.md; the call failed: {e}") from e
    out = prompt_path if prompt_path.endswith(".md") else prompt_path + ".md"
    out = out.replace(".md", ".full.md") if os.path.exists(out) else out
    with open(out, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    print(text)
    return out


# ---------------------------------------------------------------- the command

def store_episode(episode: dict) -> str:
    path = settings.resolve_path(settings.episodes_file())
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    eps = [e for e in data["episodes"] if e.get("episode_no") != episode["episode_no"]]
    eps.append({k: v for k, v in episode.items() if v is not None})
    data["episodes"] = sorted(eps, key=lambda e: e["episode_no"])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def output_dir(ep_no: int) -> str:
    return settings.resolve_path(os.path.join("output", f"ep{ep_no:03d}"))


def write_report(episode: dict, ctx: dict, warnings: list[str], fails: list[str], seconds: float) -> str:
    out = output_dir(episode["episode_no"])
    os.makedirs(out, exist_ok=True)
    shots = [s for b in episode["beats"] for s in b["shots"]]
    words = sum(len(b["line"].split()) for b in episode["beats"])
    tl = ctx.get("timeline") or {}
    length = tl.get("planned_total")
    voiced = sum(b.get("voiced", 0) for b in tl.get("beats", []))
    wpm = round(words / voiced * 60, 1) if voiced else None
    qc = {}
    rep = ctx.get("qc_report")
    if isinstance(rep, dict):  # the runner keeps the report itself in the context
        qc = rep
    elif rep and os.path.isfile(rep):
        with open(rep, encoding="utf-8") as f:
            qc = json.load(f)
    rs = ctx.get("render_stats", {})
    lines = [f"# Episode {episode['episode_no']}: {episode.get('title', '')}", "",
             f"- Length: {length:.2f} s" if length else "- Length: (not rendered)",
             f"- Words: {words}" + (f" ({wpm} wpm while speaking)" if wpm else ""),
             f"- Beats: {len(episode['beats'])}; shots: {len(shots)}",
             f"- Plates used: {', '.join(sorted({s.get('plate') for s in shots if s.get('plate')}))}",
             f"- Shot types used: {', '.join(sorted({s.get('shot') for s in shots}))}",
             f"- Ending: {episode['ending']}" + (f" (cut on '{episode.get('cut_on_word')}')" if episode['ending'] == 'cliffhanger' else ""),
             f"- Render: {rs.get('rendered', 0)} rendered, {rs.get('cache_hits', 0)} cached, {rs.get('dropins', 0)} drop-ins, "
             f"{rs.get('render_seconds', 0)} s in Blender; whole make {seconds:.0f} s", ""]
    if ctx.get("compose_manifest") and os.path.isfile(ctx["compose_manifest"]):
        with open(ctx["compose_manifest"], encoding="utf-8") as f:
            man = json.load(f)
        ln = man.get("loudnorm", {})
        lines += [f"- Loudness: {ln.get('final_I')} LUFS, true peak {ln.get('final_TP')} dBTP; "
                  f"{len(man.get('sfx', []))} sfx cues", ""]
    lines += ["## QC", ""]
    checks = qc.get("checks") or []
    if isinstance(checks, dict):
        checks = [dict(v, check=k) for k, v in checks.items()]
    for r in checks:
        status = (r.get("status") or ("pass" if r.get("passed") else "fail")).upper()
        value = r.get("value", r.get("detail", ""))
        lines.append(f"- {status} {r.get('check')}: {str(value)[:160]}")
    lines += ["", "## Fails", ""] + ([f"- {f}" for f in fails] or ["- none"])
    lines += ["", "## Warnings", ""] + ([f"- {w}" for w in warnings] or ["- none"])
    path = os.path.join(out, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def apply_hand_plan(episode: dict, plan: dict) -> None:
    """A beat's hand-planned shots (epNNN.shots.json) replace its auto shots. L56: a planned plate brings its
    own set as the shot location (17.1 on townhall_long rendered at the house, the beat's location)."""
    from app.cuberton.blender.plates import PLATE_CAMERAS

    episode.update(plan.get("episode", {}))
    for beat in episode["beats"]:
        shots = plan.get("beats", {}).get(str(beat["id"]))
        if shots is None:
            continue
        beat["shots"] = [dict(s) for s in shots]
        for s in beat["shots"]:
            if s.get("plate") in PLATE_CAMERAS and not s.get("location"):
                s["location"] = PLATE_CAMERAS[s["plate"]]["set"]
    resolve_match_cams(episode)


def resolve_match_cams(episode: dict) -> None:
    """L38 (director): a shot with match_cam "B.N" gets the exact camera ("cam") of beat B's shot N, so repeat
    and payoff beats (the mat frame, midnight/sunrise) are the same frame. A `lens` on the matching shot still
    wins (the 18.1 wider variant). Fails when the source has no explicit cam or the id doesn't exist."""
    by_id = {f"{b['id']}.{n}": s for b in episode["beats"] for n, s in enumerate(b.get("shots") or [], 1)}
    for sid, s in by_id.items():
        ref = s.get("match_cam")
        if not ref:
            continue
        src = by_id.get(str(ref))
        if src is None or not src.get("cam"):
            raise ValueError(f"L38 shot {sid}: match_cam '{ref}' has no explicit cam to copy")
        cam = dict(src["cam"])
        if s.get("lens"):
            cam["lens"] = s["lens"]
        if s.get("cam_dz") is not None:  # the same frame family, lowered (16.1: Dice small in the doorway)
            cam["loc"] = [cam["loc"][0], cam["loc"][1], cam["loc"][2] + float(s["cam_dz"])]
        if s.get("cam_tdz") is not None:  # L46: aim lower in the same frame family (16.1 keeps Dice off the captions)
            cam["target"] = [cam["target"][0], cam["target"][1], cam["target"][2] + float(s["cam_tdz"])]
        s["cam"] = cam


def make(prompt_path: str, from_stage: str | None = None, stop_at: str | None = None, extra: dict | None = None,
         parse_only: bool = False) -> dict:
    t0 = time.time()
    prompt_path = settings.resolve_path(prompt_path)
    with open(prompt_path, encoding="utf-8") as f:
        fields = parse_prompt(f.read())
    if not fields.get("beat-by-beat"):
        path = rough(fields, prompt_path)
        print(f"\nRough mode: wrote {path}. Read it, edit it, then run --make on it.")
        return {"rough_prompt": path}
    m = re.search(r"ep(\d+)", os.path.basename(prompt_path))
    from app.cuberton import characters as chars

    pending = []
    for block in character_blocks(fields):
        req = chars.parse(block)
        if not registry.latest_version(req["id"]):
            r = chars.run(req, prompt_path)
            pending.append(f"{r['id']} v{r['version']}: previews in {os.path.dirname(r['blend'])}; "
                           f"python -m app.cuberton --approve {r['id']} {r['version']}")
    known = {a for a, _ in name_aliases(default_bible())}
    for block in character_blocks(fields):
        known.add(chars.parse(block)["name"].lower())
    stubs = [chars.new_character_stub(n, looks, fields.get("episode", "later"))
             for n, looks in unknown_characters(parse_beats(fields.get("beat-by-beat", "")), known)]
    if stubs:
        raise NeedsApproval("these beats name characters with no NEW CHARACTER block; fill in the files, run "
                            "--new-character on each, approve, then --make again:\n" + "\n".join(f"  - {p}" for p in stubs))
    if pending:
        raise NeedsApproval("new characters need your approval before this episode can build:\n" +
                            "\n".join(f"  - {p}" for p in pending))
    try:
        episode, warnings = build_episode(fields, int(m.group(1)) if m and not re.sub(r'\D', '', fields.get('episode', '')) else None)
    except UnknownPlace as e:
        path = place_request(e.place, fields)
        raise NeedsApproval(f"{e}. Wrote {path}: build the set (Paste 13 'add set'), approve it, then run --make again.") from e
    plan_path = re.sub(r"\.md$", ".shots.json", prompt_path)
    if plan_path != prompt_path and os.path.exists(plan_path):
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
        apply_hand_plan(episode, plan)
        warnings.append(f"hand shot plan applied: {os.path.basename(plan_path)}")
    fails, warns = format_checks(episode)
    warnings += warns + lore_conflicts(episode)
    if fails:
        raise MakeError(f"episode {episode['episode_no']} fails the format checks:\n  - " + "\n  - ".join(fails))
    reqs = requests_for(fields, episode["episode_no"])
    if reqs:
        from app.cuberton import town_request

        built = [town_request.run_file(p) for p in reqs]
        raise NeedsApproval("new models need your approval before this episode can build:\n" + "\n".join(
            f"  - {b['id']} v{b['version']}: previews in {os.path.dirname(b['blend'])}; "
            f"python -m app.cuberton --approve {b['id']} {b['version']}" for b in built))
    registry.check_episode_models(episode)
    from app.cuberton import episodes as ep_mod

    ep_mod._validate_schema2(json.loads(json.dumps(episode)), 0, default_bible(), "make")
    from app.cuberton.runner import work_dir

    work = work_dir(episode["episode_no"])
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "episode_from_prompt.json"), "w", encoding="utf-8") as f:
        json.dump({"episode": episode, "warnings": warnings}, f, ensure_ascii=False, indent=1)
    if parse_only:
        return {"episode": episode, "warnings": warnings}
    store_episode(episode)
    from app.cuberton.runner import run_episode

    ctx = run_episode(episode["episode_no"], stop_at=stop_at, from_stage=from_stage, extra=extra)
    if ctx.get("error"):
        raise MakeError(f"episode {episode['episode_no']} stopped: {ctx['error']}")
    out = output_dir(episode["episode_no"])
    os.makedirs(out, exist_ok=True)
    for key, name in (("final_file", f"ep{episode['episode_no']:03d}_final.mp4"), ("contact_sheet", "contact_sheet.png")):
        if ctx.get(key) and os.path.isfile(ctx[key]):
            shutil.copy2(ctx[key], os.path.join(out, name))
    for e in (ctx.get("render_stats") or {}).get("warnings", []):
        warnings.append(e)
    report = write_report(episode, ctx, warnings, fails, time.time() - t0)
    if not ctx.get("error") and (stop_at in (None, "package")):
        append_lore(episode)
        used = registry.check_episode_models(episode)
        registry.mark_used(episode["episode_no"], used)
    logger.info(f"make: {out} (report {report})")
    return {"output": out, "report": report, "ctx": ctx}
