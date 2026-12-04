"""Loader and validator for the episode input file."""

import json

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
    "chant_word",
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
    for name in ("hook", "chant_word"):
        if not _nonempty_str(ep[name]):
            fail(f"field '{name}' must be a non-empty string")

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
