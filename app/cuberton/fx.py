"""2D FX overlays composited onto rendered shots (original designs, goopie-style energy).

speed_lines: white radial streaks around the frame edge that flicker for a fraction of a second when the
camera snaps in (the hook dive, reactions, reveals, runs). Drawn with Pillow, cached as PNG frames.
"""

import hashlib
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

FLICKER_FRAMES = 3


def speed_lines_frame(width: int, height: int, seed: int = 0, density: int = 70) -> Image.Image:
    """One frame of radial speed lines: thin white wedges pointing at the center, kept to the outer ring
    so faces in the middle stay clear."""
    rnd = random.Random(seed)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = width / 2, height * 0.45
    reach = math.hypot(width, height) * 0.62
    for _ in range(density):
        a = rnd.uniform(0, 2 * math.pi)
        r_in = reach * rnd.uniform(0.5, 0.72)
        half = rnd.uniform(0.003, 0.009)
        alpha = rnd.randint(150, 235)
        p0 = (cx + math.cos(a) * r_in, cy + math.sin(a) * r_in)
        p1 = (cx + math.cos(a - half) * reach, cy + math.sin(a - half) * reach)
        p2 = (cx + math.cos(a + half) * reach, cy + math.sin(a + half) * reach)
        d.polygon([p0, p1, p2], fill=(255, 255, 255, alpha))
    return img.filter(ImageFilter.GaussianBlur(0.8))


def speed_lines_dir(width: int, height: int, cache_root: str) -> str:
    """FLICKER_FRAMES cached frames (sl_0.png ...) for this frame size; returns the directory."""
    out = os.path.join(cache_root, f"speed_lines_{width}x{height}")
    os.makedirs(out, exist_ok=True)
    for k in range(FLICKER_FRAMES):
        p = os.path.join(out, f"sl_{k}.png")
        if not os.path.exists(p):
            speed_lines_frame(width, height, seed=k * 17 + 3).save(p)
    return out


# ---------------------------------------------------------------- FX kit (one-shot bursts)

BURST_FPS = 30


def _star(d, cx, cy, r, fill):
    """A four-point sparkle star: two thin diamonds crossed."""
    w = r * 0.22
    d.polygon([(cx, cy - r), (cx + w, cy), (cx, cy + r), (cx - w, cy)], fill=fill)
    d.polygon([(cx - r, cy), (cx, cy - w), (cx + r, cy), (cx, cy + w)], fill=fill)


def sparkle_frames(width: int, height: int, seed: int = 0, n_stars: int = 14, seconds: float = 0.45, avoid=None):
    """Sparkle burst (FX kit): 8-16 white and pale-yellow four-point stars around the frame's upper middle that
    pop in (overshoot), twinkle and fade."""
    rnd = random.Random(seed)
    stars = []
    # L54 (gate 06, 33's punch): no star (at its overshoot size) over a face; avoid = [(x0, y0, x1, y1)] fractions
    boxes = [(b[0] * width, b[1] * height, b[2] * width, b[3] * height) for b in (avoid or [])]
    for k in range(n_stars * 6):
        if len(stars) >= n_stars:
            break
        a = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(0.18, 0.42) * width
        x, y, r = width / 2 + math.cos(a) * rr, height * 0.42 + math.sin(a) * rr * 1.3, rnd.uniform(0.035, 0.07) * width
        reach = r * 1.35 + 0.02 * width
        if any(x + reach > b[0] and x - reach < b[2] and y + reach > b[1] and y - reach < b[3] for b in boxes):
            continue
        stars.append((x, y, r, rnd.uniform(0, 0.12), (255, 255, 255) if len(stars) % 3 else (255, 236, 140)))
    frames = []
    n = max(2, int(round(seconds * BURST_FPS)))
    for f in range(n):
        t = f / (n - 1)
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for x, y, r, delay, col in stars:
            u = max(0.0, min(1.0, (t - delay) / (1 - delay)))
            if u <= 0:
                continue
            s = (1.35 * math.sin(min(u, 0.35) / 0.35 * math.pi / 2)) if u < 0.35 else (1.35 - 0.35 * (u - 0.35) / 0.65)
            alpha = int(255 * (1.0 if u < 0.6 else max(0.0, 1 - (u - 0.6) / 0.4)))
            _star(d, x, y, r * s, col + (alpha,))
        frames.append(img.filter(ImageFilter.GaussianBlur(0.6)))
    return frames


def impact_frames(width: int, height: int, seed: int = 0, seconds: float = 0.3):
    """Impact puff (FX kit): a ring of white cartoon cloud balls that spreads out low in the frame and fades."""
    rnd = random.Random(seed)
    n = max(2, int(round(seconds * BURST_FPS)))
    balls = [(rnd.uniform(-1, 1), rnd.uniform(0.7, 1.25), rnd.uniform(-1, 1)) for _ in range(14)]
    frames = []
    for f in range(n):
        t = f / (n - 1)
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        spread = 0.12 + 0.3 * (1 - (1 - t) ** 3)
        alpha = int(240 * (1 - t ** 2))
        for bx, bs, by in balls:
            x = width / 2 + bx * spread * width
            y = height * 0.8 + by * 0.025 * height - (1 - abs(bx)) * 0.03 * height - t * 0.04 * height
            r = width * 0.08 * bs * (1 - 0.35 * t)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, alpha), outline=(40, 40, 50, alpha // 3),
                      width=3)
        frames.append(img)
    return frames


BURSTS = {"sparkles": sparkle_frames, "impact": impact_frames}


def burst_dir(kind: str, width: int, height: int, cache_root: str, avoid=None) -> str:
    """Cached one-shot burst frames (b_000.png ...) at BURST_FPS; returns the directory. avoid: face boxes
    (fractions) that sparkles keep off (L54)."""
    avoid = [tuple(round(v, 3) for v in b) for b in (avoid or [])] if kind == "sparkles" else []
    tag = ("_" + hashlib.sha1(repr(avoid).encode()).hexdigest()[:8]) if avoid else ""
    out = os.path.join(cache_root, f"{kind}_{width}x{height}{tag}")
    os.makedirs(out, exist_ok=True)
    if not os.path.exists(os.path.join(out, "b_000.png")):
        frames = BURSTS[kind](width, height, seed=7, avoid=avoid) if avoid else BURSTS[kind](width, height, seed=7)
        for k, im in enumerate(frames):
            im.save(os.path.join(out, f"b_{k:03d}.png"))
    return out
