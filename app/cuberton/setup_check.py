"""Setup check: the three external tools this mode's visuals route needs.

``check_tools()`` reports each tool as FOUND (path + version) or MISSING, with
free install instructions for anything missing. Callers stop cleanly (exit 0,
no traceback, no files written) when it returns False.
"""

import os
import plistlib
import shutil
import subprocess

BLENDER_APP_BINARY = "/Applications/Blender.app/Contents/MacOS/Blender"
ROBLOX_STUDIO_APP = "/Applications/RobloxStudio.app"

INSTALL_HELP = {
    "Blender": (
        "Free download: https://www.blender.org/download/ — get the macOS Apple Silicon build, "
        "open the .dmg, drag Blender into Applications. Or with Homebrew: brew install --cask blender"
    ),
    "Roblox Studio": (
        "Free download: https://create.roblox.com/ — sign in with a free Roblox account, download "
        "Studio, run the installer so RobloxStudio.app lands in Applications."
    ),
    "ffmpeg + ffprobe": (
        "With Homebrew: brew install ffmpeg. Or download a static macOS build from "
        "https://evermeet.cx/ffmpeg/ and put ffmpeg and ffprobe on your PATH. (Paste 5 needs ffmpeg too.)"
    ),
}

# Blender renders every shot (Paste 11), so Studio is only for optional hand-made drop-ins.
OPTIONAL_TOOLS = ("Roblox Studio",)

INCOMPLETE_MESSAGE = "SETUP INCOMPLETE — install the above and re-run"


def _first_line(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"version unavailable ({type(e).__name__})"
    text = (out.stdout or out.stderr or "").strip()
    return text.splitlines()[0].strip() if text else "version unavailable"


def blender_path() -> str | None:
    found = shutil.which("blender")
    if found:
        return found
    return BLENDER_APP_BINARY if os.path.isfile(BLENDER_APP_BINARY) else None


def ffmpeg_path() -> str | None:
    return shutil.which("ffmpeg")


def ffprobe_path() -> str | None:
    return shutil.which("ffprobe")


def _check_blender() -> tuple[bool, str]:
    path = blender_path()
    if not path:
        return False, "Blender: MISSING"
    return True, f"Blender: FOUND {path} ({_first_line([path, '--version'])})"


def _check_roblox_studio() -> tuple[bool, str]:
    if not os.path.isdir(ROBLOX_STUDIO_APP):
        return False, "Roblox Studio: MISSING"
    version = "version unreadable"
    try:
        with open(os.path.join(ROBLOX_STUDIO_APP, "Contents", "Info.plist"), "rb") as f:
            version = "version " + str(plistlib.load(f).get("CFBundleShortVersionString", "unknown"))
    except (OSError, plistlib.InvalidFileException):
        pass
    return True, f"Roblox Studio: FOUND {ROBLOX_STUDIO_APP} ({version})"


def _check_ffmpeg() -> tuple[bool, str]:
    ffmpeg, ffprobe = ffmpeg_path(), ffprobe_path()
    if not ffmpeg or not ffprobe:
        missing = [name for name, p in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)) if not p]
        return False, f"ffmpeg + ffprobe: MISSING ({', '.join(missing)} not on PATH)"
    return True, f"ffmpeg + ffprobe: FOUND {ffmpeg}, {ffprobe} ({_first_line([ffmpeg, '-version'])})"


def check_tools(echo=print) -> bool:
    """Print FOUND/MISSING per tool; return True only when every tool is FOUND."""
    results = {
        "Blender": _check_blender(),
        "Roblox Studio": _check_roblox_studio(),
        "ffmpeg + ffprobe": _check_ffmpeg(),
    }
    all_found = True
    for name, (found, line) in results.items():
        echo(line)
        if not found and name in OPTIONAL_TOOLS:
            echo(f"  (optional: only hand-made Studio drop-ins need it) -> {INSTALL_HELP[name]}")
            continue
        if not found:
            all_found = False
            echo(f"  -> {INSTALL_HELP[name]}")
    if not all_found:
        echo(INCOMPLETE_MESSAGE)
    return all_found
