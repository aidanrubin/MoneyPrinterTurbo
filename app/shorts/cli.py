"""Command line for the "In this town" shorts generator.

    python -m app.shorts script  shorts/stories/001-yart.yaml   # print script for review
    python -m app.shorts preview shorts/stories/001-yart.yaml   # voice + a few look-test stills
    python -m app.shorts render  shorts/stories/001-yart.yaml   # full video (needs approved: true)

Output goes to storage/shorts/<id>/. Nothing is ever uploaded.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from loguru import logger

from app.shorts.script_view import render_script
from app.shorts.spec import SpecError, load_spec

ROOT = Path(__file__).resolve().parents[2]
SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")


def workdir_for(spec) -> Path:
    return ROOT / "storage" / "shorts" / spec.id


def blender_cmd() -> list[str]:
    """How to run Blender's Python. Free options, in order:

    1. SHORTS_BLENDER_PYTHON: a Python with the ``bpy`` wheel (pip install bpy)
    2. SHORTS_BLENDER: a Blender binary (run as ``blender -b -P``)
    3. ``blender`` on PATH
    """
    py = os.environ.get("SHORTS_BLENDER_PYTHON")
    if py:
        return [py, str(SCENE_SCRIPT), "--"]
    exe = os.environ.get("SHORTS_BLENDER") or shutil.which("blender")
    if exe:
        return [exe, "-b", "--factory-startup", "-P", str(SCENE_SCRIPT), "--"]
    raise SystemExit(
        "Blender not found. Install it free from blender.org (set SHORTS_BLENDER), or "
        "`pip install bpy` into a Python matching its version and set SHORTS_BLENDER_PYTHON."
    )


def cmd_script(args) -> int:
    spec = load_spec(args.spec)
    text = render_script(spec)
    out = workdir_for(spec)
    out.mkdir(parents=True, exist_ok=True)
    (out / "script.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


def _ensure_audio(spec, wd: Path, rebuild: bool) -> dict:
    from app.shorts import audio

    tl_path = wd / "timeline.json"
    if tl_path.exists() and (wd / "mix.wav").exists() and not rebuild:
        if tl_path.stat().st_mtime >= spec.path.stat().st_mtime:
            return json.loads(tl_path.read_text())
    return audio.build(spec, wd)


def _run_blender(extra: list[str]) -> None:
    cmd = blender_cmd() + extra
    logger.info("blender: " + " ".join(extra))
    subprocess.run(cmd, check=True)


def cmd_preview(args) -> int:
    spec = load_spec(args.spec)
    wd = workdir_for(spec)
    tl = _ensure_audio(spec, wd, args.rebuild_audio)
    if args.times:
        times = [float(x) for x in args.times.split(",")]
    else:
        times = []
        for s in tl["shots"]:
            mid = s.get("shout_start", (s["start"] + s["end"]) / 2)
            times.append(round(min(s["end"] - 0.05, mid + (0.8 if "shout_start" in s else 0)), 2))
        times = sorted(set(times))[: args.max]
    pdir = wd / "preview"
    _run_blender(["--timeline", str(wd / "timeline.json"), "--out", str(pdir), "--res", args.res,
                  "--samples", str(args.samples), "--times", ",".join(str(t) for t in times)])
    from app.shorts.compose import compose_still

    for t in times:
        src = pdir / f"still_{t:07.2f}.png"
        compose_still(tl, src, t, pdir / f"final_{t:07.2f}.jpg")
    print(f"preview stills in {pdir}")
    return 0


def cmd_render(args) -> int:
    spec = load_spec(args.spec)
    if not spec.approved and not args.i_approved_this_script:
        print(
            "Refusing to render: this script has not been approved.\n"
            f"Review it with `python -m app.shorts script {args.spec}`, then set "
            "`approved: true` in the spec."
        )
        return 2
    wd = workdir_for(spec)
    tl = _ensure_audio(spec, wd, args.rebuild_audio)
    frames = wd / "frames"
    _run_blender(["--timeline", str(wd / "timeline.json"), "--out", str(frames), "--fps", str(args.render_fps),
                  "--res", args.res, "--samples", str(args.samples)])
    from app.shorts.compose import compose_video

    out = Path(args.output) if args.output else wd / f"{spec.id}.mp4"
    compose_video(tl, frames, args.render_fps, wd / "mix.wav", out)
    print(f"done: {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.shorts", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("script", help="print the script for review")
    p.add_argument("spec")
    p.set_defaults(fn=cmd_script)
    for name, fn in (("preview", cmd_preview), ("render", cmd_render)):
        p = sub.add_parser(name)
        p.add_argument("spec")
        p.add_argument("--res", default="720x1280", help="3D render size (upscaled to 1080x1920)")
        p.add_argument("--samples", type=int, default=8)
        p.add_argument("--rebuild-audio", action="store_true")
        p.set_defaults(fn=fn)
    sub.choices["preview"].add_argument("--times", default="")
    sub.choices["preview"].add_argument("--max", type=int, default=8)
    sub.choices["render"].add_argument("--render-fps", type=int, default=15)
    sub.choices["render"].add_argument("--output", default="")
    sub.choices["render"].add_argument("--i-approved-this-script", action="store_true",
                                       help="skip the approval check (use only after reviewing)")
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except SpecError as e:
        print(f"spec error: {e}", file=sys.stderr)
        return 2
