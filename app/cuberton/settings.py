"""Typed accessors for the ``[cuberton]`` config section.

This is the only module in the package that reads ``config.cuberton``.
"""

from app.config import config

_DEFAULTS = {
    "enabled": True,
    "voice_name": "kokoro:am_adam",
    "voice_rate": 1.3,
    "video_provider": "",
    "episodes_file": "cuberton_episodes.json",
    "town_bible_file": "cuberton_town_bible.json",
    "assets_dir": "assets/cuberton",
    "output_dir": "storage/cuberton/output",
    "caption_style": "yellow",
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


def video_provider() -> str:
    return str(_get("video_provider"))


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


def resolve_path(path: str) -> str:
    """Resolve a config path relative to the project root (absolute paths pass through)."""
    import os

    from app import paths

    if os.path.isabs(path):
        return path
    return os.path.join(str(paths.runtime_root()), path)
