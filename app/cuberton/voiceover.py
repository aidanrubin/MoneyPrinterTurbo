"""Voiceover stage: narration and chant audio through the Kokoro server route.

The voice and rate come only from settings (config). The ``kokoro:`` prefix
is required: in app/services/voice.py an unrecognized voice name silently
falls through to Edge TTS, so this module refuses anything else and checks
the Kokoro server before any synthesis.
"""

import os

import requests
from loguru import logger

from app.cuberton import settings

MIN_NARRATION_SECONDS = 50
MAX_NARRATION_SECONDS = 105
KOKORO_PREFIX = "kokoro:"


class VoiceoverError(RuntimeError):
    """Narration or chant audio could not be produced or failed a check."""


def _kokoro_voice_id() -> str:
    name = settings.voice_name()
    if not name.startswith(KOKORO_PREFIX) or not name[len(KOKORO_PREFIX):].strip():
        raise VoiceoverError(
            f"voice_name must be 'kokoro:<voice>' (anything else falls through to Edge TTS), got {name!r}"
        )
    return name[len(KOKORO_PREFIX):].strip()


def health_check() -> list[str]:
    """Require the Kokoro server to answer 200 and list the series voice."""
    voice_id = _kokoro_voice_id()
    base_url = settings.kokoro_base_url()
    if not base_url:
        raise VoiceoverError("[kokoro] base_url is empty in config.toml")
    endpoint = f"{base_url}/audio/voices"
    headers = {}
    if settings.kokoro_api_key():
        headers["Authorization"] = f"Bearer {settings.kokoro_api_key()}"

    try:
        response = requests.get(endpoint, headers=headers, timeout=10)
    except requests.RequestException as e:
        raise VoiceoverError(f"kokoro health check failed: GET {endpoint}: {type(e).__name__}: {e}") from e
    if response.status_code != 200:
        raise VoiceoverError(
            f"kokoro health check failed: GET {endpoint} returned HTTP {response.status_code}: {response.text[:500]}"
        )
    try:
        data = response.json()
    except ValueError as e:
        raise VoiceoverError(f"kokoro health check failed: GET {endpoint} returned non-JSON: {response.text[:500]}") from e

    listed = data.get("voices", []) if isinstance(data, dict) else data
    voices = []
    for entry in listed if isinstance(listed, list) else []:
        voice = entry.get("id") if isinstance(entry, dict) else entry
        if isinstance(voice, str):
            voices.append(voice)
    if voice_id not in voices:
        raise VoiceoverError(
            f"kokoro health check failed: '{voice_id}' is not in the voice list from GET {endpoint}: {voices}"
        )
    logger.info(f"kokoro health check passed: {endpoint} lists {voice_id} ({len(voices)} voices)")
    return voices


def _synthesize(text: str, voice_file: str, label: str) -> float:
    from app.services import voice

    os.makedirs(os.path.dirname(voice_file), exist_ok=True)
    if os.path.exists(voice_file):
        os.remove(voice_file)
    sub_maker = voice.tts(
        text=text,
        voice_name=settings.voice_name(),
        voice_rate=settings.voice_rate(),
        voice_file=voice_file,
    )
    if sub_maker is None:
        raise VoiceoverError(f"{label}: voice.tts returned no SubMaker for {voice_file}")
    if not os.path.isfile(voice_file) or os.path.getsize(voice_file) == 0:
        raise VoiceoverError(f"{label}: audio file is missing or empty: {voice_file}")
    duration = voice.get_audio_duration(voice_file)
    if not duration or duration <= 0:
        raise VoiceoverError(f"{label}: measured duration is {duration} for {voice_file}")
    return float(duration)


def render_narration(script_text: str, work_dir: str) -> tuple[str, float]:
    audio_path = os.path.join(work_dir, "narration.mp3")
    duration = _synthesize(script_text, audio_path, "narration")
    words = len(script_text.split())
    if not MIN_NARRATION_SECONDS <= duration <= MAX_NARRATION_SECONDS:
        raise VoiceoverError(
            f"narration duration {duration:.2f}s is outside {MIN_NARRATION_SECONDS}-{MAX_NARRATION_SECONDS}s "
            f"for a {words}-word script at voice_rate {settings.voice_rate()}: the rate or the script is wrong"
        )
    logger.info(f"narration: {duration:.2f}s for {words} words -> {audio_path}")
    return audio_path, duration


def chant_text(episode: dict) -> str:
    word = episode["chant_word"].strip()
    return " ".join([f"{word}!"] * 3)


def render_chant(episode: dict, work_dir: str) -> str:
    chant_path = os.path.join(work_dir, "chant.mp3")
    duration = _synthesize(chant_text(episode), chant_path, "chant")
    logger.info(f"chant '{chant_text(episode)}': {duration:.2f}s -> {chant_path}")
    return chant_path
