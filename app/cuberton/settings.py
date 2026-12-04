"""Typed accessors for the ``[cuberton]`` config section.

This is the only module in the package that reads ``config.cuberton``.
"""

from app.config import config

_DEFAULTS = {
    "enabled": True,
    "voice_name": "kokoro:am_adam",
    "voice_rate": 1.3,
    "episodes_file": "cuberton_episodes.json",
    "town_bible_file": "cuberton_town_bible.json",
    "assets_dir": "assets/cuberton",
    "output_dir": "storage/cuberton/output",
    "caption_style": "yellow",
    "bed_file": "",
}


def _get(key: str):
    return config.cuberton.get(key, _DEFAULTS[key])


def _bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def enabled() -> bool:
    return _bool(_get("enabled"))


def voice_name() -> str:
    return str(_get("voice_name"))


def voice_rate() -> float:
    return float(_get("voice_rate"))


def episodes_file() -> str:
    return str(_get("episodes_file"))


def town_bible_file() -> str:
    return str(_get("town_bible_file"))


def assets_dir() -> str:
    return str(_get("assets_dir"))


def output_dir() -> str:
    return str(_get("output_dir"))


def caption_style() -> str:
    return str(_get("caption_style"))


def bed_file() -> str:
    """Optional music bed; empty (the default) means no music input at all."""
    return str(_get("bed_file") or "").strip()


def resolve_path(path: str) -> str:
    """Resolve a config path relative to the project root (absolute paths pass through)."""
    import os

    from app import paths

    if os.path.isabs(path):
        return path
    return os.path.join(str(paths.runtime_root()), path)


# The [kokoro] section belongs to the shared voice service; these read it the
# same way app/services/voice.py does, so the package still has one config reader.
def kokoro_base_url() -> str:
    return (config.kokoro.get("base_url", "") or "").strip().rstrip("/")


def kokoro_api_key() -> str:
    return config.kokoro.get("api_key", "") or ""
