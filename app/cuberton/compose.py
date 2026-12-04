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

from app.cuberton import assets, setup_check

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
    for path in STAT_CARD_FONTS:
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
        f"[vcat][{card_idx}:v]overlay=x=(W-w)/2:y={STAT_CARD_Y}:"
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
