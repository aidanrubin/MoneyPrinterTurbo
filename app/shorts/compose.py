"""2D layer for shorts: stat card, red pill, word-by-word captions, news cutaway.

Takes the rendered 3D frames (any size, 9:16), upscales them to 1080x1920,
draws the overlays at the exact output time and pipes frames into ffmpeg with
the soundtrack. Pure Pillow + numpy + ffmpeg (all free).
"""

from __future__ import annotations

import math
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
OUT_FPS = 30
FONTS = Path(__file__).resolve().parents[2] / "resource" / "fonts"
CAPTION_FONT = FONTS / "LuckiestGuy-Regular.ttf"
CARD_FONT = FONTS / "InterDisplay-Black.otf"

YELLOW = (255, 221, 0)
BLACK = (0, 0, 0)
RED = (230, 30, 40)
WHITE = (255, 255, 255)


@lru_cache(maxsize=64)
def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _ease_out_back(x, s=2.2):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + (s + 1) * x**3 + s * x**2


# ---------------------------------------------------------------- captions
def _caption_at(tl, t):
    for c in tl["captions"]:
        if c["start"] <= t < c["end"] + (0.08 if c["style"] == "normal" else 0.12):
            return c
    return None


def draw_caption(img: Image.Image, tl: dict, t: float) -> None:
    c = _caption_at(tl, t)
    if not c:
        return
    word = c["text"].strip()
    punch = c["style"] == "punch"
    if not punch:
        word = word.strip(",.;:…\"")
    word = word.upper()
    age = t - c["start"]
    base = 150 if punch else 112
    if punch and tl["escalation"]["mode"] == "loudness":
        # shout gets bigger with every hit in loudness mode
        idx = sum(1 for s in tl["stats"] if s["start"] <= t + 1e-3)
        base = int(110 + 22 * idx)
    pop = _ease_out_back(age / (0.14 if not punch else 0.18))
    size = max(10, int(base * (0.7 + 0.3 * pop)))
    f = font(str(CAPTION_FONT), size)
    stroke = max(6, size // 9)
    d = ImageDraw.Draw(img)
    # shrink long words to fit
    while d.textlength(word, font=f) > W - 120 and size > 40:
        size -= 6
        f = font(str(CAPTION_FONT), size)
    cx, cy = W // 2, int(H * 0.70)
    if punch:
        cy -= 30
    d.text((cx, cy), word, font=f, fill=YELLOW if not punch else (255, 236, 60), anchor="mm",
           stroke_width=stroke, stroke_fill=BLACK)


# ---------------------------------------------------------------- stat card
def _rounded(d, box, r, fill, outline=None, width=0):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


def draw_stat_card(img: Image.Image, tl: dict, t: float) -> None:
    stats = [s for s in tl["stats"] if s["start"] <= t]
    if not stats:
        return
    outro = next((s for s in tl["shots"] if s["kind"] == "outro"), None)
    alpha = 1.0
    if outro and t > outro["start"]:
        alpha = max(0.0, 1 - (t - outro["start"]) / 0.6)
    if alpha <= 0:
        return
    if any(n["start"] <= t < n["end"] for n in tl.get("news", [])):
        return  # the news cutaway has its own graphics
    s = stats[-1]
    esc = tl["escalation"]
    age = t - s["start"]
    pop = _ease_out_back(age / 0.35)

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, y0, cw = 40, 70, 560
    f_small = font(str(CARD_FONT), 30)
    f_metric = font(str(CARD_FONT), 34)
    f_cmp = font(str(CARD_FONT), 31)
    num, unit = s["num"], s["unit"].upper()
    nsize = int(118 * (0.75 + 0.25 * pop))
    f_num = font(str(CAPTION_FONT), nsize)
    f_unit = font(str(CAPTION_FONT), 46)
    cmp_lines = _wrap(d, "= " + s["compare"], f_cmp, cw - 50)
    note = esc.get("fixed_note") if esc["mode"] == "effect" else None
    h = 70 + 118 + 18 + 46 * len(cmp_lines) + (46 if note else 0) + 28
    _rounded(d, (x0 + 6, y0 + 8, x0 + cw + 6, y0 + h + 8), 34, (0, 0, 0, 90))
    _rounded(d, (x0, y0, x0 + cw, y0 + h), 34, (255, 255, 255, 238), outline=(20, 20, 30, 255), width=5)
    d.text((x0 + 28, y0 + 26), f"HIT #{s['hit']}", font=f_small, fill=(120, 120, 135, 255))
    d.text((x0 + cw - 28, y0 + 26), esc.get("metric", "").upper(), font=f_metric, fill=(30, 30, 40, 255), anchor="ra")
    ny = y0 + 70 + 59
    d.text((x0 + 28, ny), num, font=f_num, fill=(112, 72, 232, 255), anchor="lm", stroke_width=4, stroke_fill=(20, 20, 30, 255))
    nw = d.textlength(num, font=f_num)
    d.text((x0 + 28 + nw + 16, ny + 18), unit, font=f_unit, fill=(30, 30, 40, 255), anchor="lm")
    y = y0 + 70 + 118 + 12
    for line in cmp_lines:
        d.text((x0 + 28, y), line, font=f_cmp, fill=(40, 40, 50, 255))
        y += 46
    if note:
        d.text((x0 + 28, y + 4), note, font=f_small, fill=(120, 120, 135, 255))
    # red pill
    pill = esc.get("pill", "x2 EVERY TIME")
    f_pill = font(str(CARD_FONT), 36)
    pw = d.textlength(pill, font=f_pill) + 56
    py = y0 + h + 22
    _rounded(d, (x0, py, x0 + pw, py + 64), 32, (*RED, 255), outline=(255, 255, 255, 255), width=4)
    d.text((x0 + pw / 2, py + 32), pill, font=f_pill, fill=(255, 255, 255, 255), anchor="mm")
    if alpha < 1:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer.putalpha(a)
    img.alpha_composite(layer)


def _wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if d.textlength(trial, font=f) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- news cutaway
def draw_news(img: Image.Image, tl: dict, t: float) -> Image.Image:
    seg = next((n for n in tl.get("news", []) if n["start"] <= t < n["end"]), None)
    if not seg:
        return img
    town = tl["town"]["name"]
    bg = Image.new("RGBA", (W, H), (18, 22, 48, 255))
    d = ImageDraw.Draw(bg)
    for i in range(0, H, 6):
        d.line([(0, i), (W, i)], fill=(24, 30, 64, 255))
    # inset of the live 3D shot
    inset_w, inset_h = 980, int(980 * 16 / 9 * 0.62)
    inset = img.convert("RGB").resize((inset_w, int(inset_w * H / W)), Image.LANCZOS)
    top = (inset.height - inset_h) // 2
    inset = inset.crop((0, top, inset_w, top + inset_h))
    ix, iy = (W - inset_w) // 2, 360
    bg.paste(inset, (ix, iy))
    d.rectangle((ix - 4, iy - 4, ix + inset_w + 4, iy + inset_h + 4), outline=(255, 255, 255, 255), width=6)
    f_b = font(str(CARD_FONT), 74)
    f_s = font(str(CARD_FONT), 38)
    f_live = font(str(CARD_FONT), 34)
    age = t - seg["start"]
    slide = _ease_out_back(age / 0.35)
    bx = int(-W + W * slide)
    d.rectangle((bx, 190, bx + W, 300), fill=(*RED, 255))
    d.text((bx + 50, 245), "BREAKING NEWS", font=f_b, fill=WHITE, anchor="lm")
    _rounded(d, (ix + 20, iy + 20, ix + 150, iy + 76), 10, (*RED, 255))
    d.text((ix + 85, iy + 48), "LIVE", font=f_live, fill=WHITE, anchor="mm")
    by = iy + inset_h + 30
    d.rectangle((0, by, W, by + 120), fill=(255, 255, 255, 255))
    d.text((40, by + 60), f"CLOUD OVER {town.upper()}", font=font(str(CARD_FONT), 52), fill=(20, 20, 30, 255), anchor="lm")
    d.rectangle((0, by + 120, W, by + 175), fill=(255, 205, 0, 255))
    d.text((40, by + 148), f"{town.upper()} NEWS 4", font=f_s, fill=(20, 20, 30, 255), anchor="lm")
    # ticker
    ty = H - 210
    d.rectangle((0, ty, W, ty + 80), fill=(10, 10, 20, 255))
    tick = (seg.get("ticker") or "").strip() + "   "
    f_t = font(str(CARD_FONT), 40)
    tw = d.textlength(tick, font=f_t)
    off = (age * 320) % max(1, tw)
    x = W - off - W * 0.3
    while x < W:
        d.text((x, ty + 40), tick, font=f_t, fill=(255, 220, 0, 255), anchor="lm")
        x += tw
    return bg


# ---------------------------------------------------------------- frame assembly
def _punch_zoom(tl, t):
    for s in tl["stats"]:
        dt = t - s["start"]
        if 0 <= dt < 0.4:
            return 1 + 0.05 * (1 - dt / 0.4)
    return 1.0


def compose_frame(tl: dict, base: Image.Image, t: float) -> Image.Image:
    img = base.convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    z = _punch_zoom(tl, t)
    if z > 1.001:
        cw, ch = int(W / z), int(H / z)
        img = img.crop(((W - cw) // 2, (H - ch) // 2, (W + cw) // 2, (H + ch) // 2)).resize((W, H), Image.BILINEAR)
    img = img.convert("RGBA")
    img = draw_news(img, tl, t)
    draw_stat_card(img, tl, t)
    draw_caption(img, tl, t)
    return img.convert("RGB")


def compose_still(tl: dict, src: Path, t: float, out: Path) -> None:
    compose_frame(tl, Image.open(src), t).save(out, quality=90)


def compose_video(tl: dict, frames_dir: Path, render_fps: int, audio: Path, out: Path) -> None:
    n_out = int(math.ceil(tl["duration"] * OUT_FPS))
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(OUT_FPS), "-i", "-",
        "-i", str(audio),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{tl['duration']:.3f}", "-movflags", "+faststart", str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cache: dict[int, Image.Image] = {}
    n_src = int(math.ceil(tl["duration"] * render_fps))
    for i in range(n_out):
        t = i / OUT_FPS
        k = min(n_src - 1, int(t * render_fps + 1e-6))
        if k not in cache:
            cache.clear()
            src = Image.open(frames_dir / f"f_{k:05d}.png").convert("RGB").resize((W, H), Image.LANCZOS)
            cache[k] = src
        frame = compose_frame(tl, cache[k], t)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
