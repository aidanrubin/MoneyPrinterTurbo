"""2D FX overlays composited onto rendered shots (original designs, goopie-style energy).

speed_lines: white radial streaks around the frame edge that flicker for a fraction of a second when the
camera snaps in (the hook dive, reactions, reveals, runs). Drawn with Pillow, cached as PNG frames.
"""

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
