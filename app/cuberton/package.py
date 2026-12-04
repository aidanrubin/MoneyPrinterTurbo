"""Package stage (Paste 6, Paste 12 Step D, Paste 14 outputs).

Copies the QC-passed final.mp4 to the output folder, writes the posting
sidecar, the cover and grid cover, caption.txt, and records the episode in
produced.json (Paste 7's queue reads it). Posting stays manual: Instagram
Reels first. Nothing here uploads anything.
"""

import datetime as _dt
import json
import os
import shutil
import subprocess

from loguru import logger
from PIL import Image, ImageDraw, ImageFont

from app.cuberton import assets, settings

AUDIENCE_QUESTION = ("What should everyone in Cuberton do next? The most-liked comment becomes the next "
                     "episode's rule.")
DISCLOSURE = "AI-generated video"
COVER_W, COVER_H = 1080, 1920
GRID_W, GRID_H = 1080, 1350
COVER_TEXT_BAND = (0.35, 0.55)
COVER_FONT_SIZE = 120
MAX_HASHTAGS = 3
FONT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                         "resource", "fonts", "cuberton", "LilitaOne-Regular.ttf")


def produced_path() -> str:
    return os.path.join(assets.assets_root(), "produced.json")


def load_produced() -> list[dict]:
    path = produced_path()
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def record_produced(entry: dict) -> list[dict]:
    """Add or update one episode's entry; packaging twice never duplicates it."""
    items = [e for e in load_produced() if e.get("episode_no") != entry["episode_no"]]
    items.append(entry)
    items.sort(key=lambda e: e["episode_no"])
    os.makedirs(os.path.dirname(produced_path()), exist_ok=True)
    with open(produced_path(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    return items


def episode_title(episode: dict) -> str:
    return episode.get("title") or episode["hook"]


def post_caption(episode: dict) -> str:
    from app.cuberton import script

    if episode.get("post_caption"):
        text = episode["post_caption"].strip()
    else:
        text = f"Cuberton — Episode {episode['episode_no']}\n{script.premise_line(episode)}"
    tags = [t for t in episode.get("hashtags", ["#cuberton", "#inthistown"]) if t.startswith("#")][:MAX_HASHTAGS]
    lines = [text]
    if episode.get("part") and episode["part"] not in text:
        lines.append(f"Part {episode['part']}")
    if tags:
        lines.append(" ".join(tags))
    return "\n".join(lines)


def _font(size: int):
    return ImageFont.truetype(FONT_FILE, size)


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def render_cover(frame_png: str, cover_text: str, out_cover: str, out_grid: str) -> dict:
    """cover.jpg (1080x1920) with the cover text centered in 35-55% from the top,
    and cover_grid.jpg, the centered 4:5 crop the profile grid shows."""
    with Image.open(frame_png) as im:
        img = im.convert("RGB").resize((COVER_W, COVER_H))
    draw = ImageDraw.Draw(img)
    size = COVER_FONT_SIZE
    max_w = COVER_W - 2 * 108
    band_top, band_bottom = COVER_TEXT_BAND[0] * COVER_H, COVER_TEXT_BAND[1] * COVER_H
    while True:
        font = _font(size)
        lines = _wrap(draw, cover_text.upper(), font, max_w)
        lh = font.getbbox("Ag")[3] + 12
        if len(lines) * lh <= band_bottom - band_top or size <= 60:
            break
        size -= 6
    y = (band_top + band_bottom) / 2 - len(lines) * lh / 2
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((COVER_W - w) / 2, y), line, font=font, fill="#FFFFFF", stroke_width=10, stroke_fill="#000000")
        y += lh
    img.save(out_cover, quality=92)
    top = (COVER_H - GRID_H) // 2
    img.crop((0, top, COVER_W, top + GRID_H)).save(out_grid, quality=92)
    text_top = (band_top + band_bottom) / 2 - len(lines) * lh / 2
    text_bottom = text_top + len(lines) * lh
    return {"cover": out_cover, "grid": out_grid, "font_size": size, "lines": lines,
            "text_box_pct": [round(text_top / COVER_H, 3), round(text_bottom / COVER_H, 3)],
            "inside_grid": text_top >= top and text_bottom <= top + GRID_H}


def _frame_at(video: str, t: float, out: str) -> str:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", out],
                   capture_output=True, check=True)
    return out


def cover_time(ctx: dict) -> float:
    """The episode's cover_shot (shot index), default the first shot after the hook."""
    episode = ctx["episode"]
    shots = ctx.get("timeline", {}).get("shots") if isinstance(ctx.get("timeline"), dict) else None
    if shots:
        want = episode.get("cover_shot")
        if want:
            s = next((x for x in shots if x["index"] == want), shots[0])
        else:
            after = [x for x in shots if x["beat"] > 1]
            s = after[0] if after else shots[0]
        return s["start"] + s["duration"] / 2
    return 3.0


def package(ctx: dict) -> dict:
    episode = ctx["episode"]
    n = episode["episode_no"]
    from app.cuberton import script as script_mod

    out_dir = settings.resolve_path(settings.output_dir())
    os.makedirs(out_dir, exist_ok=True)
    final = ctx.get("final_file") or os.path.join(ctx["work_dir"], "final.mp4")
    target = os.path.join(out_dir, f"cuberton_{n:03d}.mp4")
    shutil.copyfile(final, target)

    with open(os.path.join(ctx["work_dir"], "script.txt"), encoding="utf-8") as f:
        script_text = f.read().strip()
    produced = {e["episode_no"]: e for e in load_produced()}
    hook_sentence = episode.get("hook_sentence") or f"Nobody here thinks this is strange."
    caption = post_caption(episode)

    lines = [
        f"Cuberton — Episode {n}" + (f": {episode['title']}" if episode.get("title") else ""),
        f"Premise line: {script_mod.premise_line(episode)}",
        f"Hook: {episode['hook']}",
        f"Shape: {episode.get('shape', episode.get('story_shape', 'schema 2'))}",
        f"Chant word: {episode.get('chant_word') or ('HUSS (locked file)' if episode.get('chant') else 'none')}",
        f"Ending: {episode.get('ending', 'loop')}",
        "",
        "## Final script",
        script_text,
        "",
        "## Posting caption (ready to paste)",
        f"Cuberton — Episode {n}",
        script_mod.premise_line(episode),
        hook_sentence,
        AUDIENCE_QUESTION,
        DISCLOSURE,
        "",
        "## Caption.txt version",
        caption,
        "",
        "## Notes",
        "Posting is manual. Platform order: Instagram Reels first.",
        "Add music in the Instagram app when posting; the file has none.",
    ]
    prev = n - 1
    related = episode.get("related_video", prev)
    if related in produced or prev in produced:
        lines.append(f"Related video: attach Episode {related if related in produced else prev} as the related video.")
    if episode.get("part"):
        lines.append(f"Part {episode['part']}. When the next part posts, attach it back to this one.")
    elif episode.get("ending") == "cliffhanger":
        lines.append("Part 1 of 2. When the next part posts, attach it back to this one.")
    sidecar = os.path.join(out_dir, f"cuberton_{n:03d}.txt")
    with open(sidecar, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # Paste 12 + 14: the per-episode posting kit.
    ep_dir = os.path.join(out_dir, f"ep{n:03d}")
    os.makedirs(ep_dir, exist_ok=True)
    shutil.copyfile(final, os.path.join(ep_dir, f"ep{n:03d}_final.mp4"))
    frame = _frame_at(final, cover_time(ctx), os.path.join(ctx["work_dir"], "cover_frame.png"))
    cover_text = episode.get("cover_text") or episode_title(episode)
    cover = render_cover(frame, cover_text, os.path.join(ep_dir, "cover.jpg"), os.path.join(ep_dir, "cover_grid.jpg"))
    with open(os.path.join(ep_dir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(caption + "\n")
    sheet = os.path.join(ctx["work_dir"], "contact_sheet.png")
    if os.path.isfile(sheet):
        shutil.copyfile(sheet, os.path.join(ep_dir, "contact_sheet.png"))

    entry = {
        "episode_no": n,
        "file": target,
        "packaged_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "qc_report": ctx.get("qc_report"),
    }
    record_produced(entry)
    logger.info(f"packaged {target} + {sidecar} + {ep_dir}/")
    return {"packaged_file": target, "sidecar_file": sidecar, "episode_out_dir": ep_dir, "cover": cover}
