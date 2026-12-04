"""QC gate (Paste 6, with the Dec 4 update and Paste 10's endings).

Every check is named and fails loudly. run_all(ctx) returns the report; the
runner's "qc" stage raises on the first failed check, naming it. Nothing ships
unless QC passes: no partial packaging, no silent fixes.

Loop endings run loop_line (schema 1 only: the script loops back to its
premise line) and loop_visual. Cliffhanger endings run cliffhanger_line and
tail_sfx instead, and the two loop checks are reported as skipped.
"""

import json
import os
import re
import subprocess
import tempfile

from app.cuberton import setup_check

WIDTH, HEIGHT, FPS = 1080, 1920, "30/1"
DURATION_MIN, DURATION_MAX = 60.0, 90.0
TARGET_MIN, TARGET_MAX = 70.0, 80.0
LOUDNESS_TARGET, LOUDNESS_TOL = -14.0, 1.0
TRUE_PEAK_MAX = -1.0
SSIM_MIN = 0.85
TAIL_WINDOW = 2.5


class QCError(RuntimeError):
    def __init__(self, check: str, detail: str, report: dict):
        self.check = check
        self.report = report
        super().__init__(f"QC check '{check}' failed: {detail}")


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9']", "", word.lower())


def _words(text: str) -> list[str]:
    return [w for w in (_norm(x) for x in text.split()) if w]


def _probe(path: str) -> dict:
    proc = subprocess.run([setup_check.ffprobe_path(), "-v", "error", "-print_format", "json", "-show_streams",
                           "-show_format", path], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe could not read {path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def measure_loudness(path: str) -> dict:
    proc = subprocess.run([setup_check.ffmpeg_path(), "-hide_banner", "-nostats", "-i", path, "-af",
                           "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"],
                          capture_output=True, text=True)
    text = proc.stderr
    data = json.loads(text[text.rfind("{"):text.rfind("}") + 1])
    return {"integrated": float(data["input_i"]), "true_peak": float(data["input_tp"]), "lra": float(data["input_lra"])}


def _frame(path: str, t: float, out: str):
    subprocess.run([setup_check.ffmpeg_path(), "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", path,
                    "-frames:v", "1", out], capture_output=True, check=True)


def video_duration(path: str) -> float | None:
    """The picture's own length (the container duration can include a longer audio tail)."""
    proc = subprocess.run([setup_check.ffprobe_path(), "-v", "error", "-select_streams", "v:0",
                           "-show_entries", "stream=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return None


def frame_ssim(path: str, t_a: float, t_b: float) -> float:
    with tempfile.TemporaryDirectory(prefix="cuberton_qc_") as tmp:
        a, b = os.path.join(tmp, "a.png"), os.path.join(tmp, "b.png")
        _frame(path, t_a, a)
        _frame(path, t_b, b)
        proc = subprocess.run([setup_check.ffmpeg_path(), "-hide_banner", "-i", a, "-i", b, "-lavfi", "ssim",
                               "-f", "null", "-"], capture_output=True, text=True)
        m = re.search(r"All:([0-9.]+)", proc.stderr)
        return float(m.group(1)) if m else 0.0


def frame_is_black(path: str, t: float) -> bool:
    from PIL import Image, ImageStat

    with tempfile.TemporaryDirectory(prefix="cuberton_qc_") as tmp:
        f = os.path.join(tmp, "f.png")
        _frame(path, t, f)
        with Image.open(f) as im:
            return max(ImageStat.Stat(im.convert("L")).mean) < 8


DAY_LIGHTNESS = (105, 135)  # research target for day scenes (mean luma, 0-255)
DAY_SATURATION = (45, 65)  # percent, mean HSV saturation


def frame_look(path: str, t: float) -> tuple[float, float]:
    """Mean lightness (0-255) and mean saturation (percent) of one frame."""
    from PIL import Image, ImageStat

    with tempfile.TemporaryDirectory(prefix="cuberton_qc_") as tmp:
        f = os.path.join(tmp, "f.png")
        _frame(path, t, f)
        with Image.open(f) as im:
            light = ImageStat.Stat(im.convert("L")).mean[0]
            sat = ImageStat.Stat(im.convert("HSV")).mean[1] / 255 * 100
    return light, sat


def look_warnings(path: str, duration: float) -> list[str]:
    """Day-scene look check (before the twist, which may change the sky): a warning, never a fail."""
    out = []
    try:
        samples = [frame_look(path, duration * f) for f in (0.1, 0.25, 0.4, 0.55)]
    except (OSError, subprocess.CalledProcessError):
        return out
    light = sum(x[0] for x in samples) / len(samples)
    sat = sum(x[1] for x in samples) / len(samples)
    if not DAY_LIGHTNESS[0] <= light <= DAY_LIGHTNESS[1]:
        out.append(f"day-scene lightness {light:.0f} is outside the {DAY_LIGHTNESS[0]}-{DAY_LIGHTNESS[1]} target")
    if not DAY_SATURATION[0] <= sat <= DAY_SATURATION[1]:
        out.append(f"day-scene saturation {sat:.0f}% is outside the {DAY_SATURATION[0]}-{DAY_SATURATION[1]}% target")
    return out


def _scan_for_upload_post(package_dir: str) -> list[str]:
    hits = []
    for root, _dirs, files in os.walk(package_dir):
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as f:
                    if re.search(r"^\s*(from|import)\s+\S*upload_post", f.read(), re.M):
                        hits.append(path)
    return hits


def run_all(ctx: dict, final: str | None = None, raise_on_fail: bool = True) -> dict:
    """Run every check in order; returns {checks: [...], warnings: [...], passed}."""
    from app.cuberton import script as script_mod

    episode = ctx["episode"]
    work = ctx["work_dir"]
    final = final or ctx.get("final_file") or os.path.join(work, "final.mp4")
    ending = episode.get("ending", "loop")
    schema2 = episode.get("schema") == 2
    report = {"episode_no": episode["episode_no"], "final": final, "ending": ending, "checks": [], "warnings": []}

    def record(name, ok, value, skipped=False):
        status = "skipped" if skipped else ("pass" if ok else "FAIL")
        report["checks"].append({"check": name, "status": status, "value": value})
        if not ok and not skipped and raise_on_fail:
            report["passed"] = False
            raise QCError(name, str(value), report)

    info = _probe(final)
    v = next((s for s in info["streams"] if s.get("codec_type") == "video"), {})
    a = next((s for s in info["streams"] if s.get("codec_type") == "audio"), {})
    fmt = {"width": v.get("width"), "height": v.get("height"), "r_frame_rate": v.get("r_frame_rate"),
           "video": v.get("codec_name"), "audio": a.get("codec_name")}
    record("format_contract", fmt == {"width": WIDTH, "height": HEIGHT, "r_frame_rate": FPS, "video": "h264",
                                      "audio": "aac"}, fmt)

    duration = float(info["format"]["duration"])
    record("duration_window", DURATION_MIN <= duration <= DURATION_MAX, round(duration, 2))
    if not TARGET_MIN <= duration <= TARGET_MAX:
        report["warnings"].append(f"duration {duration:.1f}s is outside the {TARGET_MIN:.0f}-{TARGET_MAX:.0f}s research target")
    report["warnings"].extend(look_warnings(final, duration))

    loud = measure_loudness(final)
    record("loudness", abs(loud["integrated"] - LOUDNESS_TARGET) <= LOUDNESS_TOL and loud["true_peak"] <= TRUE_PEAK_MAX + 0.3,
           loud)

    with open(ctx.get("captions_words") or os.path.join(work, "captions_words.json"), encoding="utf-8") as f:
        words = json.load(f)
    premise = script_mod.premise_line(episode)
    pw = _words(premise)
    head = [_norm(w["word"]) for w in words[:len(pw)]]
    from app.cuberton import settings

    limit = settings.hook_by_seconds() if schema2 else 2.0
    first_ok = bool(words) and words[0]["start"] <= 2.0 and head == pw
    hook_end = words[len(pw) - 1]["end"] if len(words) >= len(pw) else None
    record("premise_first_two_seconds", first_ok and (not schema2 or (hook_end or 99) <= limit + 0.5),
           {"first_word_start": words[0]["start"] if words else None, "hook_spoken_by": hook_end,
            "first_words": head})
    if schema2 and hook_end and hook_end > limit:
        report["warnings"].append(f"the rule line ends at {hook_end:.2f}s (target: spoken by {limit:.1f}s)")

    tail_words = [_norm(w["word"]) for w in words]
    if ending == "loop":
        if schema2:
            record("loop_line", True, "schema 2 loop: the picture loops (checked by loop_visual)", skipped=True)
        else:
            record("loop_line", tail_words[-len(pw):] == pw, {"last_words": tail_words[-len(pw):]})
        last = min(duration, video_duration(final) or duration) - 0.2
        ssim = frame_ssim(final, 0.2, last)
        record("loop_visual", ssim >= SSIM_MIN, {"ssim": round(ssim, 3), "frames": [0.2, round(last, 2)]})
        record("cliffhanger_line", True, "loop ending", skipped=True)
        record("tail_sfx", True, "loop ending", skipped=True)
    else:
        record("loop_line", True, "cliffhanger ending", skipped=True)
        record("loop_visual", True, "cliffhanger ending", skipped=True)
        bridge = _words(episode.get("bridge_line", "").rstrip("—–- "))
        record("cliffhanger_line", tail_words[-len(bridge):] == bridge, {"last_words": tail_words[-len(bridge):],
                                                                         "bridge": bridge})
        with open(ctx.get("compose_manifest") or os.path.join(work, "compose_manifest.json"), encoding="utf-8") as f:
            man = json.load(f)
        tail_file = os.path.basename(episode.get("tail_sfx", ""))
        events = [e for e in man.get("sfx", []) if os.path.basename(e.get("file", e.get("name", ""))) == tail_file
                  or e.get("name") == os.path.splitext(tail_file)[0]]
        in_tail = [e for e in events if e["at"] >= duration - TAIL_WINDOW]
        record("tail_sfx", bool(in_tail), {"tail_sfx": tail_file, "events_in_last_2.5s": [e["at"] for e in in_tail]})

    violations = script_mod.validate_script(open(os.path.join(work, "script.txt"), encoding="utf-8").read(), episode)
    record("one_hook_recheck", not violations, violations or "0 violations")

    with open(ctx.get("compose_manifest") or os.path.join(work, "compose_manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    cards = man.get("stat_card", {}).get("overlay_count", 0) if man.get("stat_card") else 0
    record("at_most_one_stat_card", cards <= 1, cards)

    music = [i for i in man["inputs"] if i.get("kind") == "music" or i.get("kind", "").startswith("music")]
    music = [i for i in music if not man.get("bed_file")]
    uploads = _scan_for_upload_post(os.path.dirname(os.path.abspath(__file__)))
    record("no_music", not music and not uploads, {"music_inputs": len(music), "upload_post_imports": uploads})

    if schema2:
        names = script_mod.narrator_name_violations([w["word"] for w in words] + [" ".join(w["word"] for w in words)])
        record("narrator_never_named", not names, names or "never named")
        if not frame_is_black(final, 0.0):
            record("frame0_not_black", True, "frame 0 shows the hook picture")
        else:
            record("frame0_not_black", False, "frame 0 is black")
    report["passed"] = all(c["status"] != "FAIL" for c in report["checks"])
    path = os.path.join(work, "qc_report.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    report["file"] = path
    return report
