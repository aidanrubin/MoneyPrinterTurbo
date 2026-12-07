"""Schema 2 timing (Paste 10): narration per beat, then real beat and shot times.

The voiceover is the clock. Each beat's line is rendered on its own (trimmed of
the TTS server's padding), so every beat's real start and end are exact:

- a voiced beat lasts its line plus the line gap (research: zero dead air);
- a held beat stretches to its planned length (t_end - t_start); its line
  starts at the beat start and the rest is picture and SFX;
- a silent beat (line "") lasts its planned length;
- a beat marked "twist": true gets one twist pause before it;
- the shots inside a beat split its time evenly unless a shot sets dur;
- a cliffhanger ends with tail_seconds of black (no line).

Word timings come from Whisper when it is available; otherwise each word gets
a share of its own line's audio by length (lines are short, so this lands
within a fraction of a second and the beat edges are exact either way).
"""

import json
import os
import re

from loguru import logger

from app.cuberton import settings, voiceover

MIN_SHOT, MAX_SHOT = 0.5, 3.5  # Goopie-Motion-Specs v2: normal shots 0.8-3.1 s (reveal holds may run 4-6 s)
MIN_BEAT = 0.5
DASHES = "—–-"


class TimelineError(RuntimeError):
    pass


def spoken_lines(episode: dict) -> list[str]:
    return [b["line"].strip() for b in episode["beats"] if b.get("line", "").strip()]


def script_text(episode: dict) -> str:
    return "\n".join(spoken_lines(episode))


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9']", "", word.lower())


def render_beats(episode: dict, work_dir: str) -> dict:
    """Render each beat's line, lay out the beat/shot timeline, write narration.wav."""
    seg_dir = os.path.join(work_dir, "lines")
    os.makedirs(seg_dir, exist_ok=True)
    gap = settings.line_gap()
    beats_out, pieces, t = [], [], 0.0
    first_voiced = True
    for beat in episode["beats"]:
        line = beat.get("line", "").strip()
        planned = float(beat["t_end"]) - float(beat["t_start"])
        if beat.get("twist") and t > 0:
            pieces.append(settings.twist_pause())
            t += settings.twist_pause()
        start = t
        info = None
        if line:
            # The slow read is for the first line, plus any later beat marked slow_open (a second "In this town,").
            ep_for_line = episode if (first_voiced or beat.get("slow_open")) else dict(episode, slow_open=None)
            first_voiced = False
            info = voiceover.render_line(line, os.path.join(seg_dir, f"beat_{beat['id']:02d}.wav"), ep_for_line)
            voiced = info["duration"]
            length = voiced + gap
            if beat.get("held"):
                length = max(length, planned)
            pieces += [info["file"], length - voiced]
        else:
            length = planned
            pieces.append(length)
        length = max(length, MIN_BEAT, MIN_SHOT * len(beat["shots"]))
        pieces[-1] = length - info["duration"] if line else length
        beats_out.append({
            "id": beat["id"], "start": round(start, 3), "end": round(start + length, 3),
            "line": line, "voiced": round(info["duration"], 3) if info else 0.0,
            "held": bool(beat.get("held")), "line_file": info["file"] if info else None,
            "slow_open": info["parts"] if info else None,
        })
        t += length
    if episode.get("ending") == "cliffhanger":
        tail = float(episode.get("tail_seconds", 2.0))
        pieces.append(tail)
        tail_info = {"start": round(t, 3), "end": round(t + tail, 3)}
        t += tail
    else:
        tail_info = None
    narration = os.path.join(work_dir, "narration.wav")
    duration = voiceover.join_audio(pieces, narration)
    voiceover.apply_narration_fx(narration)
    return {"beats": beats_out, "tail": tail_info, "narration_file": narration,
            "narration_duration": round(duration, 3), "planned_total": round(t, 3)}


# Quick cutting (Aidan, Dec 4: "follow how quick they move through the clips"; the newest hits cut about once a
# second). A long beat gets extra coverage cuts of the same moment from new angles.
NO_SPLIT = ("LOOP", "REVEAL HOLD", "PULL-BACK REVEAL", "INSERT", "TOP-DOWN", "DICE LOW")
COVERAGE = {"WIDE": ("MEDIUM", "CLOSE-UP", "REACTION"), "MEDIUM": ("CLOSE-UP", "REACTION", "OVER-SHOULDER"),
            "CLOSE-UP": ("REACTION", "MEDIUM", "LOW ANGLE"), "REACTION": ("CLOSE-UP", "MEDIUM", "OVER-SHOULDER"),
            "LOW ANGLE": ("CLOSE-UP", "MEDIUM", "REACTION"), "HIGH ANGLE": ("MEDIUM", "CLOSE-UP", "REACTION"),
            "OVER-SHOULDER": ("REACTION", "CLOSE-UP", "MEDIUM")}


def paced_shots(beat: dict, length: float, pace: float) -> list[dict]:
    """The beat's shots, plus coverage cuts so no shot runs much past `pace` seconds. Held beats, hands-only beats
    and special shots (inserts, reveals, loops) are left alone. Added shots are marked auto_cut."""
    shots = list(beat["shots"])
    if pace <= 0 or beat.get("held") or beat.get("hands_only") or any(s.get("dur") for s in shots):
        return shots
    want = max(1, round(length / pace))
    if want <= len(shots):
        return shots
    bases = [s for s in shots if s.get("shot") in COVERAGE]
    if not bases:
        return shots
    out = []
    per = [want // len(shots) + (1 if i < want % len(shots) else 0) for i in range(len(shots))]
    for s, n in zip(shots, per):
        out.append(s)
        if s.get("shot") not in COVERAGE:
            continue
        prev = s["shot"]
        for m in range(n - 1):
            options = [t for t in COVERAGE[s["shot"]] if t != prev]
            t = options[m % len(options)]
            # M8.3: one fly-through per episode, and a pull is a single reveal: coverage cuts creep instead
            cam = "creep" if s.get("camera") in ("fly", "pull") else s.get("camera")
            out.append(dict(s, shot=t, auto_cut=True, cut_of=s["shot"], **({"camera": cam} if cam else {})))
            prev = t
    return out


# Goopie-Motion-Specs v2 section 1: per 40 shots, 4 of 0.6-0.9 s, 16 of 1.0-1.5 s, 14 of 1.5-2.5 s, 4 of 2.5-3.5 s.
# Relative lengths (mean 1.0) cycled over the episode's free shots; a beat's shots share its length by them.
LENGTH_MIX = (0.8, 1.15, 0.45, 1.3, 0.75, 1.6, 0.7, 1.1, 0.85, 1.3)

# Section 2a: camera state shares (45% locked, 26% creep, 12% pull, 8% track, 10% fly), never 4 locked in a row.
CAMERA_CYCLE = ("locked", "creep", "locked", "pull", "locked", "creep", "locked", "locked", "creep", "pull",
                "locked", "creep", "locked", "creep", "locked", "locked", "creep", "locked", "pull", "creep")
MOVING_ACTS = re.compile(r"\b(run|runs|running|sprint|chase|chases|walk|walks|walking|races?)\b", re.I)
PUNCH_GAP_S = 6.5  # section 2c: about one punch zoom every 6-8 s
PUNCH_SHOTS = ("REACTION", "CLOSE-UP", "REVEAL HOLD", "MEDIUM", "LOW ANGLE")


def camera_plan(shots: list[dict], manual_punches: bool = False) -> list[dict]:
    """Give each shot a camera state (locked, creep, pull, track, fly, establish) and place the punch zooms.
    A shot's own "camera" wins. Punches land on reactions and close-ups about every 6.5 s, never in the
    first 3 frames of the shot, and leave a dead hold of at least 4 frames before the cut."""
    out, locked_run, last_punch, c = [], 0, -PUNCH_GAP_S + 2.0, 0
    for s in shots:
        s = dict(s)
        mode = s.get("camera")
        if mode is None:
            if s.get("shot") in ("PULL-BACK REVEAL",):
                mode = "pull"
            elif MOVING_ACTS.search(s.get("action") or "") and s.get("cast"):
                mode = "track"
            else:
                mode = CAMERA_CYCLE[c % len(CAMERA_CYCLE)]
                c += 1
            if mode == "locked" and locked_run >= 3:
                mode = "creep"
        locked_run = locked_run + 1 if mode == "locked" else 0
        d, t0 = float(s.get("duration", 0)), float(s.get("start", 0))
        named = [c for c in s.get("cast") or [] if c not in ("crowd", "extra")]
        single = len(named) == 1 or (s.get("focus") in named and s.get("shot") in ("CLOSE-UP", "REACTION"))
        # L41 (director): a directed episode places its punches on the comedy lines itself; none are added
        if (not manual_punches and s.get("punch_at") is None and mode in ("locked", "creep") and d >= 0.6 and single
                and t0 - last_punch >= PUNCH_GAP_S and s.get("shot") in PUNCH_SHOTS):
            # after 0.5-1 s of calm (or as early as the shot allows), with >= 8 frames of hold left before the cut
            s["punch_at"] = round(min(max(0.2, d - 0.5), max(0.2, d * 0.45)), 3)
        if s.get("punch_at") is not None:
            last_punch = t0 + float(s["punch_at"])
        s["camera"] = mode
        out.append(s)
    return out


def shot_times(episode: dict, beat_times: list[dict]) -> list[dict]:
    """Every shot in order with its real start, duration and warnings."""
    out, k = [], 0
    by_id = {b["id"]: b for b in beat_times}
    pace = settings.cut_pace()
    for beat in episode["beats"]:
        bt = by_id[beat["id"]]
        length = bt["end"] - bt["start"]
        shots = paced_shots(beat, length, pace)
        fixed = sum(float(s["dur"]) for s in shots if s.get("dur"))
        free = [s for s in shots if not s.get("dur")]
        # goopie's shot lengths vary (0.8 s snaps to 3 s holds), so free shots share the beat by a weight pattern
        weights = [LENGTH_MIX[(k + j) % len(LENGTH_MIX)] for j in range(len(free))]
        unit = (length - fixed) / sum(weights) if free else 0.0
        t = bt["start"]
        w_iter = iter(weights)
        for j, s in enumerate(shots):
            k += 1
            d = float(s["dur"]) if s.get("dur") else max(0.2, unit * next(w_iter))
            if j == len(shots) - 1:
                d = bt["end"] - t  # the last shot closes the beat exactly
            warn = None
            if not beat.get("held") and s.get("shot") not in ("PULL-BACK REVEAL", "REVEAL HOLD") and not MIN_SHOT <= d <= MAX_SHOT:
                warn = f"shot {k} (beat {beat['id']}, {s.get('plate')} {s.get('shot')}) is {d:.2f}s, outside {MIN_SHOT}-{MAX_SHOT}s"
            out.append(dict(s, index=k, beat=beat["id"], start=round(t, 3), duration=round(d, 3),
                            location=s.get("location") or beat["location"], hands_only=bool(beat.get("hands_only")),
                            cast_hidden=list(beat.get("cast_hidden", [])), held=bool(beat.get("held")),
                            line=beat.get("line", ""), warning=warn))
            t += d
    return out


def _model_fractions(text: str, rate: float, work_dir: str):
    """Word edges (fractions of the spoken span) from the Kokoro voice model itself; None if unavailable."""
    if not settings.voice_name().startswith("kokoro:"):
        return None
    from app.cuberton import wordtime

    cache = os.path.join(os.path.dirname(os.path.abspath(work_dir)), "_kokoro")
    return wordtime.word_fractions(text, settings.voice_name().split(":", 1)[1].strip(), rate, cache)


def word_timings(timing: dict, work_dir: str) -> tuple[list[dict], str]:
    """Words with times: Whisper over the whole narration when available, else
    each line's words shared over that line's audio by length."""
    words, n_model = [], 0
    for b in timing["beats"]:
        if not b["line"]:
            continue
        tokens = b["line"].split()
        start, dur = b["start"], b["voiced"]
        so = b.get("slow_open")
        segments = []
        if so:
            n_open = len(so["slow_open"].split())
            segments.append((tokens[:n_open], start, so["slow_seconds"], settings.voice_rate_slow()))
            segments.append((tokens[n_open:], start + so["join_at"], so["rest_seconds"], settings.voice_rate()))
        else:
            segments.append((tokens, start, dur, settings.voice_rate()))
        for toks, s0, d, rate in segments:
            fr = _model_fractions(" ".join(toks), rate, work_dir)
            if fr:
                n_model += len(toks)
                for w, (a, z) in zip(toks, fr):
                    words.append({"word": w, "start": round(s0 + d * a, 3), "end": round(s0 + d * z, 3),
                                  "beat": b["id"]})
                continue
            weights = [max(1, len(_norm(w))) + 1 for w in toks]
            total = sum(weights) or 1
            t = s0
            for w, wt in zip(toks, weights):
                span = d * wt / total
                words.append({"word": w, "start": round(t, 3), "end": round(t + span, 3), "beat": b["id"]})
                t += span
    source = f"voice-model timings ({n_model}/{len(words)} words)" if n_model else "line-proportional"
    if n_model:
        return words, source  # exact from the voice itself; no need for speech recognition
    try:
        from app.services import subtitle

        raw = os.path.join(work_dir, "captions_raw.srt")
        if os.path.exists(raw):
            os.remove(raw)
        subtitle.create(audio_file=timing["narration_file"], subtitle_file=raw, word_level=True)
        if os.path.isfile(raw):
            from app.cuberton import captions

            heard = captions.parse_srt_words(raw)
            if heard:
                aligned, report = captions.align_to_script(heard, " ".join(w["word"] for w in words),
                                                           timing["narration_duration"])
                if report["alignment"] >= captions.MIN_ALIGNMENT:
                    # Keep Whisper's timing but never let a word leave its own beat.
                    by_beat = {b["id"]: b for b in timing["beats"]}
                    for w, a in zip(words, aligned):
                        b = by_beat[w["beat"]]
                        w["start"] = round(min(max(a["start"], b["start"]), b["end"]), 3)
                        w["end"] = round(min(max(a["end"], w["start"] + 0.05), b["end"]), 3)
                    source = f"whisper ({report['alignment']:.0%} aligned)"
    except Exception as e:  # Whisper is optional here; the line timings are exact at beat edges.
        logger.warning(f"whisper word timing unavailable ({type(e).__name__}: {e}); using line-proportional timing")
    return words, source


def run(episode: dict, work_dir: str) -> dict:
    timing = render_beats(episode, work_dir)
    shots = camera_plan(shot_times(episode, timing["beats"]), bool(episode.get("manual_punches")))
    timing["shots"] = shots
    lo, hi = voiceover.MIN_NARRATION_SECONDS, voiceover.MAX_NARRATION_SECONDS
    total = timing["planned_total"]
    if not lo <= total <= hi:
        raise TimelineError(f"episode length {total:.2f}s is outside the {lo}-{hi}s sanity range")
    path = os.path.join(work_dir, "timeline.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(timing, f, ensure_ascii=False, indent=1)
    timing["timeline_file"] = path
    logger.info(f"timeline: {len(timing['beats'])} beats, {len(shots)} shots, {total:.2f}s -> {path}")
    return timing
