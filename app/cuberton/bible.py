"""Loader and validator for the town bible (cast, town, locations, lore).

The dog's name lives only in the bible's ``dog_name`` field. Every
``{DOG_NAME}`` token in a character's name or identity string is substituted
from that field at load time; nothing else in the package spells it out.
"""

import json
from dataclasses import dataclass, field
from functools import lru_cache

from app.cuberton import settings

DOG_NAME_TOKEN = "{DOG_NAME}"

_REQUIRED_TOP = ("town", "dog_name", "characters", "locations", "lore_hooks")
_REQUIRED_CHARACTER = ("id", "name", "role", "identity_string", "never_list")
_REQUIRED_LOCATION = ("id", "name", "plate_prompt")
_REQUIRED_LORE = ("id", "name", "rule")


class BibleError(ValueError):
    """The town bible is missing, malformed, or references an unknown id."""


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _require_fields(entry, fields, label: str, path: str):
    if not isinstance(entry, dict):
        raise BibleError(f"{path}: {label} must be an object, got {type(entry).__name__}")
    for name in fields:
        if name not in entry:
            raise BibleError(f"{path}: {label} is missing required field '{name}'")


def _check_ids(entries, kind: str, path: str) -> dict:
    by_id = {}
    for entry in entries:
        entry_id = entry["id"]
        if not _nonempty_str(entry_id):
            raise BibleError(f"{path}: {kind} has an empty or non-string id: {entry_id!r}")
        if entry_id in by_id:
            raise BibleError(f"{path}: duplicate {kind} id '{entry_id}'")
        by_id[entry_id] = entry
    return by_id


@dataclass
class Bible:
    path: str
    town: dict
    dog_name_value: str
    characters: dict = field(default_factory=dict)
    locations: dict = field(default_factory=dict)
    lore: list = field(default_factory=list)
    continuity: list = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    def percentage(self, char_id: str):
        return self.raw.get("percentages", {}).get(char_id)

    def character(self, char_id: str) -> dict:
        if char_id not in self.characters:
            raise BibleError(f"unknown character id '{char_id}' (bible: {self.path})")
        return self.characters[char_id]

    def location(self, loc_id: str) -> dict:
        if loc_id not in self.locations:
            raise BibleError(f"unknown location id '{loc_id}' (bible: {self.path})")
        return self.locations[loc_id]

    def cast_ids(self) -> list[str]:
        return list(self.characters)

    def location_ids(self) -> list[str]:
        return list(self.locations)

    def style_block(self) -> str:
        return self.town["style_block"]

    def dog_name(self) -> str:
        return self.dog_name_value

    def lore_hooks(self) -> list[dict]:
        return list(self.lore)

    def continuity_facts(self) -> list:
        return list(self.continuity)


def load_bible(path: str | None = None) -> Bible:
    path = settings.resolve_path(path or settings.town_bible_file())
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError as e:
        raise BibleError(f"town bible not found: {path}") from e
    except json.JSONDecodeError as e:
        raise BibleError(f"town bible is not valid JSON: {path}: {e}") from e

    _require_fields(data, _REQUIRED_TOP, "bible", path)

    town = data["town"]
    _require_fields(town, ("name", "style_block"), "town", path)
    if not _nonempty_str(town["style_block"]):
        raise BibleError(f"{path}: town.style_block must be a non-empty string")

    dog_name = data["dog_name"]
    if not _nonempty_str(dog_name) or DOG_NAME_TOKEN in dog_name:
        raise BibleError(f"{path}: dog_name must be a non-empty string, got {dog_name!r}")

    for key in ("characters", "locations", "lore_hooks"):
        if not isinstance(data[key], list) or not data[key]:
            raise BibleError(f"{path}: '{key}' must be a non-empty list")

    characters = []
    for i, raw in enumerate(data["characters"]):
        label = f"character #{i + 1} ({raw.get('id', '?') if isinstance(raw, dict) else '?'})"
        _require_fields(raw, _REQUIRED_CHARACTER, label, path)
        for name in ("id", "name", "role", "identity_string"):
            if not _nonempty_str(raw[name]):
                raise BibleError(f"{path}: {label} field '{name}' must be a non-empty string")
        never = raw["never_list"]
        if not isinstance(never, list) or not never or not all(_nonempty_str(x) for x in never):
            raise BibleError(f"{path}: {label} field 'never_list' must be a non-empty list of strings")
        char = dict(raw)
        char["never_list"] = list(never)
        for name in ("name", "identity_string"):
            char[name] = char[name].replace(DOG_NAME_TOKEN, dog_name)
        characters.append(char)

    locations = []
    for i, raw in enumerate(data["locations"]):
        label = f"location #{i + 1} ({raw.get('id', '?') if isinstance(raw, dict) else '?'})"
        _require_fields(raw, _REQUIRED_LOCATION, label, path)
        for name in _REQUIRED_LOCATION:
            if not _nonempty_str(raw[name]):
                raise BibleError(f"{path}: {label} field '{name}' must be a non-empty string")
        locations.append(dict(raw))

    lore = []
    for i, raw in enumerate(data["lore_hooks"]):
        label = f"lore hook #{i + 1} ({raw.get('id', '?') if isinstance(raw, dict) else '?'})"
        _require_fields(raw, _REQUIRED_LORE, label, path)
        lore.append(dict(raw))
    _check_ids(lore, "lore hook", path)

    continuity = data.get("continuity_facts", [])
    if not isinstance(continuity, list):
        raise BibleError(f"{path}: continuity_facts must be a list")

    bible = Bible(
        path=path,
        town=dict(town),
        dog_name_value=dog_name,
        characters=_check_ids(characters, "character", path),
        locations=_check_ids(locations, "location", path),
        lore=lore,
        continuity=list(continuity),
        raw=data,
    )
    for char in bible.characters.values():
        for name in ("name", "identity_string"):
            if DOG_NAME_TOKEN in char[name]:
                raise BibleError(f"{path}: character '{char['id']}' still contains {DOG_NAME_TOKEN} in '{name}'")
    return bible


@lru_cache(maxsize=1)
def default_bible() -> Bible:
    return load_bible()


def character(char_id: str) -> dict:
    return default_bible().character(char_id)


def location(loc_id: str) -> dict:
    return default_bible().location(loc_id)


def cast_ids() -> list[str]:
    return default_bible().cast_ids()


def style_block() -> str:
    return default_bible().style_block()


def dog_name() -> str:
    return default_bible().dog_name()


def lore_hooks() -> list[dict]:
    return default_bible().lore_hooks()


def continuity_facts() -> list:
    return default_bible().continuity_facts()
