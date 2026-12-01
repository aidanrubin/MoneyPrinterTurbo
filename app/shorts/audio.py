"""Soundtrack + timeline for a short.

Voices every line, lays out the beats in time, synthesizes all sound effects
(click track, inhale sizzle, cloud whoosh, charge beeps, news sting) from
scratch with numpy, and mixes one mono WAV. No audio assets are downloaded,
so there is nothing to license.

The returned timeline is the contract with the 3D renderer and the overlay
compositor (see ``timeline.json`` in the work dir).
"""

from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

from app.shorts.spec import Spec
from app.shorts.tts import SAMPLE_RATE, Narrator, Speech

SR = SAMPLE_RATE
TICK_INTERVAL = 0.5  # 120 BPM soft metronome
GAP = 0.18  # breath between lines


def _t(n: float) -> int:
    return int(round(n * SR))


# ---------------------------------------------------------------- SFX synthesis
_rng = np.random.default_rng(7)


def _env(n: int, attack: float, release: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    r = np.exp(-t / max(release, 1e-4))
    return a * r


def _fast_lowpass(x: np.ndarray, cutoff: float, passes: int = 2) -> np.ndarray:
    # moving-average approximation, fine for noise shaping
    k = max(1, int(SR / (cutoff * 2.2)))
    kernel = np.ones(k) / k
    for _ in range(passes):
        x = np.convolve(x, kernel, mode="same")
    return x


def tick() -> np.ndarray:
    n = _t(0.035)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * 2900 * t) * np.exp(-t / 0.004)
    click = _rng.standard_normal(n) * np.exp(-t / 0.0015) * 0.5
    wood = np.sin(2 * np.pi * 1250 * t) * np.exp(-t / 0.009) * 0.5
    return (body + click + wood).astype(np.float32)


def inhale(dur: float) -> np.ndarray:
    n = _t(dur)
    noise = _fast_lowpass(_rng.standard_normal(n), 4500) - _fast_lowpass(_rng.standard_normal(n), 900) * 0.3
    t = np.linspace(0, 1, n)
    crackle = (_rng.random(n) > 0.9985) * _rng.standard_normal(n) * 2.0
    env = t**1.5 * (1 - np.clip((t - 0.92) / 0.08, 0, 1))
    return ((noise * 0.9 + crackle) * env).astype(np.float32)


def whoosh(dur: float, depth: float) -> np.ndarray:
    """Exhale/cloud bloom. ``depth`` 0..1 makes it longer and lower."""
    n = _t(dur)
    raw = _rng.standard_normal(n)
    lo = _fast_lowpass(raw, 2600 - 1900 * depth)
    t = np.linspace(0, 1, n)
    env = np.clip(t / 0.05, 0, 1) * (1 - t) ** (1.2 + depth)
    rumble = np.sin(2 * np.pi * (55 - 20 * depth) * np.arange(n) / SR) * depth * 0.6
    return ((lo * 2.2 + rumble) * env).astype(np.float32)


def beep(freq: float, dur: float) -> np.ndarray:
    n = _t(dur)
    t = np.arange(n) / SR
    return (np.sign(np.sin(2 * np.pi * freq * t)) * 0.3 * _env(n, 0.002, dur / 3)).astype(np.float32)


def news_sting() -> np.ndarray:
    out = np.zeros(_t(1.0), dtype=np.float32)
    for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
        n = _t(0.5)
        t = np.arange(n) / SR
        tone = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * _env(n, 0.005, 0.25)
        s = _t(i * 0.12)
        out[s : s + n] += tone[: len(out) - s] * 0.35
    return out


def _normalize(x: np.ndarray, peak: float) -> np.ndarray:
    m = np.max(np.abs(x)) or 1.0
    return x * (peak / m)


def _shout(speech: Speech) -> np.ndarray:
    """Punchier, slightly saturated version of the narrator's shout."""
    x = _normalize(speech.samples, 1.0)
    x = np.tanh(x * 2.4) / np.tanh(2.4)
    return x.astype(np.float32)


# ---------------------------------------------------------------- timeline
class _Track:
    def __init__(self):
        self.buf = np.zeros(_t(200), dtype=np.float32)

    def add(self, at: float, clip: np.ndarray, gain: float = 1.0):
        s = _t(at)
        e = s + len(clip)
        if e > len(self.buf):
            self.buf = np.concatenate([self.buf, np.zeros(e - len(self.buf) + _t(10), np.float32)])
        self.buf[s:e] += clip * gain


def build(spec: Spec, workdir: Path, fps: int = 30) -> dict:
    """Voice the script, mix the soundtrack and write timeline.json + mix.wav."""
    workdir.mkdir(parents=True, exist_ok=True)
    narrator = Narrator(spec.voice)
    voice = _Track()
    sfx = _Track()
    captions: list[dict] = []
    shots: list[dict] = []
    stats: list[dict] = []
    news: list[dict] = []
    esc = spec.escalation
    effect_mode = esc["mode"] == "effect"
    n_hits = len(spec.hits)

    shout_base = _shout(narrator.say(spec.punch_word.title(), speed_scale=0.9))
    t = 0.12  # tiny head so the first word isn't clipped by players
    level = 0.0  # cloud level before the first hit (none)

    def speak(text: str, at: float, gain: float = 1.0) -> float:
        sp = narrator.say(text)
        voice.add(at, sp.samples, gain)
        for w in sp.words:
            captions.append({"text": w.text, "start": at + w.start, "end": at + w.end, "style": "normal"})
        return at + sp.duration

    def shot(name: str, start: float, end: float, **kw):
        shots.append({"name": name, "start": start, "end": end, "level": level, **kw})

    for bi, b in enumerate(spec.beats):
        if b.kind in ("open", "line", "closeup", "outro"):
            start = t
            end = speak(b.say, t)
            name = b.shot or {"open": "town_wide", "outro": "town_wide_clearing"}.get(b.kind, "hero_medium")
            if b.kind == "outro":
                # Hold a beat so the cloud can finish clearing; the opening
                # line then "answers" the dangling "Because".
                end += 0.35
            shot(name, start, end, beat=bi, kind=b.kind)
            t = end + (GAP if b.kind != "outro" else 0)
        elif b.kind == "charge":
            start = t
            end = speak(b.say, t)
            k = 0
            bt = start
            while bt < end + 0.6:
                sfx.add(bt, beep(1400 if k % 2 == 0 else 1050, 0.09), 0.25)
                k += 1
                bt += max(0.12, 0.36 - 0.03 * k)
            end += 0.6
            shot("charge", start, end, beat=bi, kind="charge")
            t = end + GAP
        elif b.kind == "hit":
            i = b.hit_index
            prev = level
            # 1) narrator line while the hero raises the yart
            s0 = t
            t1 = speak(b.say, t)
            # 2) inhale (yart glows, sizzle)
            inh = 0.55
            sfx.add(t1, inhale(inh), 0.18)
            t2 = t1 + inh
            # 3) the shout + bloom
            narrator_gain = 1.0
            if not effect_mode:
                # loudness mode: double the amplitude each hit, starting quiet
                narrator_gain = min(1.0, 0.03 * 2 ** (i - 1))
            sh = shout_base
            voice.add(t2, sh, 0.92 * narrator_gain)
            depth = (i - 1) / max(1, n_hits - 1)
            bloom = 0.9 + 0.5 * depth
            sfx.add(t2 + 0.05, whoosh(bloom + 0.6, depth), 0.33)
            captions.append(
                {"text": spec.punch_word, "start": t2, "end": t2 + max(0.55, len(sh) / SR), "style": "punch"}
            )
            level = b.level
            stats.append(
                {
                    "start": t2,
                    "hit": i,
                    "level": b.level,
                    "level_text": spec.format_level(b.level),
                    "num": spec.level_parts(b.level)[0],
                    "unit": spec.level_parts(b.level)[1],
                    "compare": b.compare,
                }
            )
            # hold on the bloom; bigger clouds get a longer look
            t3 = t2 + max(len(sh) / SR, 0.5) + 0.6 + 0.7 * depth
            shot(
                "hit",
                s0,
                t3,
                beat=bi,
                kind="hit",
                hit=i,
                level_from=prev,
                level_to=b.level,
                inhale_start=t1,
                shout_start=t2,
                bloom_end=t2 + bloom,
                final=b.final,
            )
            t = t3
            if b.after:
                a0 = t
                t = speak(b.after, t)
                shot("react", a0, t, beat=bi, kind="react", react=b.react, hit=i)
                t += GAP
            if b.news:
                n0 = t
                sfx.add(n0, news_sting(), 0.5)
                t = speak(b.news["say"], n0 + 0.55)
                t += 0.4
                news.append({"start": n0, "end": t, "ticker": b.news.get("ticker", "")})
                shot("news", n0, t, beat=bi, kind="news", hit=i)
                t += GAP

    # Make the length a whole number of ticks so the click track loops cleanly.
    total = float(np.ceil(t / TICK_INTERVAL) * TICK_INTERVAL)
    shots[-1]["end"] = total

    click = _Track()
    tk = tick()
    k = 0
    while k * TICK_INTERVAL < total:
        click.add(k * TICK_INTERVAL, tk, 0.11 if k % 4 else 0.15)
        k += 1

    n = _t(total)
    mix = voice.buf[:n] * 0.95 + sfx.buf[:n] + click.buf[:n]
    # soft limiter
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix = _normalize(mix, 0.93)
    # 8 ms fades so the loop point doesn't pop
    f = _t(0.008)
    mix[:f] *= np.linspace(0, 1, f)
    mix[-f:] *= np.linspace(1, 0, f)

    wav_path = workdir / "mix.wav"
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())

    timeline = {
        "id": spec.id,
        "duration": total,
        "fps": fps,
        "engine": narrator.engine,
        "captions": captions,
        "shots": shots,
        "stats": stats,
        "news": news,
        "n_hits": n_hits,
        "max_level": spec.hits[-1].level,
        "escalation": esc,
        "punch_word": spec.punch_word,
        "town": spec.town,
        "hero": spec.hero,
        "neighbors": spec.neighbors,
    }
    (workdir / "timeline.json").write_text(json.dumps(timeline, indent=1), encoding="utf-8")
    return timeline
