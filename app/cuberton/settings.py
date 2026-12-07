"""Typed accessors for the ``[cuberton]`` config section.

This is the only module in the package that reads ``config.cuberton``.
"""

from app.config import config

_DEFAULTS = {
    "enabled": True,
    "voice_name": "kokoro:am_adam",
    "voice_rate": 1.05,
    "episodes_file": "cuberton_episodes.json",
    "town_bible_file": "cuberton_town_bible.json",
    "assets_dir": "assets/cuberton",
    "output_dir": "storage/cuberton/output",
    "caption_style": "yellow",
    "bed_file": "",
    # Paste 6: voice pace
    "voice_rate_slow": 0.95,
    # Research pacing (Aidan, Dec 4): slow "In this town," then trend speed.
    "slow_open_pause": 0.4,
    "slow_open_pause_max": 0.6,
    "line_gap": 0.15,
    "twist_pause": 0.35,
    # Voice polish on the joined narration (research thread, Dec 4). "" = off.
    "narration_fx": "highpass=f=80,equalizer=f=3000:t=q:w=1:g=2,"
                    "acompressor=threshold=-18dB:ratio=3:attack=5:release=80:makeup=3,deesser=i=0.3",
    # separate: "In this town," synthesized alone; sentence_cut: the whole first sentence at the
    # slow rate, cut after the slow phrase (Kokoro is weak on very short inputs).
    "slow_open_mode": "separate",
    "hook_by_seconds": 3.0,
    "words_town": [170, 200],
    "words_slow": [110, 150],
    # Paste 7: read-only analytics
    "youtube_channel_id": "",
    "youtube_api_key": "",
    # Paste 11: automatic shot renderer
    "render_engine": "eevee",
    "render_samples": 16,
    "render_fps": 30,
    "render_scale": 1.0,
    "shot_padding": 1.0,
    "preview_engine": "workbench",
    # Paste 12: finished look
    "caption_y_pct": 66,  # v2: word center at 66% of frame height
    "caption_highlight": "#E8FF45",  # v2: lime-yellow fill
    "caption_chunk": "word",
    "cut_pace": 1.75,  # Goopie-Motion-Specs v2: mean shot 1.6-1.9 s (measured over 210 shots)
    "cut_whoosh": "gags",
    "stat_card_y": 300,
    "room_tone_file": "",
    # Paste 6/HUSS: the series chant file; per-episode "chant": true turns it on.
    "chant_file": "assets/cuberton/sfx/huss_chant_v4.mp3",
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


def voice_rate_slow() -> float:
    return float(_get("voice_rate_slow"))


def slow_open_pause() -> float:
    return float(_get("slow_open_pause"))


def slow_open_pause_max() -> float:
    return float(_get("slow_open_pause_max"))


def line_gap() -> float:
    """Silence between narration lines (no dead air beyond this)."""
    return float(_get("line_gap"))


def narration_fx() -> str:
    return str(_get("narration_fx") or "").strip()


def slow_open_mode() -> str:
    v = str(_get("slow_open_mode") or "separate").strip().lower()
    return v if v in ("separate", "sentence_cut") else "separate"


def twist_pause() -> float:
    """One optional pause before the twist beat (a beat with "twist": true)."""
    return float(_get("twist_pause"))


def hook_by_seconds() -> float:
    """The rule line must be fully spoken by this time."""
    return float(_get("hook_by_seconds"))


def word_range(pace: str) -> tuple[int, int]:
    lo, hi = _get("words_slow" if pace == "slow" else "words_town")
    return int(lo), int(hi)


def youtube_channel_id() -> str:
    return str(_get("youtube_channel_id") or "").strip()


def youtube_api_key() -> str:
    return str(_get("youtube_api_key") or "").strip()


def render_engine() -> str:
    """eevee (the house look) or workbench (a fast flat preview)."""
    return str(_get("render_engine")).strip().lower()


def render_samples() -> int:
    return int(_get("render_samples"))


def render_fps() -> int:
    """Frames Blender renders per second; the encoder always writes 30 fps (held frames)."""
    return int(_get("render_fps"))


def render_scale() -> float:
    """1.0 = 1080x1920. 0.5 renders 540x960 and upscales (slow machines)."""
    return float(_get("render_scale"))


def preview_engine() -> str:
    """--preview renders with this engine: workbench (fast flat, for checking the story) or eevee."""
    return str(_get("preview_engine") or "workbench").strip().lower()


def shot_padding() -> float:
    """Extra seconds rendered after each shot (handles for re-cutting). 0 on slow machines."""
    return float(_get("shot_padding"))


def caption_y_pct() -> float:
    return float(_get("caption_y_pct"))


def caption_highlight() -> str:
    return str(_get("caption_highlight"))


def cut_pace() -> float:
    """Target seconds per clip; long beats get extra coverage cuts (0 turns it off). The newest hits cut about
    once a second."""
    try:
        return max(0.0, float(_get("cut_pace")))
    except (TypeError, ValueError):
        return 1.75


def caption_chunk() -> str:
    """word (default, the Drizzle look): one bubbly yellow word at a time; phrase: 2-4 word chunks."""
    v = str(_get("caption_chunk")).lower()
    return v if v in ("word", "phrase") else "word"


def cut_whoosh() -> str:
    """gags (default): a soft whoosh on cuts into punch shots; all: every cut; off."""
    v = _get("cut_whoosh")
    if v is True:
        return "all"
    if v in (False, None, ""):
        return "off"
    v = str(v).strip().lower()
    return v if v in ("gags", "all", "off") else "gags"


def stat_card_y() -> int:
    """Top edge of the stat card in px; 300 or lower keeps it out from under the Reels top bar."""
    return int(_get("stat_card_y"))


def room_tone_file() -> str:
    return str(_get("room_tone_file") or "").strip()


def chant_file() -> str:
    """The series chant (HUSS). Swappable: point this at any file."""
    return str(_get("chant_file") or "").strip()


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
