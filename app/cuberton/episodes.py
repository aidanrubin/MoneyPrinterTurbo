"""Loader and validator for the episode input file."""

import json
import re

from app.cuberton import settings
from app.cuberton.bible import Bible, default_bible

VARIANTS = ("exception", "refuse")
SHAPES = ("solo-skill", "social", "two-faction")

_REQUIRED = (
    "episode_no",
    "hook",
    "hook_keywords",
    "variant",
    "shape",
    "stat_card",
    "cameos",
    "beats",
)
_TWO_FACTION_REQUIRED = ("faction_a", "faction_b", "divider", "third_target")
_REFUSE_REQUIRED = ("pick_a", "pick_b")


class EpisodeError(ValueError):
    """An episode entry is missing, malformed, or references an unknown id."""


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _validate_episode(ep, index: int, bible: Bible, path: str) -> dict:
    if not isinstance(ep, dict):
        raise EpisodeError(f"{path}: episode entry #{index + 1} must be an object")
    label = f"episode {ep.get('episode_no', f'entry #{index + 1}')}"

    def fail(msg: str):
        raise EpisodeError(f"{path}: {label}: {msg}")

    for name in _REQUIRED:
        if name not in ep:
            fail(f"missing required field '{name}'")

    if not isinstance(ep["episode_no"], int) or isinstance(ep["episode_no"], bool) or ep["episode_no"] < 1:
        fail(f"field 'episode_no' must be a positive integer, got {ep['episode_no']!r}")
    if not _nonempty_str(ep["hook"]):
        fail("field 'hook' must be a non-empty string")
    ep.setdefault("chant_word", "")
    # Paste 6: the chant is optional (empty chant_word = no chant).
    if not isinstance(ep["chant_word"], str):
        fail("field 'chant_word' must be a string (empty = no chant)")
    _validate_common_voice(ep, fail)

    keywords = ep["hook_keywords"]
    if not isinstance(keywords, list) or not keywords or not all(_nonempty_str(k) for k in keywords):
        fail("field 'hook_keywords' must be a non-empty list of strings")

    if ep["variant"] not in VARIANTS:
        fail(f"field 'variant' must be one of {VARIANTS}, got {ep['variant']!r}")
    if ep["shape"] not in SHAPES:
        fail(f"field 'shape' must be one of {SHAPES}, got {ep['shape']!r}")

    stat_card = ep["stat_card"]
    if not isinstance(stat_card, dict):
        fail("field 'stat_card' must be an object with 'type' and 'lines'")
    if not _nonempty_str(stat_card.get("type")):
        fail("field 'stat_card.type' is missing or empty")
    lines = stat_card.get("lines")
    if not isinstance(lines, list) or not lines or not all(_nonempty_str(x) for x in lines):
        fail("field 'stat_card.lines' must be a non-empty list of strings")

    cameos = ep["cameos"]
    if not isinstance(cameos, list):
        fail("field 'cameos' must be a list of character ids")
    for cameo in cameos:
        if cameo not in bible.characters:
            fail(f"unknown cameo character id '{cameo}' (not in the town bible)")

    if "exception_cast_id" in ep and ep["exception_cast_id"] not in bible.characters:
        fail(f"unknown exception_cast_id '{ep['exception_cast_id']}' (not in the town bible)")

    beats = ep["beats"]
    if not isinstance(beats, list) or not beats:
        fail("field 'beats' must be a non-empty list")
    for i, beat in enumerate(beats):
        blabel = f"beat {beat.get('beat', i + 1) if isinstance(beat, dict) else i + 1}"
        if not isinstance(beat, dict):
            fail(f"{blabel} must be an object")
        for name in ("location", "cast", "action"):
            if name not in beat:
                fail(f"{blabel} is missing required field '{name}'")
        if beat["location"] not in bible.locations:
            fail(f"{blabel} has unknown location id '{beat['location']}' (not in the town bible)")
        if not isinstance(beat["cast"], list) or not beat["cast"]:
            fail(f"{blabel} field 'cast' must be a non-empty list of character ids")
        for member in beat["cast"]:
            if member not in bible.characters:
                fail(f"{blabel} has unknown cast character id '{member}' (not in the town bible)")
        if not _nonempty_str(beat["action"]):
            fail(f"{blabel} field 'action' must be a non-empty string")
        if "narration" in beat and not _nonempty_str(beat["narration"]):
            fail(f"{blabel} field 'narration' must be a non-empty string when present")

    if ep["shape"] == "two-faction":
        for name in _TWO_FACTION_REQUIRED:
            if not _nonempty_str(ep.get(name)):
                fail(f"two-faction episode is missing required string field '{name}'")
    if ep["variant"] == "refuse":
        for name in _REFUSE_REQUIRED:
            if not _nonempty_str(ep.get(name)):
                fail(f"refuse-variant episode is missing required string field '{name}'")

    beat_numbers = [b.get("beat", i + 1) for i, b in enumerate(beats)]
    for name in ("peak_beat", "stamp_beat"):
        if name in ep and ep[name] not in beat_numbers:
            fail(f"field '{name}' must be one of the episode's beat numbers {beat_numbers}, got {ep[name]!r}")

    if "script_override" in ep and not _nonempty_str(ep["script_override"]):
        fail("field 'script_override' must be a non-empty string when present")

    return ep


# ---------------------------------------------------------------- schema 2 (Paste 10)

PACES = ("town", "slow")
ENDINGS = ("loop", "cliffhanger")
MIN_BEATS, MAX_BEATS = 8, 30
MAX_SHOTS_PER_BEAT = 4
MAX_LIGHT_CUTS = 6  # L68: a beat that relights ONE locked frame (same cam, each shot has "light") may cut more often
# Cast ids a shot may name besides bible characters: "murderer" is the hidden
# role (hands only); "extra" is one generic townsperson; "crowd" is a group.
SPECIAL_CAST = ("murderer", "extra", "crowd")
_S2_REQUIRED = ("episode_no", "schema", "hook", "ending", "beats")


def _validate_common_voice(ep: dict, fail):
    pace = ep.get("pace", "town")
    if pace not in PACES:
        fail(f"field 'pace' must be one of {PACES}, got {pace!r}")
    if "slow_open" in ep:
        if not _nonempty_str(ep["slow_open"]):
            fail("field 'slow_open' must be a non-empty string when present")
        from app.cuberton import settings as _s

        pause = ep.get("slow_open_pause", _s.slow_open_pause())
        limit = _s.slow_open_pause_max()
        if not isinstance(pause, (int, float)) or isinstance(pause, bool) or not 0 <= pause <= limit:
            fail(f"field 'slow_open_pause' must be 0 to {limit} seconds (longer is dead air), got {pause!r}")
    ending = ep.get("ending", "loop")
    if ending not in ENDINGS:
        fail(f"field 'ending' must be one of {ENDINGS}, got {ending!r}")
    if ending == "cliffhanger":
        if not _nonempty_str(ep.get("bridge_line")):
            fail("a cliffhanger episode needs a non-empty 'bridge_line'")


def _approved_new_characters() -> set:
    """Paste 15: approved registry characters count as cast."""
    try:
        from app.cuberton import registry

        return set(registry.render_members())
    except Exception:  # the registry is optional (no asset pack yet)
        return set()


def is_light_cut_beat(shots) -> bool:
    """True when every shot is the same locked camera frame and only the light changes (L68)."""
    if not isinstance(shots, list) or len(shots) < 2 or not all(isinstance(s, dict) for s in shots):
        return False
    cams = {json.dumps(s.get("cam"), sort_keys=True) for s in shots}
    return (len(cams) == 1 and shots[0].get("cam") is not None and all(s.get("light") for s in shots)
            and all(s.get("camera") == "locked" for s in shots))


def max_shots(shots) -> int:
    return MAX_LIGHT_CUTS if is_light_cut_beat(shots) else MAX_SHOTS_PER_BEAT


def _validate_schema2(ep: dict, index: int, bible: Bible, path: str) -> dict:
    label = f"episode {ep.get('episode_no', f'entry #{index + 1}')}"

    def fail(msg: str):
        raise EpisodeError(f"{path}: {label}: {msg}")

    for name in _S2_REQUIRED:
        if name not in ep:
            fail(f"missing required field '{name}'")
    if not isinstance(ep["episode_no"], int) or isinstance(ep["episode_no"], bool) or ep["episode_no"] < 1:
        fail(f"field 'episode_no' must be a positive integer, got {ep['episode_no']!r}")
    if not _nonempty_str(ep["hook"]):
        fail("field 'hook' must be a non-empty string")
    _validate_common_voice(ep, fail)
    from app.cuberton import shot_types

    beats = ep["beats"]
    if not isinstance(beats, list) or not MIN_BEATS <= len(beats) <= MAX_BEATS:
        fail(f"schema 2 needs {MIN_BEATS} to {MAX_BEATS} beats, got {len(beats) if isinstance(beats, list) else beats!r}")
    known_cast = set(bible.characters) | set(SPECIAL_CAST) | _approved_new_characters()
    for i, beat in enumerate(beats):
        blabel = f"beat {i + 1}"
        if not isinstance(beat, dict):
            fail(f"{blabel} must be an object")
        if beat.get("id") != i + 1:
            fail(f"{blabel}: 'id' must be {i + 1} (beats are numbered 1..N in order), got {beat.get('id')!r}")
        for name in ("t_start", "t_end"):
            if not isinstance(beat.get(name), (int, float)):
                fail(f"{blabel}: '{name}' must be a number (seconds)")
        if beat["t_end"] <= beat["t_start"]:
            fail(f"{blabel}: t_end must be after t_start")
        if not isinstance(beat.get("line", ""), str):
            fail(f"{blabel}: 'line' must be a string (\"\" for a silent beat)")
        if beat.get("location") not in bible.locations:
            fail(f"{blabel}: unknown location id {beat.get('location')!r} (not in the town bible)")
        for c in beat.get("cast_hidden", []):
            if c not in known_cast:
                fail(f"{blabel}: unknown cast_hidden id {c!r}")
        shots = beat.get("shots")
        if not isinstance(shots, list) or not 1 <= len(shots) <= max_shots(shots):
            fail(f"{blabel}: 'shots' must be a list of 1 to {MAX_SHOTS_PER_BEAT} shot entries ({MAX_LIGHT_CUTS} for a light-cut beat)")
        for j, shot in enumerate(shots):
            slabel = f"{blabel} shot {j + 1}"
            if not isinstance(shot, dict):
                fail(f"{slabel} must be an object")
            problem = shot_types.check_plate_and_shot(shot.get("plate"), shot.get("shot"))
            if problem:
                fail(f"{slabel}: {problem}")
            for c in shot.get("cast", []):
                if ep.get("everyone_guest") and (c == "guests" or str(c).startswith("guest#")):
                    continue  # numbered Guest instances of the one approved guest model (render.cast_members)
                if c not in known_cast:
                    fail(f"{slabel}: unknown cast id {c!r} (not in the town bible)")
                if c in beat.get("cast_hidden", []) and not beat.get("hands_only"):
                    fail(f"{slabel}: {c!r} is hidden in this beat; only a hands_only beat may show them (hands only)")
            for cue in shot.get("sfx", []):
                if not isinstance(cue, dict) or not _nonempty_str(cue.get("file")):
                    fail(f"{slabel}: each sfx cue must be {{file, at}}")
                at = cue.get("at", "start")
                if not (isinstance(at, (int, float)) or at in ("start", "end") or
                        (isinstance(at, str) and at.startswith("word:"))):
                    fail(f"{slabel}: sfx 'at' must be start, end, word:<word> or seconds, got {at!r}")
            if "dur" in shot and (not isinstance(shot["dur"], (int, float)) or shot["dur"] <= 0):
                fail(f"{slabel}: 'dur' must be a positive number of seconds")
    if ep["ending"] == "loop":
        first, last = beats[0]["shots"][0], beats[-1]["shots"][-1]
        if (first.get("plate"), first.get("shot")) != (last.get("plate"), last.get("shot")) and last.get("shot") != "LOOP":
            fail(
                f"a loop ending's last shot must reuse the first shot's plate + shot "
                f"({first.get('plate')} + {first.get('shot')}), got {last.get('plate')} + {last.get('shot')}"
            )
    else:
        cut = ep.get("cut_on_word")
        if not _nonempty_str(cut):
            fail("a cliffhanger episode needs 'cut_on_word'")
        spoken = [b for b in beats if b.get("line", "").strip()]
        last_line = spoken[-1]["line"].strip() if spoken else ""
        last_word = re.sub(r"[^\w]", "", (last_line.split() or [""])[-1]).lower()
        if not last_line.endswith(("—", "-", "–")) and last_word != str(cut).lower():  # or a hard cut on its last word
            fail(f"a cliffhanger's last spoken line must end on a dash, got {last_line!r}")
        if cut.lower() not in last_line.lower():
            fail(f"cut_on_word {cut!r} is not in the last spoken line {last_line!r}")
    if ep.get("stat_card") not in (None, False) and not isinstance(ep["stat_card"], dict):
        fail("field 'stat_card' must be an object or null")
    return ep


def is_schema2(episode: dict) -> bool:
    return episode.get("schema") == 2


def load_episodes(path: str | None = None, bible: Bible | None = None) -> dict[int, dict]:
    path = settings.resolve_path(path or settings.episodes_file())
    bible = bible or default_bible()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError as e:
        raise EpisodeError(f"episodes file not found: {path}") from e
    except json.JSONDecodeError as e:
        raise EpisodeError(f"episodes file is not valid JSON: {path}: {e}") from e

    if not isinstance(data, dict) or not isinstance(data.get("episodes"), list):
        raise EpisodeError(f"{path}: top level must be an object with an 'episodes' list")

    by_no = {}
    for i, raw in enumerate(data["episodes"]):
        if isinstance(raw, dict) and raw.get("schema") == 2:
            ep = _validate_schema2(raw, i, bible, path)
        else:
            ep = _validate_episode(raw, i, bible, path)
        if ep["episode_no"] in by_no:
            raise EpisodeError(f"{path}: duplicate episode_no {ep['episode_no']}")
        by_no[ep["episode_no"]] = ep
    return by_no


def get_episode(episode_no: int, path: str | None = None, bible: Bible | None = None) -> dict:
    episodes = load_episodes(path, bible)
    if episode_no not in episodes:
        raise EpisodeError(f"episode {episode_no} not found in {settings.resolve_path(path or settings.episodes_file())}")
    return episodes[episode_no]


# Skeleton section that marks the peak beat for each shape (when beats carry
# "section" tags): the solo-skill test, the social third mobilization, the
# two-faction conflict.
_PEAK_SECTION = {"solo-skill": ("test", 1), "social": ("attempts", 3), "two-faction": ("conflict", 1)}


def peak_beat(episode: dict) -> int:
    """The test/peak beat: from section tags if the beats carry them, else the
    episode's 'peak_beat' field. Fails loudly when neither says."""
    section, nth = _PEAK_SECTION[episode["shape"]]
    tagged = [b.get("beat", i + 1) for i, b in enumerate(episode["beats"]) if b.get("section") == section]
    if len(tagged) >= nth:
        return tagged[nth - 1]
    if "peak_beat" in episode:
        return episode["peak_beat"]
    raise EpisodeError(
        f"episode {episode['episode_no']}: cannot tell the peak beat; tag beats with section "
        f"'{section}' or set 'peak_beat'"
    )
