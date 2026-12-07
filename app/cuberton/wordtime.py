"""Word timings straight from the voice model (no speech recognition needed).

Kokoro predicts how long every phoneme lasts before it makes the sound. The stock ONNX export hides that
output, so `timed_model()` writes a copy that also returns it (the graph's own `/encoder/Round` durations,
exposed as `duration`, the name kokoro-onnx looks for). Re-synthesizing a line with the same voice and speed
gives the same audio, and the phoneme edges then say where each word starts and ends.

Aidan, Dec 4: the captions were "a whole word behind" with line-proportional guesses. This replaces them.
"""

import os
import re

from loguru import logger

STOCK_MODEL = os.environ.get("CUBERTON_KOKORO_MODEL", "/opt/kokoro/kokoro-v1.0.onnx")
VOICES = os.environ.get("CUBERTON_KOKORO_VOICES", "/opt/kokoro/voices-v1.0.bin")
_TTS = None


def timed_model(cache_dir: str) -> str | None:
    """Path to the duration-exposing copy of the Kokoro model (made once). None when it can't be made."""
    out = os.path.join(cache_dir, "kokoro-v1.0-timed.onnx")
    if os.path.isfile(out):
        return out
    if not os.path.isfile(STOCK_MODEL):
        return None
    try:
        import onnx
    except ImportError:
        logger.warning("onnx is not installed; word timings fall back to line-proportional")
        return None
    m = onnx.load(STOCK_MODEL)
    names = {o for n in m.graph.node for o in n.output}
    if "/encoder/Round_output_0" not in names:
        logger.warning("this Kokoro export has no /encoder/Round node; no word timings")
        return None
    m.graph.node.append(onnx.helper.make_node("Identity", ["/encoder/Round_output_0"], ["duration"],
                                              name="cuberton_expose_duration"))
    m.graph.output.append(onnx.helper.make_tensor_value_info("duration", onnx.TensorProto.FLOAT, None))
    os.makedirs(cache_dir, exist_ok=True)
    onnx.save(m, out)
    return out


def _tts(cache_dir: str):
    global _TTS
    if _TTS is None:
        path = timed_model(cache_dir)
        if path is None:
            return None
        from kokoro_onnx import Kokoro

        _TTS = Kokoro(path, VOICES)
        if not _TTS.has_timings:
            _TTS = None
    return _TTS


PUNCT = re.compile(r"^[\s.,!?;:…\"'()\-—–]+$")


def word_fractions(text: str, voice: str, speed: float, cache_dir: str) -> list[tuple[float, float]] | None:
    """(start, end) of each whitespace word of `text` as fractions of the spoken span (first sound to last).
    None when timings are unavailable or the phonemes don't split into the same number of words."""
    tts = _tts(cache_dir)
    if tts is None or not text.strip():
        return None
    try:
        _audio, _sr, spoken = tts.create_timed(text, voice=voice, speed=float(speed))
    except Exception as e:  # timings are a nicety; never fail a build on them
        logger.warning(f"kokoro timings failed ({type(e).__name__}: {e})")
        return None
    words, cur = [], []
    for t in spoken:
        if t.phoneme == " ":
            if cur:
                words.append(cur)
            cur = []
        elif not PUNCT.match(t.phoneme):
            cur.append(t)
    if cur:
        words.append(cur)
    want = len(text.split())
    if len(words) != want or not words:
        logger.warning(f"kokoro timings: {len(words)} spoken words vs {want} written in {text[:40]!r}; skipped")
        return None
    t0, t1 = words[0][0].start, words[-1][-1].end
    span = max(1e-6, t1 - t0)
    return [((w[0].start - t0) / span, (w[-1].end - t0) / span) for w in words]
