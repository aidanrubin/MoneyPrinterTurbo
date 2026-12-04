"""Compose stage: the cuberton compositor.

One ffmpeg filter_complex invocation assembles the finished episode from the
drop-in shots, narration, chant, SFX, the stat card and the burned-in ASS
captions. It never uses video.combine_videos()/generate_video() (stock B-roll
assemblers).

Audio: narration (the master clock, untrimmed), the chant at three logo
points, SFX punctuation, and — ONLY when the user explicitly sets one — a
single music bed. No other music input exists. compose_manifest.json lists
every input with its kind, as QC's evidence.
"""

import json
import os
import subprocess

from loguru import logger
from PIL import Image, ImageDraw, ImageFont

from app.cuberton import assets, settings, setup_check

WIDTH, HEIGHT, FPS = 1080, 1920, 30
STAT_CARD_SIZE = (900, 380)
STAT_CARD_Y = 120
STAT_CARD_SECONDS = 3.0
STAT_CARD_WOOD = "#5C3A21"
STAT_CARD_EDGE = "#3E2614"
STAT_CARD_TEXT = "#F5E6C8"
STAT_CARD_FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Black.ttf",
)

NARRATION_GAIN = 1.0
CHANT_GAIN = 0.5
SFX_GAIN = 0.25
BED_GAIN = 0.15
LOOP_CHANT_WINDOW = 1.5
LOUDNESS_TARGET = -14.0
TRUE_PEAK_TARGET = -1.5  # aim under the -1.0 dBTP ceiling
LRA_TARGET = 11.0
MIN_LAST_BEAT = 1.0

SFX_NAMES = ("pop", "thud", "whoosh", "stamp", "ding")
# Fixed procedural recipes (lavfi source + filters) used only when a file is missing.
SFX_RECIPES = {
    "pop": "sine=frequency=880:duration=0.09:sample_rate=48000,afade=t=out:st=0.01:d=0.08",
    "thud": "anoisesrc=d=0.25:c=brown:a=0.9:r=48000,lowpass=f=180,afade=t=out:st=0.01:d=0.24",
    "whoosh": "anoisesrc=d=0.45:c=pink:a=0.6:r=48000,bandpass=f=1200:width_type=h:w=1800,"
              "afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.25",
    "stamp": "anoisesrc=d=0.12:c=white:a=0.9:r=48000,lowpass=f=1500,afade=t=out:st=0.005:d=0.115",
    "ding": "sine=frequency=1320:duration=0.6:sample_rate=48000,afade=t=out:st=0.02:d=0.58",
}

MUSIC_KINDS = ("music-bed-user-supplied",)


class ComposeError(RuntimeError):
    pass


# ---------------------------------------------------------------- stat card

def _font(size: int):
    bundled = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                           "resource", "fonts", "cuberton", "LilitaOne-Regular.ttf")
    for path in (bundled,) + STAT_CARD_FONTS:
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    raise ComposeError(f"no stat card font found among {STAT_CARD_FONTS}")


def render_stat_card(stat_card: dict, out_path: str) -> str:
    """A dark wooden sign with cream text; the lines come ONLY from the episode entry."""
    lines = stat_card["lines"]
    w, h = STAT_CARD_SIZE
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=44, fill=STAT_CARD_EDGE)
    draw.rounded_rectangle((14, 14, w - 15, h - 15), radius=34, fill=STAT_CARD_WOOD)
    for i, y in enumerate(range(60, h - 30, 70)):  # faint plank seams
        draw.line((40, y, w - 40, y), fill="#53331D", width=3)

    pad_x, pad_y, gap = 60, 40, 18
    size = 120
    while size > 20:
        font = _font(size)
        boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
        widths = [b[2] - b[0] for b in boxes]
        heights = [b[3] - b[1] for b in boxes]
        if max(widths) <= w - 2 * pad_x and sum(heights) + gap * (len(lines) - 1) <= h - 2 * pad_y:
            break
        size -= 4
    total_h = sum(heights) + gap * (len(lines) - 1)
    y = (h - total_h) / 2
    for line, box, lw, lh in zip(lines, boxes, widths, heights):
        draw.text(((w - lw) / 2 - box[0], y - box[1]), line, font=font, fill=STAT_CARD_TEXT)
        y += lh + gap
    img.save(out_path)
    return out_path


# ---------------------------------------------------------------- sfx

def sfx_dir() -> str:
    return os.path.join(assets.assets_root(), "sfx")


def resolve_sfx(name: str, work_dir: str) -> tuple[str, str]:
    """(path, kind): the local asset if present, else a procedural synth at compose time."""
    local = os.path.join(sfx_dir(), f"{name}.wav")
    if os.path.isfile(local):
        return local, "sfx"
    synth_dir = os.path.join(work_dir, "sfx_synth")
    os.makedirs(synth_dir, exist_ok=True)
    out = os.path.join(synth_dir, f"{name}.wav")
    _run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", SFX_RECIPES[name],
          "-ac", "1", "-c:a", "pcm_s16le", out], f"synthesize sfx {name}")
    return out, "sfx-synthesized"


def sfx_plan(beats_meta: list[dict], peak: int, stamp: int | None) -> dict:
    """At most one SFX per beat, at the beat's start, by a fixed mapping:
    final beat thud; peak (test) beat ding; stamp beat stamp; escalation beats
    (after the premise, before the peak) pop/whoosh alternating."""
    plan = {}
    final = beats_meta[-1]["beat"]
    alternate = ("pop", "whoosh")
    n = 0
    for b in beats_meta:
        k = b["beat"]
        if k == final:
            plan[k] = "thud"
        elif k == peak:
            plan[k] = "ding"
        elif stamp is not None and k == stamp:
            plan[k] = "stamp"
        elif 1 < k < peak:
            plan[k] = alternate[n % 2]
            n += 1
    return plan


# ---------------------------------------------------------------- ffmpeg

def _ffmpeg() -> str:
    path = setup_check.ffmpeg_path()
    if not path:
        raise ComposeError("ffmpeg not found on PATH; run python -m app.cuberton --check-setup")
    return path


def _run(cmd: list[str], label: str) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or "").strip().splitlines()[-25:])
        raise ComposeError(f"ffmpeg {label} failed (exit {proc.returncode}):\n{tail}")
    return proc


def _filter_path(path: str) -> str:
    """Quote a path for use as a filter option value."""
    return "'" + path.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:") + "'"


def _loudnorm_json(stderr: str) -> dict:
    start = stderr.rfind("{")
    end = stderr.rfind("}")
    if start < 0 or end < start:
        raise ComposeError("loudnorm printed no measurement JSON")
    return json.loads(stderr[start:end + 1])


class Graph:
    """Collects ffmpeg inputs (with their manifest kind) and filter chains."""

    def __init__(self):
        self.args = []
        self.inputs = []
        self.chains = []

    def add_input(self, path: str, kind: str, pre: list[str] | None = None, **meta) -> int:
        index = len(self.inputs)
        self.args += (pre or []) + ["-i", path]
        self.inputs.append(dict({"index": index, "kind": kind, "path": path}, **meta))
        return index


def build_timeline(shots: list[dict], narration_duration: float) -> list[dict]:
    """Beat durations = targets, with the final (loop) beat absorbing the
    difference so the picture is exactly as long as the narration."""
    timeline, t = [], 0.0
    for i, s in enumerate(shots):
        d = s["target_duration"]
        if i == len(shots) - 1:
            d = narration_duration - t
            if d < MIN_LAST_BEAT:
                raise ComposeError(
                    f"beat targets leave {d:.2f}s for the final beat (needs >= {MIN_LAST_BEAT}s); "
                    f"narration {narration_duration:.2f}s"
                )
        timeline.append(dict(s, start=round(t, 3), duration=round(d, 3)))
        t += d
    return timeline


def compose(ctx: dict, bed_file: str | None = None) -> dict:
    work_dir = ctx["work_dir"]
    episode = ctx["episode"]
    narration = ctx["narration_file"]
    narration_duration = float(ctx["narration_duration"])
    chant = ctx["chant_file"]
    chant_duration = float(ctx["chant_duration"])
    ass = ctx["captions_ass"]
    with open(ctx["shots_file"], encoding="utf-8") as f:
        shots = json.load(f)

    if bed_file:
        bed_file = os.path.abspath(os.path.expanduser(bed_file))
        if not os.path.isfile(bed_file):
            raise ComposeError(f"music bed file not found: {bed_file}")

    timeline = build_timeline(shots, narration_duration)
    peak_entries = [s for s in timeline if s.get("peak_beat")]
    if len(peak_entries) != 1:
        raise ComposeError(f"shots.json must flag exactly one peak_beat, found {len(peak_entries)}")
    peak = peak_entries[0]
    beat2 = next((s for s in timeline if s["beat"] == 2), None)
    if beat2 is None:
        raise ComposeError("episode has no beat 2 to anchor the stat card")

    stat_card = render_stat_card(episode["stat_card"], os.path.join(work_dir, "stat_card.png"))
    stat_start = beat2["start"]
    stat_end = stat_start + STAT_CARD_SECONDS

    chant_points = [
        ("after_premise", ctx["premise_end"]),
        ("peak_beat", peak["start"]),
        ("loop_point", narration_duration - LOOP_CHANT_WINDOW),
    ]
    for label, at in chant_points:
        if at < 0 or at + chant_duration > narration_duration + 0.05:
            raise ComposeError(f"chant point '{label}' at {at:.2f}s does not fit in {narration_duration:.2f}s")

    plan = sfx_plan(timeline, peak["beat"], episode.get("stamp_beat"))

    g = Graph()
    # Video: one input per beat (the loop beat re-reads beat 1's file, per shots.json).
    for s in timeline:
        pre = ["-loop", "1", "-t", f"{s['duration']:.3f}"] if s["shot_file"].endswith(".png") else []
        s["input"] = g.add_input(s["shot_file"], "shot", pre, beat=s["beat"])
    n_idx = g.add_input(narration, "narration")
    c_idx = g.add_input(chant, "chant")
    sfx_inputs = {}
    for name in sorted(set(plan.values())):
        path, kind = resolve_sfx(name, work_dir)
        sfx_inputs[name] = g.add_input(path, kind, name=name)
    card_idx = g.add_input(stat_card, "stat-card")
    bed_idx = None
    if bed_file:
        bed_idx = g.add_input(bed_file, "music-bed-user-supplied", ["-stream_loop", "-1"])
    captions_entry = {"index": None, "kind": "captions", "path": ass, "via": "subtitles filter"}

    v = []
    for s in timeline:
        d = s["duration"]
        g.chains.append(
            f"[{s['input']}:v]trim=duration={d:.3f},setpts=PTS-STARTPTS,"
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},"
            f"fps={FPS},setsar=1,tpad=stop_mode=clone:stop_duration={d:.3f},"
            f"trim=duration={d:.3f},setpts=PTS-STARTPTS[v{s['beat']}]"
        )
        v.append(f"[v{s['beat']}]")
    g.chains.append(f"{''.join(v)}concat=n={len(v)}:v=1:a=0[vcat]")
    g.chains.append(
        f"[vcat][{card_idx}:v]overlay=x=(W-w)/2:y={settings.stat_card_y()}:"
        f"enable='between(t,{stat_start:.3f},{stat_end:.3f})'[vcard]"
    )
    fonts = ""
    if ctx.get("caption_font_dir"):
        fonts = f":fontsdir={_filter_path(ctx['caption_font_dir'])}"
    g.chains.append(f"[vcard]subtitles=filename={_filter_path(ass)}{fonts}[vout]")

    a = [f"[{n_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={NARRATION_GAIN}[narr]"]
    mix = ["[narr]"]
    a.append(f"[{c_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit={len(chant_points)}"
             + "".join(f"[ch{i}]" for i in range(len(chant_points))))
    for i, (_label, at) in enumerate(chant_points):
        ms = int(round(at * 1000))
        a.append(f"[ch{i}]adelay={ms}|{ms},volume={CHANT_GAIN}[chd{i}]")
        mix.append(f"[chd{i}]")
    sfx_uses = {}
    for k, name in plan.items():
        sfx_uses.setdefault(name, []).append(k)
    by_beat = {s["beat"]: s for s in timeline}
    for name, beats in sfx_uses.items():
        labels = [f"[sfx_{name}_{k}]" for k in beats]
        a.append(f"[{sfx_inputs[name]}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                 f"asplit={len(beats)}{''.join(labels)}")
        for k, label in zip(beats, labels):
            ms = int(round(by_beat[k]["start"] * 1000))
            a.append(f"{label}adelay={ms}|{ms},volume={SFX_GAIN}[sfxd_{name}_{k}]")
            mix.append(f"[sfxd_{name}_{k}]")
    if bed_idx is not None:
        a.append(f"[{bed_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                 f"atrim=duration={narration_duration:.3f},asetpts=PTS-STARTPTS,volume={BED_GAIN}[bed]")
        mix.append("[bed]")
    a.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=0:normalize=0[mix]")

    # Measuring pass (audio only): two-pass loudnorm lands the target precisely.
    measure_graph = ";".join(a + ["[mix]loudnorm=I={:.1f}:TP={:.1f}:LRA={:.1f}:print_format=json[aout]".format(
        LOUDNESS_TARGET, TRUE_PEAK_TARGET, LRA_TARGET)])
    proc = _run([_ffmpeg(), "-hide_banner", "-nostats", *g.args, "-filter_complex", measure_graph,
                 "-map", "[aout]", "-f", "null", "-"], "loudness measure")
    m = _loudnorm_json(proc.stderr)
    loudnorm = (
        f"loudnorm=I={LOUDNESS_TARGET:.1f}:TP={TRUE_PEAK_TARGET:.1f}:LRA={LRA_TARGET:.1f}:"
        f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
        f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
        f"aresample=48000"
    )
    graph = ";".join(g.chains + a + [f"[mix]{loudnorm}[aout]"])

    final = os.path.join(work_dir, "final.mp4")
    graph_file = os.path.join(work_dir, "compose_graph.txt")
    with open(graph_file, "w", encoding="utf-8") as f:
        f.write(graph.replace(";", ";\n") + "\n")
    cmd = [_ffmpeg(), "-hide_banner", "-nostats", "-y", *g.args, "-filter_complex", graph,
           "-map", "[vout]", "-map", "[aout]", "-t", f"{narration_duration:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", final]
    logger.info(f"compose: {len(g.inputs)} inputs, {len(timeline)} beats, {narration_duration:.2f}s")
    _run(cmd, "compose")

    music_inputs = [i for i in g.inputs if i["kind"] in MUSIC_KINDS]
    manifest = {
        "episode_no": episode["episode_no"],
        "final": final,
        "duration": narration_duration,
        "inputs": g.inputs + [captions_entry],
        "music_inputs": len(music_inputs),
        "bed_file": bed_file,
        "stat_card": {
            "file": stat_card,
            "lines": episode["stat_card"]["lines"],
            "overlay_count": graph.count("overlay="),
            "window": [round(stat_start, 3), round(stat_end, 3)],
            "anchor": "beat 2 start",
        },
        "chant": [{"point": label, "at": round(at, 3)} for label, at in chant_points],
        "sfx": [{"beat": k, "name": name, "at": by_beat[k]["start"]} for k, name in sorted(plan.items())],
        "timeline": [{"beat": s["beat"], "start": s["start"], "duration": s["duration"], "shot_file": s["shot_file"]}
                     for s in timeline],
        "gains": {"narration": NARRATION_GAIN, "chant": CHANT_GAIN, "sfx": SFX_GAIN,
                  "bed": BED_GAIN if bed_file else None},
        "loudnorm": {"target_I": LOUDNESS_TARGET, "target_TP": TRUE_PEAK_TARGET, "first_pass": m},
        "graph_file": graph_file,
    }
    manifest_file = os.path.join(work_dir, "compose_manifest.json")
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    logger.info(f"final: {final}; manifest: {manifest_file}")
    return {"final_file": final, "compose_manifest": manifest_file}


# ================================================================ schema 2 (Paste 12)

IMPACT_SFX = ("bonk", "thud", "slam", "door", "stamp")
DUCK_DB = -3.0
ROOM_TONE_GAIN = 1.0
WHOOSH_GAIN = 0.12
PUNCH_SCALE = 1.10
SHAKE_PX = 14


def _norm_word(w: str) -> str:
    return "".join(ch for ch in w.lower() if ch.isalnum() or ch == "%")


def cue_time(cue: dict, shot: dict, words: list[dict], warnings: list) -> float:
    """Seconds on the episode clock for one sfx cue: start | end | <seconds> | word:<word>."""
    at = cue.get("at", "start")
    s0, d = float(shot["start"]), float(shot["duration"])
    if at in (None, "start"):
        return s0
    if at == "end":
        return max(s0, s0 + d - 0.05)
    if isinstance(at, (int, float)) or (isinstance(at, str) and at.replace(".", "", 1).isdigit()):
        return s0 + min(float(at), d)
    if isinstance(at, str) and at.startswith("word:"):
        want = _norm_word(at[5:])
        inside = [w for w in words if _norm_word(w["word"]) == want and s0 - 0.3 <= w["start"] <= s0 + d]
        later = [w for w in words if _norm_word(w["word"]) == want and w["start"] >= s0 - 0.3]
        hit = (inside or later or [None])[0]
        if hit:
            return float(hit["start"])
        warnings.append(f"shot {shot['index']}: sfx word '{want}' not spoken; cue placed at the shot start")
        return s0
    warnings.append(f"shot {shot['index']}: unknown sfx 'at' {at!r}; cue placed at the shot start")
    return s0


def plan_sfx_v2(episode: dict, shots: list[dict], words: list[dict], tail: dict | None,
                whoosh_mode: str) -> tuple[list[dict], list[str]]:
    from app.cuberton import sfx as sfx_lib

    events, warnings = [], []
    for s in shots:
        for cue in s.get("sfx", []):
            name = os.path.splitext(os.path.basename(cue["file"]))[0]
            events.append({"name": name, "file": sfx_lib.resolve(cue["file"]), "at": round(cue_time(cue, s, words, warnings), 3),
                           "shot": s["index"], "gain": float(cue.get("gain", 1.0)), "source": "cue"})
    if whoosh_mode != "off":
        for prev, s in zip(shots, shots[1:]):
            if whoosh_mode == "gags" and not s.get("punch"):
                continue
            if any(e["shot"] == s["index"] and abs(e["at"] - s["start"]) < 0.08 for e in events):
                continue  # the shot already lands a sound on its cut
            events.append({"name": "whoosh", "file": sfx_lib.resolve("whoosh"), "at": round(max(0.0, s["start"] - 0.18), 3),
                           "shot": s["index"], "gain": WHOOSH_GAIN / SFX_GAIN, "source": f"cut_whoosh={whoosh_mode}"})
    if tail and episode.get("tail_sfx"):
        name = os.path.splitext(os.path.basename(episode["tail_sfx"]))[0]
        events.append({"name": name, "file": sfx_lib.resolve(episode["tail_sfx"]), "at": round(tail["start"] + 0.15, 3),
                       "shot": None, "gain": 1.0, "source": "tail_sfx"})
    events.sort(key=lambda e: e["at"])
    return events, warnings


def voiced_windows(timing: dict) -> list[tuple[float, float]]:
    return [(b["start"], b["start"] + b["voiced"]) for b in timing["beats"] if b.get("voiced")]


def _between_expr(windows: list[tuple[float, float]]) -> str:
    return "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in windows) or "0"


def music_drop_window(episode: dict, timing: dict, words: list[dict]) -> tuple[float, float] | None:
    drop = episode.get("music_drop")
    if not drop:
        return None
    want = _norm_word(drop["word"])
    hit = next((w for w in words if _norm_word(w["word"]) == want), None)
    if hit is None:
        raise ComposeError(f"music_drop word '{drop['word']}' is never spoken")
    start = float(hit["start"])
    back = drop.get("back_at", "next_beat")
    if back == "next_beat":
        nxt = [b["start"] for b in timing["beats"] if b["start"] > start + 0.01]
        end = nxt[0] if nxt else timing["planned_total"]
    elif isinstance(back, str) and back.startswith("word:"):
        w2 = next((w for w in words if _norm_word(w["word"]) == _norm_word(back[5:]) and w["start"] > start), None)
        end = float(w2["start"]) if w2 else timing["planned_total"]
    else:
        end = start + float(back)
    return start, end


def chant_points_v2(episode: dict, timing: dict, words: list[dict]) -> list[tuple[str, float]]:
    """chant_at: list of seconds or word:<word>; default after the hook line and at the twist."""
    pts = []
    for item in episode.get("chant_at") or []:
        if isinstance(item, str) and item.startswith("word:"):
            w = next((x for x in words if _norm_word(x["word"]) == _norm_word(item[5:])), None)
            if w:
                pts.append((item, float(w["end"])))
        else:
            pts.append((str(item), float(item)))
    if not pts and any(b.get("huss") for b in episode["beats"]):
        # The prompt marked HUSS! beats: chant right after that beat's line (x3 = three, 0.6 s apart).
        by_id = {b["id"]: b for b in timing["beats"]}
        for b in episode["beats"]:
            tb = by_id.get(b["id"])
            if b.get("huss") and tb:
                t = tb["start"] + tb.get("voiced", 0) + 0.05
                pts += [(f"beat_{b['id']}", t + 0.6 * k) for k in range(int(b["huss"]))]
    if not pts:
        beats = timing["beats"]
        pts.append(("after_hook", beats[0]["start"] + beats[0]["voiced"] + 0.05))
        twist_ids = [b["id"] for b in episode["beats"] if b.get("twist")]
        for b in beats:
            if b["id"] in twist_ids:
                pts.append(("twist", b["start"]))
    return pts


def _frame_diff(video: str, t_a: float, t_b: float, work_dir: str) -> float | None:
    """Mean absolute pixel difference (0-255) between two frames."""
    out = []
    for i, t in enumerate((t_a, t_b)):
        png = os.path.join(work_dir, f"_frame_{i}.png")
        subprocess.run([_ffmpeg(), "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", video, "-frames:v", "1",
                        "-vf", "scale=270:480", png], capture_output=True)
        if not os.path.isfile(png):
            return None
        with Image.open(png) as im:
            out.append(im.convert("L").copy())
        os.remove(png)
    a, b = out
    pa, pb = a.getdata(), b.getdata()
    return round(sum(abs(x - y) for x, y in zip(pa, pb)) / len(pa), 2)


def compose_v2(ctx: dict, bed_file: str | None = None) -> dict:
    """Schema 2: clips cut to the timeline, sfx under voice, room tone, optional
    stat card / chant / bed, burned captions, two-pass -14 LUFS."""
    from app.cuberton import sfx as sfx_lib

    work_dir, episode, timing = ctx["work_dir"], ctx["episode"], ctx["timeline"]
    with open(ctx["shots_file"], encoding="utf-8") as f:
        shots = json.load(f)
    words = []
    if ctx.get("captions_words") and os.path.isfile(ctx["captions_words"]):
        with open(ctx["captions_words"], encoding="utf-8") as f:
            words = json.load(f)
    tail = timing.get("tail")
    total = float(timing["planned_total"])
    picture_end = tail["start"] if tail else total
    bed_file = bed_file or ctx.get("bed") or settings.bed_file() or None
    if bed_file:
        bed_file = settings.resolve_path(os.path.expanduser(bed_file))
        if not os.path.isfile(bed_file):
            raise ComposeError(f"music bed file not found: {bed_file}")

    g = Graph()
    v = []
    for s in shots:
        d = float(s["duration"])
        s0 = float(s.get("start_in_clip", 0.0))
        idx = g.add_input(s["clip"], "shot", shot=s["index"], source=s.get("source"))
        fx = f"[{idx}:v]trim=start={s0:.3f}:duration={d:.3f},setpts=PTS-STARTPTS,"
        fx += f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1"
        shake_t = None
        for cue in s.get("sfx", []):
            if os.path.splitext(os.path.basename(cue["file"]))[0] in IMPACT_SFX:
                shake_t = cue_time(cue, s, words, []) - s["start"]
                break
        if s.get("shake") is not None:
            shake_t = float(s["shake"])
        zoom = PUNCH_SCALE if s.get("punch") else (1.02 if shake_t is not None else 1.0)
        if zoom != 1.0:
            zw, zh = int(WIDTH * zoom) // 2 * 2, int(HEIGHT * zoom) // 2 * 2
            x = "(iw-ow)/2"
            if shake_t is not None:
                x = f"(iw-ow)/2+if(between(t\\,{shake_t:.3f}\\,{shake_t + 1.0 / FPS:.3f})\\,{SHAKE_PX}\\,0)"
            fx += f",scale={zw}:{zh},crop={WIDTH}:{HEIGHT}:{x}:(ih-oh)/2"
        fx += f",tpad=stop_mode=clone:stop_duration={d:.3f},trim=duration={d:.3f},setpts=PTS-STARTPTS[v{s['index']}]"
        g.chains.append(fx)
        v.append(f"[v{s['index']}]")
    if tail:
        tail_d = tail["end"] - tail["start"]
        g.chains.append(f"color=c=black:s={WIDTH}x{HEIGHT}:r={FPS}:d={tail_d:.3f},setsar=1[vtail]")
        v.append("[vtail]")
    # Shots round to whole frames and can sum a little short of the sound: hold the last frame (the final -t trims it).
    g.chains.append(f"{''.join(v)}concat=n={len(v)}:v=1:a=0,tpad=stop_mode=clone:stop_duration=2[vcat]")
    last = "[vcat]"

    stat = None
    if episode.get("stat_card"):
        card = render_stat_card(episode["stat_card"], os.path.join(work_dir, "stat_card.png"))
        beat_no = int(episode["stat_card"].get("beat", 2))
        bt = next((b for b in timing["beats"] if b["id"] == beat_no), timing["beats"][min(1, len(timing["beats"]) - 1)])
        st = float(episode["stat_card"].get("at", bt["start"]))
        y = settings.stat_card_y()
        ci = g.add_input(card, "stat-card")
        g.chains.append(f"{last}[{ci}:v]overlay=x=(W-w)/2:y={y}:enable='between(t,{st:.3f},{st + STAT_CARD_SECONDS:.3f})'[vcard]")
        last = "[vcard]"
        stat = {"file": card, "lines": episode["stat_card"]["lines"], "y": y, "window": [st, st + STAT_CARD_SECONDS],
                "overlay_count": 1}
    ass = ctx.get("captions_ass")
    fonts = ""
    if ctx.get("caption_font_dir"):
        fonts = f":fontsdir={_filter_path(ctx['caption_font_dir'])}"
    else:
        from app.cuberton import captions
        fonts = f":fontsdir={_filter_path(captions.BUNDLED_FONT_DIR)}"
    if ass:
        g.chains.append(f"{last}subtitles=filename={_filter_path(ass)}{fonts}[vout]")
    else:
        g.chains.append(f"{last}null[vout]")

    # ---------------- audio
    a, mix = [], []
    n_idx = g.add_input(ctx["narration_file"], "narration")
    a.append(f"[{n_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,apad,atrim=duration={total:.3f},"
             f"volume={NARRATION_GAIN}[narr]")
    mix.append("[narr]")
    room = settings.room_tone_file()
    room = settings.resolve_path(room) if room else sfx_lib.resolve("room_tone")
    r_idx = g.add_input(room, "room-tone", ["-stream_loop", "-1"])
    a.append(f"[{r_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=duration={picture_end:.3f},"
             f"asetpts=PTS-STARTPTS,volume={ROOM_TONE_GAIN},afade=t=out:st={max(0.0, picture_end - 0.02):.3f}:d=0.02[room]")
    mix.append("[room]")

    events, warnings = plan_sfx_v2(episode, shots, words, tail, settings.cut_whoosh())
    duck = _between_expr(voiced_windows(timing))
    by_file = {}
    for e in events:
        by_file.setdefault(e["file"], []).append(e)
    sfx_labels = []
    for path, evs in by_file.items():
        i = g.add_input(path, "sfx-synthesized" if "sfx" in path else "sfx", name=evs[0]["name"])
        outs = [f"[s{i}_{j}]" for j in range(len(evs))]
        a.append(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit={len(evs)}{''.join(outs)}")
        for j, (lab, e) in enumerate(zip(outs, evs)):
            ms = int(round(e["at"] * 1000))
            a.append(f"{lab}adelay={ms}|{ms},volume={SFX_GAIN * e['gain']:.4f}[sd{i}_{j}]")
            sfx_labels.append(f"[sd{i}_{j}]")
    if sfx_labels:
        a.append(f"{''.join(sfx_labels)}amix=inputs={len(sfx_labels)}:duration=longest:dropout_transition=0:normalize=0,"
                 f"volume={10 ** (DUCK_DB / 20):.4f}:enable='{duck}'[sfxbus]")
        mix.append("[sfxbus]")

    chant_events = []
    if ctx.get("chant_file"):
        pts = chant_points_v2(episode, timing, words)
        c_idx = g.add_input(ctx["chant_file"], "chant")
        outs = [f"[ch{j}]" for j in range(len(pts))]
        a.append(f"[{c_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit={len(pts)}{''.join(outs)}")
        for j, (label, at) in enumerate(pts):
            ms = int(round(at * 1000))
            a.append(f"{outs[j]}adelay={ms}|{ms},volume={CHANT_GAIN}[chd{j}]")
            mix.append(f"[chd{j}]")
            chant_events.append({"point": label, "at": round(at, 3)})

    drop = music_drop_window(episode, timing, words) if bed_file else None
    if bed_file:
        b_idx = g.add_input(bed_file, "music-bed-user-supplied", ["-stream_loop", "-1"])
        chain = (f"[{b_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=duration={picture_end:.3f},"
                 f"asetpts=PTS-STARTPTS,volume={BED_GAIN}")
        if drop:
            chain += f",volume=0:enable='between(t,{drop[0]:.3f},{drop[1]:.3f})'"
        a.append(chain + "[bed]")
        mix.append("[bed]")
    a.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=0:normalize=0[mix]")

    measure = ";".join(a + [f"[mix]loudnorm=I={LOUDNESS_TARGET}:TP={TRUE_PEAK_TARGET}:LRA={LRA_TARGET}:print_format=json[aout]"])
    proc = _run([_ffmpeg(), "-hide_banner", "-nostats", *g.args, "-filter_complex", measure, "-map", "[aout]",
                 "-f", "null", "-"], "loudness measure")
    m = _loudnorm_json(proc.stderr)
    loudnorm = (f"loudnorm=I={LOUDNESS_TARGET}:TP={TRUE_PEAK_TARGET}:LRA={LRA_TARGET}:measured_I={m['input_i']}:"
                f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
                f"offset={m['target_offset']}:linear=true,aresample=48000")
    graph = ";".join(g.chains + a + [f"[mix]{loudnorm}[aout]"])
    final = os.path.join(work_dir, "final.mp4")
    graph_file = os.path.join(work_dir, "compose_graph.txt")
    with open(graph_file, "w", encoding="utf-8") as f:
        f.write(graph.replace(";", ";\n") + "\n")
    logger.info(f"compose v2: {len(shots)} shots, {len(events)} sfx, {total:.2f}s")
    _run([_ffmpeg(), "-hide_banner", "-nostats", "-y", *g.args, "-filter_complex_script", graph_file,
          "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
          "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
          "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", final], "compose")

    # Measure what we shipped.
    proc = _run([_ffmpeg(), "-hide_banner", "-nostats", "-i", final, "-af",
                 f"loudnorm=I={LOUDNESS_TARGET}:TP={TRUE_PEAK_TARGET}:print_format=json", "-f", "null", "-"], "final loudness")
    fm = _loudnorm_json(proc.stderr)
    loop_diff = None
    if episode.get("ending") == "loop":
        loop_diff = _frame_diff(final, 0.0, total - 1.5 / FPS, work_dir)

    manifest = {
        "schema": 2, "episode_no": episode["episode_no"], "final": final, "duration": total,
        "inputs": g.inputs + [{"index": None, "kind": "captions", "path": ass, "via": "subtitles filter"}],
        "music_inputs": len([i for i in g.inputs if i["kind"] in MUSIC_KINDS]), "bed_file": bed_file,
        "music_drop": {"window": [round(drop[0], 3), round(drop[1], 3)]} if drop else None,
        "stat_card": stat, "chant": chant_events,
        "sfx": [{"name": e["name"], "file": os.path.basename(e["file"]), "at": e["at"], "shot": e["shot"],
                 "source": e["source"]} for e in events],
        "cut_whoosh": settings.cut_whoosh(), "duck_db": DUCK_DB, "duck_windows": voiced_windows(timing),
        "timeline": [{"shot": s["index"], "beat": s["beat"], "start": s["start"], "duration": s["duration"],
                      "clip": s["clip"], "punch": bool(s.get("punch"))} for s in shots],
        "tail": tail, "gains": {"narration": NARRATION_GAIN, "sfx": SFX_GAIN, "room_tone": ROOM_TONE_GAIN,
                                "chant": CHANT_GAIN if chant_events else None, "bed": BED_GAIN if bed_file else None},
        "loudnorm": {"target_I": LOUDNESS_TARGET, "target_TP": TRUE_PEAK_TARGET, "first_pass": m,
                     "final_I": float(fm["input_i"]), "final_TP": float(fm["input_tp"])},
        "loop_last_to_first_diff": loop_diff, "warnings": warnings, "graph_file": graph_file,
    }
    manifest_file = os.path.join(work_dir, "compose_manifest.json")
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    for w in warnings:
        logger.warning(w)
    logger.info(f"final: {final} ({fm['input_i']} LUFS, {fm['input_tp']} dBTP)")
    return {"final_file": final, "compose_manifest": manifest_file}
