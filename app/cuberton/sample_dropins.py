"""TEST tool: make a complete, contract-valid set of drop-ins for one episode.

python -m app.cuberton --make-sample-dropins N

Never used by the visuals stage. For each beat (except the loop beat) it
renders a still in Blender from the beat's set (CAM_wide for beat 1,
CAM_medium otherwise) with the beat's cast rigs on the MARK_ empties, encodes
it with ffmpeg to the beat's target duration, and writes the sidecar.
Its only purpose is proving the whole chain end to end.
"""

import json
import os
import subprocess
import tempfile

from loguru import logger

from app.cuberton import assets, blender_build, setup_check, shots
from app.cuberton.bible import load_bible
from app.cuberton.episodes import get_episode


class SampleDropinError(RuntimeError):
    pass


def _narration_duration(work_dir: str) -> float:
    path = os.path.join(work_dir, "narration.mp3")
    if not os.path.isfile(path):
        raise SampleDropinError(f"{path} not found; run --episode N --stop-at voiceover first")
    info = shots._ffprobe(path)
    return float(info["format"]["duration"])


def _cast_for_render(cast: list[str]) -> list[dict]:
    """Cast members with their floor markers, in cast order (MARK_1, MARK_2, MARK_3).

    Willa's master already walks the dog at her right side (screen-left), so the
    dog is not stood up twice; Willa takes the right-hand marker (MARK_2) so her
    dog lands mid-frame instead of off the left edge."""
    members = list(cast)
    if "fern" in members and "dog" in members:
        members.remove("dog")
        others = [c for c in members if c != "fern"]
        free = ["MARK_1", "MARK_3"]
        placed = [{"id": "fern", "marker": "MARK_2"}]
        placed += [{"id": c, "marker": free[i]} for i, c in enumerate(others)]
        return placed
    return [{"id": c, "marker": f"MARK_{i}"} for i, c in enumerate(members, start=1)]


def make_sample_dropins(episode_no: int) -> list[str]:
    from app.cuberton.runner import work_dir

    if not setup_check.check_tools():
        return []
    bible = load_bible()
    missing = assets.ensure_pack(bible)
    if missing:
        raise SampleDropinError("asset pack incomplete (run --build-pack first); missing:\n" + "\n".join(missing))
    episode = get_episode(episode_no, bible=bible)
    wd = work_dir(episode_no)
    script_file = os.path.join(wd, "script.txt")
    if not os.path.isfile(script_file):
        raise SampleDropinError(f"{script_file} not found; run --episode {episode_no} --stop-at voiceover first")
    with open(script_file, encoding="utf-8") as f:
        script_text = f.read()
    targets = {t["beat"]: t for t in shots.beat_targets(script_text, episode["beats"], _narration_duration(wd))}
    loop = shots.loop_beat(episode)
    out_dir = shots.episode_dir(episode_no)
    os.makedirs(out_dir, exist_ok=True)

    written = []
    with tempfile.TemporaryDirectory(prefix="cuberton_samples_") as tmp:
        jobs = []
        for i, beat in enumerate(episode["beats"]):
            k = shots.beat_no(beat, i)
            if k == loop:
                continue
            jobs.append({
                "beat": k,
                "set": assets.set_blend(beat["location"]),
                "camera": "CAM_wide" if k == 1 else "CAM_medium",
                "cast": [dict(m, blend=assets.char_blend(m["id"])) for m in _cast_for_render(beat["cast"])],
                "out": os.path.join(tmp, f"still_{k:02d}.png"),
            })
        jobs_file = os.path.join(tmp, "jobs.json")
        with open(jobs_file, "w", encoding="utf-8") as f:
            json.dump(jobs, f)
        blender_build._run_blender("sample_shot.py", ["--jobs", jobs_file], f"sample stills for episode {episode_no}")

        ffmpeg = setup_check.ffmpeg_path()
        for job, beat in zip(jobs, [b for i, b in enumerate(episode["beats"]) if shots.beat_no(b, i) != loop]):
            k = job["beat"]
            mp4, png = shots.expected_shot_paths(episode_no, k)
            if os.path.exists(png):
                os.remove(png)  # one drop-in per beat
            frames = max(1, round(targets[k]["target_duration"] * shots.FPS))
            cmd = [ffmpeg, "-v", "error", "-y", "-loop", "1", "-framerate", str(shots.FPS), "-i", job["out"],
                   "-frames:v", str(frames), "-r", str(shots.FPS), "-vf", f"scale={shots.WIDTH}:{shots.HEIGHT}",
                   "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                raise SampleDropinError(f"ffmpeg failed for beat {k}: {proc.stderr.strip()}")
            with open(shots.sidecar_path(mp4), "w", encoding="utf-8") as f:
                json.dump({"beat": k, "location": beat["location"], "cast": beat["cast"], "source": "blender"}, f, indent=2)
            written += [mp4, shots.sidecar_path(mp4)]
            logger.info(f"sample drop-in beat {k}: {os.path.basename(mp4)} ({frames} frames)")
    return written
