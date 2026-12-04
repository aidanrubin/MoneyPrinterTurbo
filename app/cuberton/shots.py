"""The drop-in shot contract.

Episode shots are rendered OUTSIDE the pipeline (Blender or Roblox Studio)
and dropped into assets/cuberton/epNNN/. Beat K's shot is shot_KK.mp4 or
shot_KK.png with a shot_KK.json sidecar. The loop beat (the episode's last
beat) never has a file: it reuses beat 1's shot. A missing or invalid drop-in
is a loud failure; nothing is ever substituted.
"""

import json
import os
import re
import subprocess
import tempfile

from PIL import Image

from app.cuberton import assets, setup_check
from app.cuberton.bible import Bible

WIDTH, HEIGHT = 1080, 1920
FPS = 30
DURATION_TOLERANCE = 1.0
MIN_TARGET, MAX_TARGET = 3.0, 12.0
SOURCES = ("blender", "studio")
EXTENSIONS = (".mp4", ".png")
PALETTE_SAMPLE = (96, 54)
PALETTE_TOLERANCE = 26
PALETTE_MIN_FRACTION = 0.001
SIDECAR_FIELDS = ("beat", "location", "cast", "source")


class ShotContractError(RuntimeError):
    """One or more drop-ins are missing or break the contract."""


# ---------------------------------------------------------------- paths

def episode_dir(episode_no: int) -> str:
    return os.path.join(assets.assets_root(), f"ep{episode_no:03d}")


def loop_beat(episode: dict) -> int:
    return episode["beats"][-1].get("beat", len(episode["beats"]))


def beat_no(beat: dict, index: int) -> int:
    return beat.get("beat", index + 1)


def expected_shot_paths(episode_no: int, beat_number: int) -> list[str]:
    base = os.path.join(episode_dir(episode_no), f"shot_{beat_number:02d}")
    return [base + ext for ext in EXTENSIONS]


def sidecar_path(shot_path: str) -> str:
    return os.path.splitext(shot_path)[0] + ".json"


def find_shot(episode_no: int, beat_number: int) -> tuple[str | None, list[str]]:
    """Return (path, problems): the one existing drop-in for the beat, if any."""
    paths = expected_shot_paths(episode_no, beat_number)
    present = [p for p in paths if os.path.isfile(p)]
    if not present:
        return None, [f"beat {beat_number}: missing drop-in, expected {paths[0]} or {paths[1]}"]
    if len(present) > 1:
        return None, [f"beat {beat_number}: ambiguous drop-in, both {present[0]} and {present[1]} exist; keep one"]
    return present[0], []


# ---------------------------------------------------------------- durations

def split_sentences(script_text: str) -> list[str]:
    text = " ".join(line.strip() for line in script_text.splitlines() if line.strip())
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def beat_targets(script_text: str, beats: list[dict], narration_duration: float) -> list[dict]:
    """Assign sentences to beats in order (at least one each, split by sentence count)
    and give each beat narration_duration x its word share, clamped to 3-12 s."""
    sentences = split_sentences(script_text)
    if len(sentences) < len(beats):
        raise ShotContractError(f"script has {len(sentences)} sentences for {len(beats)} beats; each beat needs one")
    base, extra = divmod(len(sentences), len(beats))
    groups, start = [], 0
    for i in range(len(beats)):
        size = base + (1 if i < extra else 0)
        groups.append(sentences[start:start + size])
        start += size
    total_words = sum(len(s.split()) for s in sentences)
    targets = []
    for i, (beat, group) in enumerate(zip(beats, groups)):
        words = sum(len(s.split()) for s in group)
        raw = narration_duration * words / total_words
        targets.append({
            "beat": beat_no(beat, i),
            "sentences": group,
            "words": words,
            "target_duration": round(min(MAX_TARGET, max(MIN_TARGET, raw)), 3),
        })
    return targets


# ---------------------------------------------------------------- media

def _ffprobe(path: str) -> dict:
    ffprobe = setup_check.ffprobe_path()
    if not ffprobe:
        raise ShotContractError("ffprobe not found on PATH; run python -m app.cuberton --check-setup")
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise ShotContractError(f"ffprobe could not read {path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def _mp4_problems(path: str, target: float | None) -> tuple[list[str], float | None]:
    info = _ffprobe(path)
    video = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    if not video:
        return ["no video stream"], None
    v = video[0]
    problems = []
    if (v.get("width"), v.get("height")) != (WIDTH, HEIGHT):
        problems.append(f"resolution {v.get('width')}x{v.get('height')}, expected {WIDTH}x{HEIGHT}")
    if v.get("codec_name") != "h264":
        problems.append(f"codec {v.get('codec_name')}, expected h264")
    if v.get("pix_fmt") != "yuv420p":
        problems.append(f"pixel format {v.get('pix_fmt')}, expected yuv420p")
    for key in ("r_frame_rate", "avg_frame_rate"):
        if v.get(key) != f"{FPS}/1":
            problems.append(f"{key} {v.get(key)}, expected exactly {FPS}/1")
    duration = float(info.get("format", {}).get("duration") or v.get("duration") or 0.0)
    if target is not None and abs(duration - target) > DURATION_TOLERANCE:
        problems.append(f"duration {duration:.2f}s, expected {target:.2f}s +/- {DURATION_TOLERANCE:.1f}s")
    return problems, duration


def _png_problems(path: str) -> list[str]:
    with Image.open(path) as im:
        if im.size != (WIDTH, HEIGHT):
            return [f"resolution {im.size[0]}x{im.size[1]}, expected {WIDTH}x{HEIGHT}"]
    return []


def _middle_frame(path: str, duration: float, out_png: str) -> str:
    ffmpeg = setup_check.ffmpeg_path()
    if not ffmpeg:
        raise ShotContractError("ffmpeg not found on PATH; run python -m app.cuberton --check-setup")
    proc = subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-ss", f"{duration / 2.0:.3f}", "-i", path, "-frames:v", "1", out_png],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not os.path.isfile(out_png):
        raise ShotContractError(f"ffmpeg could not extract the middle frame of {path}: {proc.stderr.strip()}")
    return out_png


def _hex_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def validate_palette(frame_png_path: str, cast_ids: list[str], bible: Bible) -> list[str]:
    """Each cast member's signature color must cover >= 0.1% of a 96x54 sample (+/-26 per channel).

    A floor, not an identity proof: the sidecar/beat match is the identity check."""
    with Image.open(frame_png_path) as im:
        sample = im.convert("RGB").resize(PALETTE_SAMPLE, Image.Resampling.BILINEAR)
        pixels = list(sample.get_flattened_data() if hasattr(sample, "get_flattened_data") else sample.getdata())
    problems = []
    for char_id in cast_ids:
        char = bible.character(char_id)
        target = _hex_rgb(char["signature_color"])
        hits = sum(1 for p in pixels if all(abs(p[k] - target[k]) <= PALETTE_TOLERANCE for k in range(3)))
        fraction = hits / len(pixels)
        if fraction < PALETTE_MIN_FRACTION:
            problems.append(
                f"palette: {char['name']} ({char_id}) signature color {char['signature_color']} "
                f"covers {fraction * 100:.3f}% of the frame, needs >= {PALETTE_MIN_FRACTION * 100:.1f}%"
            )
    return problems


# ---------------------------------------------------------------- validation

def validate_shot(path: str, beat: dict, bible: Bible, target_duration: float | None = None) -> list[str]:
    """Problems with one drop-in (empty = valid). Stops at the first check that makes
    later checks meaningless (no file, no sidecar)."""
    if not os.path.isfile(path):
        return [f"missing file {path}"]
    name = os.path.basename(path)
    match = re.fullmatch(r"shot_(\d{2})\.(mp4|png)", name)
    if not match:
        return [f"{name}: filename must be shot_KK.mp4 or shot_KK.png"]
    kk = int(match.group(1))

    side = sidecar_path(path)
    if not os.path.isfile(side):
        return [f"{name}: missing sidecar {side}"]
    try:
        with open(side, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        return [f"{name}: sidecar {side} does not parse: {e}"]
    if not isinstance(meta, dict):
        return [f"{name}: sidecar must be a JSON object"]

    problems = []
    for field in SIDECAR_FIELDS:
        if field not in meta:
            problems.append(f"{name}: sidecar missing field '{field}'")
    if problems:
        return problems
    if not isinstance(meta["beat"], int) or meta["beat"] != kk:
        problems.append(f"{name}: sidecar beat {meta['beat']!r} must equal the filename's beat {kk}")
    if meta["location"] not in bible.locations:
        problems.append(f"{name}: sidecar location '{meta['location']}' is not a bible location id")
    if not isinstance(meta["cast"], list) or not all(isinstance(c, str) for c in meta["cast"]):
        problems.append(f"{name}: sidecar cast must be a list of character ids")
    else:
        for c in meta["cast"]:
            if c not in bible.characters:
                problems.append(f"{name}: sidecar cast id '{c}' is not a bible character id")
    if meta["source"] not in SOURCES:
        problems.append(f"{name}: sidecar source {meta['source']!r} must be one of {SOURCES}")

    expected_beat = beat.get("beat")
    if expected_beat is not None and kk != expected_beat:
        problems.append(f"{name}: file is for beat {kk} but was checked against beat {expected_beat}")
    if meta["location"] != beat["location"]:
        problems.append(f"{name}: location '{meta['location']}' does not match beat {kk}'s location '{beat['location']}'")
    if isinstance(meta["cast"], list) and set(meta["cast"]) != set(beat["cast"]):
        problems.append(f"{name}: cast {sorted(meta['cast'])} does not match beat {kk}'s cast {sorted(beat['cast'])}")

    duration = None
    if path.endswith(".mp4"):
        media, duration = _mp4_problems(path, target_duration)
    else:
        media = _png_problems(path)
    problems += [f"{name}: {p}" for p in media]
    if media:
        return problems

    with tempfile.TemporaryDirectory(prefix="cuberton_frame_") as tmp:
        frame = _middle_frame(path, duration, os.path.join(tmp, "mid.png")) if path.endswith(".mp4") else path
        problems += [f"{name}: {p}" for p in validate_palette(frame, beat["cast"], bible)]
    return problems


def media_duration(path: str) -> float | None:
    if not path.endswith(".mp4"):
        return None
    info = _ffprobe(path)
    return float(info.get("format", {}).get("duration") or 0.0)


# ---------------------------------------------------------------- work order

def write_shot_list(episode: dict, targets: list[dict], bible: Bible | None = None) -> str:
    from app.cuberton.bible import default_bible

    bible = bible or default_bible()
    n = episode["episode_no"]
    out_dir = episode_dir(n)
    os.makedirs(out_dir, exist_ok=True)
    root = assets.assets_root()
    rel = lambda p: os.path.relpath(p, os.path.dirname(root))  # noqa: E731
    by_beat = {t["beat"]: t for t in targets}
    loop = loop_beat(episode)
    lines = [
        f"# Episode {n} — SHOT LIST (work order)",
        "",
        f"Hook: {episode['hook']}",
        "",
        "## The drop-in contract",
        "",
        f"- Put beat K's shot in `{rel(out_dir)}/` as `shot_KK.mp4` or `shot_KK.png` (KK = two digits).",
        f"- Beat {loop} is the loop beat: it has NO file of its own and reuses beat 1's shot.",
        f"- `.mp4`: exactly {WIDTH}x{HEIGHT}, H.264 yuv420p, exactly {FPS} fps, within +/-{DURATION_TOLERANCE:.1f} s of the beat's target duration.",
        f"- `.png`: exactly {WIDTH}x{HEIGHT}; the compositor holds it for the beat's target duration.",
        "- Every shot needs a sidecar `shot_KK.json`: "
        '`{"beat": K, "location": "<bible location id>", "cast": ["<character id>", ...], "source": "blender" | "studio"}`.',
        "- The sidecar's location and cast must equal the beat's below. Each cast member's signature color must be visible.",
        "- No text in frames: signs, paddles and licences stay blank; lettering is composited in post.",
        "",
    ]
    for i, beat in enumerate(episode["beats"]):
        k = beat_no(beat, i)
        t = by_beat[k]
        loc = bible.location(beat["location"])
        lines.append(f"## Beat {k}" + (" — LOOP (reuses beat 1's shot, no file)" if k == loop else ""))
        lines.append("")
        if k != loop:
            paths = expected_shot_paths(n, k)
            lines.append(f"- Files: `{os.path.basename(paths[0])}` or `{os.path.basename(paths[1])}` + `shot_{k:02d}.json`")
        lines.append(f"- Location: {loc['name']} (`{beat['location']}`) — set `{rel(assets.set_blend(beat['location']))}`, "
                     f"plates `{rel(assets.plate_path(beat['location'], 'wide'))}`, `{rel(assets.plate_path(beat['location'], 'medium'))}`")
        lines.append(f"- Camera: {'CAM_wide' if k == 1 else 'CAM_medium'}")
        lines.append("- Cast:")
        for c in beat["cast"]:
            ch = bible.character(c)
            lines.append(f"  - {ch['name']} (`{c}`, signature {ch['signature_color']}) — `{rel(assets.char_blend(c))}`")
        lines.append(f"- Action: {beat['action']}")
        lines.append(f"- Target duration: {t['target_duration']:.2f} s")
        lines.append(f"- Narration: {' '.join(t['sentences'])}")
        lines.append("")
    path = os.path.join(out_dir, "SHOT_LIST.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path
