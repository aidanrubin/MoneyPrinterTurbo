"""Voiceover stage: narration and chant audio through the Kokoro server route.

The voice and rate come only from settings (config). The ``kokoro:`` prefix
is required: in app/services/voice.py an unrecognized voice name silently
falls through to Edge TTS, so this module refuses anything else and checks
the Kokoro server before any synthesis.
"""

import os
import subprocess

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


def rate_for(episode: dict | None) -> float:
    """Paste 6: the episode's pace picks the rate; never hard-coded."""
    if episode and episode.get("pace", "town") == "slow":
        return settings.voice_rate_slow()
    return settings.voice_rate()


def _synthesize(text: str, voice_file: str, label: str, rate: float | None = None) -> float:
    from app.services import voice

    os.makedirs(os.path.dirname(voice_file), exist_ok=True)
    if os.path.exists(voice_file):
        os.remove(voice_file)
    sub_maker = voice.tts(
        text=text,
        voice_name=settings.voice_name(),
        voice_rate=settings.voice_rate() if rate is None else rate,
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


# ---------------------------------------------------------------- audio helpers

def _ffmpeg() -> str:
    import shutil

    path = shutil.which("ffmpeg")
    if not path:
        raise VoiceoverError("ffmpeg not found on PATH")
    return path


def _run(cmd: list[str], label: str):
    import subprocess

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise VoiceoverError(f"ffmpeg {label} failed: {proc.stderr.strip()[-800:]}")


def join_audio(pieces: list, out_path: str) -> float:
    """Concatenate audio files and silences into one 48 kHz mono file.

    pieces: file paths (str) and silence lengths in seconds (float)."""
    from app.services import voice

    args, labels = [], []
    for i, piece in enumerate(pieces):
        if isinstance(piece, (int, float)):
            if piece <= 0:
                continue
            args += ["-f", "lavfi", "-t", f"{piece:.3f}", "-i", "anullsrc=r=48000:cl=mono"]
        else:
            args += ["-i", piece]
        labels.append(len(labels))
    chains = [f"[{k}:a]aformat=sample_rates=48000:channel_layouts=mono[a{k}]" for k in labels]
    graph = ";".join(chains + ["".join(f"[a{k}]" for k in labels) + f"concat=n={len(labels)}:v=0:a=1[out]"])
    codec = ["-c:a", "libmp3lame", "-b:a", "192k"] if out_path.endswith(".mp3") else ["-c:a", "pcm_s16le"]
    _run([_ffmpeg(), "-v", "error", "-y", *args, "-filter_complex", graph, "-map", "[out]", *codec, out_path], "join")
    return float(voice.get_audio_duration(out_path))


def apply_narration_fx(path: str, chain: str | None = None) -> str:
    """Run the narration polish chain in place (settings.narration_fx); "" leaves the file alone."""
    chain = settings.narration_fx() if chain is None else chain
    if not chain:
        return path
    tmp = path + ".fx" + os.path.splitext(path)[1]
    codec = ["-c:a", "libmp3lame", "-b:a", "192k"] if path.endswith(".mp3") else ["-c:a", "pcm_s16le"]
    _run([_ffmpeg(), "-v", "error", "-y", "-i", path, "-af", chain, "-ar", "48000", "-ac", "1", *codec, tmp],
         "narration fx")
    os.replace(tmp, path)
    return path


def _silences(path: str, noise_db: float = -40.0, min_d: float = 0.06) -> list[tuple[float, float]]:
    proc = subprocess.run([_ffmpeg(), "-hide_banner", "-nostats", "-i", path, "-af",
                           f"silencedetect=noise={noise_db}dB:d={min_d}", "-f", "null", "-"],
                          capture_output=True, text=True)
    out, start = [], None
    for line in proc.stderr.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            out.append((start, float(line.split("silence_end:")[1].split()[0])))
            start = None
    return out


def _cut_audio(in_path: str, out_path: str, start: float, end: float | None) -> float:
    args = ["-ss", f"{start:.3f}"] + (["-to", f"{end:.3f}"] if end is not None else [])
    _run([_ffmpeg(), "-v", "error", "-y", "-i", in_path, *args, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
          out_path], "cut")
    trim_silence(out_path, out_path + ".t.wav")
    return _replace(out_path + ".t.wav", out_path)


def _replace(src: str, dst: str) -> float:
    from app.services import voice

    os.replace(src, dst)
    return float(voice.get_audio_duration(dst))


def slow_open_sentence_cut(phrase: str, rest: str, out_open: str, out_rest_slow: str | None = None) -> float:
    """Render "<phrase> <first sentence of rest>" at the slow rate and keep only the phrase,
    cut at the pause nearest the phrase's share of the text. Returns the phrase's seconds."""
    first = rest.split(". ")[0] if rest else ""
    text = f"{phrase} {first}".strip()
    raw = out_open + ".sent.mp3"
    _synthesize(text, raw, "slow open sentence", settings.voice_rate_slow())
    full = out_open + ".sent.wav"
    dur = trim_silence(raw, full)
    os.remove(raw)
    guess = dur * len(phrase) / max(1, len(text))
    gaps = [g for g in _silences(full) if 0.2 < g[0] < dur - 0.1]
    if gaps:
        cut = min(gaps, key=lambda g: abs(g[0] - guess))[0] + 0.02
    else:
        cut = guess
    d = _cut_audio(full, out_open, 0.0, cut)
    os.remove(full)
    return d


def trim_silence(in_path: str, out_path: str) -> float:
    """Trim the TTS server's leading/trailing silence so line gaps are exact."""
    from app.services import voice

    f = ("silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.02,"
         "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,areverse")
    _run([_ffmpeg(), "-v", "error", "-y", "-i", in_path, "-af", f, "-ar", "48000", "-ac", "1",
          "-c:a", "pcm_s16le", out_path], "trim")
    return float(voice.get_audio_duration(out_path))


# ---------------------------------------------------------------- narration

def slow_open_parts(text: str, episode: dict) -> tuple[str, str] | None:
    """(slow phrase, rest) when the episode has slow_open; fails naming both strings
    when the text does not start with it."""
    phrase = (episode or {}).get("slow_open")
    if not phrase:
        return None
    if not text.startswith(phrase):
        raise VoiceoverError(f"the script must start with slow_open {phrase!r}, but starts with {text[:len(phrase) + 20]!r}")
    return phrase, text[len(phrase):].strip()


def slow_open_pause(episode: dict) -> float:
    pause = float(episode.get("slow_open_pause", settings.slow_open_pause()))
    if pause > settings.slow_open_pause_max():
        raise VoiceoverError(
            f"slow_open_pause {pause}s is over {settings.slow_open_pause_max()}s; that is dead air, refused")
    return pause


def render_line(text: str, out_wav: str, episode: dict) -> dict:
    """One narration line as a trimmed wav; a slow_open line is two parts plus a pause."""
    rate = rate_for(episode)
    parts = slow_open_parts(text, episode)
    tmp = out_wav + ".raw.mp3"
    if not parts:
        _synthesize(text, tmp, f"line {os.path.basename(out_wav)}", rate)
        duration = trim_silence(tmp, out_wav)
        os.remove(tmp)
        return {"file": out_wav, "duration": duration, "rate": rate, "parts": None}
    phrase, rest = parts
    pause = slow_open_pause(episode)
    a, b = out_wav + ".open.wav", out_wav + ".rest.wav"
    if settings.slow_open_mode() == "sentence_cut":
        da = slow_open_sentence_cut(phrase, rest, a)
    else:
        _synthesize(phrase, tmp, "slow open", settings.voice_rate_slow())
        da = trim_silence(tmp, a)
    pieces = [a, pause]
    db = 0.0
    if rest:
        _synthesize(rest, tmp, "line after the slow open", rate)
        db = trim_silence(tmp, b)
        pieces.append(b)
    duration = join_audio(pieces, out_wav)
    if os.path.exists(tmp):
        os.remove(tmp)
    return {"file": out_wav, "duration": duration, "rate": rate,
            "parts": {"mode": settings.slow_open_mode(), "slow_open": phrase, "slow_rate": settings.voice_rate_slow(), "slow_seconds": round(da, 3),
                      "pause": pause, "join_at": round(da + pause, 3), "rest": rest, "rest_seconds": round(db, 3)}}


def render_narration(script_text: str, work_dir: str, episode: dict | None = None) -> tuple[str, float]:
    """Schema 1: the whole script as one file at the episode's rate (Episode 1 renders
    exactly as before: one call at voice_rate). With slow_open, the slow phrase and the
    rest are rendered apart and joined with the pause."""
    audio_path = os.path.join(work_dir, "narration.mp3")
    rate = rate_for(episode)
    if episode and episode.get("slow_open"):
        info = render_line(script_text.replace("\n", " "), os.path.join(work_dir, "narration_parts.wav"), episode)
        duration = join_audio([info["file"]], audio_path)
        episode.setdefault("_voice", {})["slow_open"] = info["parts"]
    else:
        duration = _synthesize(script_text, audio_path, "narration", rate)
    words = len(script_text.split())
    if not MIN_NARRATION_SECONDS <= duration <= MAX_NARRATION_SECONDS:
        raise VoiceoverError(
            f"narration duration {duration:.2f}s is outside {MIN_NARRATION_SECONDS}-{MAX_NARRATION_SECONDS}s "
            f"for a {words}-word script at voice_rate {rate}: the rate or the script is wrong"
        )
    logger.info(f"narration: {duration:.2f}s for {words} words at rate {rate} -> {audio_path}")
    return audio_path, duration


# ---------------------------------------------------------------- chant (optional)

def chant_word(episode: dict) -> str:
    return (episode.get("chant_word") or "").strip()


def chant_text(episode: dict) -> str:
    word = chant_word(episode)
    return " ".join([f"{word}!"] * 3)


def chant_source(episode: dict) -> str | None:
    """The locked chant file to copy, if any. An episode's own chant_file wins; an
    episode with "chant": true uses the series chant ([cuberton] chant_file, HUSS)."""
    path = episode.get("chant_file") or (settings.chant_file() if episode.get("chant") is True else "")
    return settings.resolve_path(path) if path else None


def wants_chant(episode: dict) -> bool:
    return bool(chant_source(episode) or chant_word(episode)) and episode.get("chant") is not False


def render_chant(episode: dict, work_dir: str) -> str | None:
    """Optional. Locked chant files win (copied byte for byte, never re-rendered,
    so the climb survives). No chant -> None and no chant.mp3."""
    import shutil

    chant_path = os.path.join(work_dir, "chant.mp3")
    if os.path.exists(chant_path):
        os.remove(chant_path)
    if not wants_chant(episode):
        logger.info("chant: none")
        return None
    source = chant_source(episode)
    if source:
        if not os.path.isfile(source):
            raise VoiceoverError(f"chant file not found: {source}")
        shutil.copyfile(source, chant_path)
        logger.info(f"chant: locked file {source} -> {chant_path}")
        return chant_path
    duration = _synthesize(chant_text(episode), chant_path, "chant")
    logger.info(f"chant '{chant_text(episode)}': {duration:.2f}s -> {chant_path}")
    return chant_path
