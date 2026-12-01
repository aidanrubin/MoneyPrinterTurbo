"""Free narrator voice for shorts: Edge TTS when reachable, else local Kokoro.

Both are $0. Edge TTS is the project's default free voice but needs a
WebSocket to Microsoft's endpoint; Kokoro (hexgrad/Kokoro-82M, Apache-2.0)
runs fully offline on CPU via ``kokoro-onnx``.

Each call returns mono float32 samples at ``SAMPLE_RATE`` plus per-word
timings (seconds, relative to the returned clip) for word-by-word captions.
"""

from __future__ import annotations

import asyncio
import io
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from loguru import logger

SAMPLE_RATE = 24000

KOKORO_DIR_ENV = "SHORTS_KOKORO_DIR"
DEFAULT_KOKORO_DIR = Path(__file__).resolve().parents[2] / "models" / "kokoro"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Speech:
    samples: np.ndarray
    words: list[Word]

    @property
    def duration(self) -> float:
        return len(self.samples) / SAMPLE_RATE


class TTSUnavailable(RuntimeError):
    pass


def kokoro_dir() -> Path:
    return Path(os.environ.get(KOKORO_DIR_ENV) or DEFAULT_KOKORO_DIR)


def kokoro_ready() -> bool:
    d = kokoro_dir()
    return all((d / f).is_file() for f in KOKORO_FILES)


@lru_cache(maxsize=1)
def _kokoro():
    try:
        from kokoro_onnx import Kokoro
    except ImportError as e:  # pragma: no cover - depends on optional dep
        raise TTSUnavailable("kokoro-onnx is not installed (pip install kokoro-onnx)") from e
    if not kokoro_ready():
        raise TTSUnavailable(
            f"Kokoro model files missing in {kokoro_dir()}. Download "
            + " and ".join(KOKORO_URL + f for f in KOKORO_FILES)
            + f" (free, Apache-2.0) or set {KOKORO_DIR_ENV}."
        )
    d = kokoro_dir()
    return Kokoro(str(d / KOKORO_FILES[0]), str(d / KOKORO_FILES[1]))


def _trim(samples: np.ndarray, threshold: float = 0.01, pad: float = 0.03) -> np.ndarray:
    idx = np.nonzero(np.abs(samples) > threshold)[0]
    if len(idx) == 0:
        return samples
    p = int(pad * SAMPLE_RATE)
    return samples[max(0, idx[0] - p) : min(len(samples), idx[-1] + p)]


def _resample(samples: np.ndarray, sr: int) -> np.ndarray:
    if sr == SAMPLE_RATE:
        return samples.astype(np.float32)
    n = int(round(len(samples) * SAMPLE_RATE / sr))
    x_old = np.linspace(0, 1, len(samples), endpoint=False)
    x_new = np.linspace(0, 1, n, endpoint=False)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def _speech_regions(samples: np.ndarray) -> list[tuple[float, float]]:
    """Voiced regions separated by pauses >= 90 ms (roughly word groups)."""
    hop = int(0.01 * SAMPLE_RATE)
    n = len(samples) // hop
    if n == 0:
        return [(0.0, len(samples) / SAMPLE_RATE)]
    env = np.sqrt(np.mean(samples[: n * hop].reshape(n, hop) ** 2, axis=1))
    voiced = env > max(0.012, env.max() * 0.06)
    regions, start, silent = [], None, 0
    for i, v in enumerate(voiced):
        if v:
            if start is None:
                start = i
            silent = 0
        elif start is not None:
            silent += 1
            if silent >= 9:
                regions.append((start * 0.01, (i - silent + 1) * 0.01))
                start, silent = None, 0
    if start is not None:
        regions.append((start * 0.01, n * 0.01))
    return regions or [(0.0, len(samples) / SAMPLE_RATE)]


def _weight(word: str) -> float:
    core = re.sub(r"[^A-Za-z0-9']", "", word)
    vowels = len(re.findall(r"[aeiouyAEIOUY]+", core)) or 1
    return 0.6 + 0.35 * vowels + 0.04 * len(core)


def estimate_word_times(text: str, samples: np.ndarray) -> list[Word]:
    """Spread words over the voiced audio.

    Words are split at punctuation into phrases; phrases are matched to the
    voiced regions (pauses) when the counts line up, which keeps captions
    locked to the speech after commas and full stops.
    """
    words = text.split()
    if not words:
        return []
    total = len(samples) / SAMPLE_RATE
    regions = _speech_regions(samples)

    phrases: list[list[str]] = [[]]
    for w in words:
        phrases[-1].append(w)
        if re.search(r"[,.!?;:…]$", w):
            phrases.append([])
    phrases = [p for p in phrases if p]

    def spread(ws: list[str], a: float, b: float) -> list[Word]:
        weights = [_weight(w) for w in ws]
        tot = sum(weights)
        out, t = [], a
        for w, wt in zip(ws, weights):
            d = (b - a) * wt / tot
            out.append(Word(w, t, t + d))
            t += d
        return out

    if len(regions) == len(phrases):
        result = []
        for p, (a, b) in zip(phrases, regions):
            result += spread(p, a, b)
        return result
    a = regions[0][0]
    b = regions[-1][1] if regions else total
    return spread(words, a, b)


def _kokoro_say(text: str, voice: str, speed: float) -> Speech:
    k = _kokoro()
    samples, sr = k.create(text, voice=voice, speed=speed, lang="en-us")
    samples = _trim(_resample(np.asarray(samples, dtype=np.float32), sr))
    return Speech(samples, estimate_word_times(text, samples))


def _edge_say(text: str, voice: str, rate: str) -> Speech:
    import edge_tts
    from pydub import AudioSegment

    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None

    async def run():
        comm = edge_tts.Communicate(text, voice, rate=rate, proxy=proxy, boundary="WordBoundary")
        audio = bytearray()
        bounds = []
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                s = chunk["offset"] / 1e7
                bounds.append(Word(chunk["text"], s, s + chunk["duration"] / 1e7))
        return bytes(audio), bounds

    audio, bounds = asyncio.run(asyncio.wait_for(run(), timeout=30))
    seg = AudioSegment.from_file(io.BytesIO(audio), format="mp3").set_channels(1)
    raw = np.array(seg.get_array_of_samples(), dtype=np.float32) / (2 ** (8 * seg.sample_width - 1))
    samples = _resample(raw, seg.frame_rate)
    # Re-attach punctuation from the script so captions read naturally.
    script_words = text.split()
    if len(script_words) == len(bounds):
        bounds = [Word(sw, b.start, b.end) for sw, b in zip(script_words, bounds)]
    return Speech(samples, bounds)


class Narrator:
    """Picks the engine once, then voices every line with it (one voice per video)."""

    def __init__(self, voice_cfg: dict):
        self.cfg = voice_cfg
        self.engine = None

    def _pick(self) -> str:
        engine = self.cfg.get("engine", "auto")
        if engine in ("edge", "auto"):
            try:
                _edge_say("Test.", self.cfg["edge_voice"], self.cfg["edge_rate"])
                return "edge"
            except Exception as e:
                if engine == "edge":
                    raise TTSUnavailable(f"Edge TTS unreachable: {type(e).__name__}: {e}") from e
                logger.info(f"Edge TTS unreachable ({type(e).__name__}); using local Kokoro")
        _kokoro()
        return "kokoro"

    def say(self, text: str, speed_scale: float = 1.0) -> Speech:
        if self.engine is None:
            self.engine = self._pick()
            logger.info(f"narrator engine: {self.engine}")
        if self.engine == "edge":
            return _edge_say(text, self.cfg["edge_voice"], self.cfg["edge_rate"])
        return _kokoro_say(
            text, self.cfg["kokoro_voice"], float(self.cfg["kokoro_speed"]) * speed_scale
        )
