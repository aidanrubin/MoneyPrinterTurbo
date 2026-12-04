"""Flat face decals drawn with Pillow: two dot eyes and one mouth, no nose or teeth.

Canvas 512x288, transparent background, every feature flat #111111.
"""

import os

try:
    from PIL import Image, ImageDraw
except ImportError as e:  # Pillow is a project dependency; never fall back silently.
    raise ImportError("faces.py needs Pillow (PIL), which is not installed in this environment") from e

WIDTH, HEIGHT = 512, 288
INK = (17, 17, 17, 255)  # #111111
LINE = 22  # bold, so the face reads at phone size like the format's classic block faces
EYE_W, EYE_H = 50, 76
EYE_CENTERS = ((0.36, 0.38), (0.64, 0.38))
MOUTH_CENTER = (0.50, 0.72)
M = 1.6  # mouth size multiplier

MOUTHS = ("smile", "wide_smile", "grin", "flat", "small_smile", "o", "sad")
EXPRESSIONS = ("neutral", "happy", "angry", "shocked", "sad")


def _eyes(draw: ImageDraw.ImageDraw, scale: float = 1.0):
    w, h = EYE_W * scale, EYE_H * scale
    for fx, fy in EYE_CENTERS:
        cx, cy = fx * WIDTH, fy * HEIGHT
        draw.ellipse((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), fill=INK)


def _arc(draw, cx, cy, w, h, start, end):
    draw.arc((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), start, end, fill=INK, width=LINE)


def _mouth(draw: ImageDraw.ImageDraw, mouth: str):
    cx, cy = MOUTH_CENTER[0] * WIDTH, MOUTH_CENTER[1] * HEIGHT
    if mouth == "smile":
        _arc(draw, cx, cy - 20 * M, 100 * M, 56 * M, 20, 160)
    elif mouth == "wide_smile":
        _arc(draw, cx, cy - 30 * M, 160 * M, 90 * M, 15, 165)
    elif mouth == "grin":
        _arc(draw, cx, cy - 22 * M, 130 * M, 70 * M, 0, 180)
        draw.line((cx - 65 * M, cy - 22 * M, cx + 65 * M, cy - 22 * M), fill=INK, width=LINE)
    elif mouth == "flat":
        draw.line((cx - 50 * M, cy, cx + 50 * M, cy), fill=INK, width=LINE)
    elif mouth == "small_smile":
        _arc(draw, cx, cy - 10 * M, 60 * M, 30 * M, 25, 155)
    elif mouth == "o":
        r = 22 * M
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=LINE)
    elif mouth == "sad":
        _arc(draw, cx, cy + 22 * M, 100 * M, 56 * M, 200, 340)
    else:
        raise ValueError(f"unknown mouth {mouth!r}, expected one of {MOUTHS}")


def _angry_brows(draw: ImageDraw.ImageDraw):
    y = 0.42 * HEIGHT - EYE_H / 2 - 16
    for fx, inward in ((0.38, 1), (0.62, -1)):
        cx = fx * WIDTH
        # Outer end high, inner end low: a frown.
        draw.line((cx - 26 * inward, y - 12, cx + 26 * inward, y + 10), fill=INK, width=LINE)


def draw_face(mouth: str, expression: str = "neutral") -> Image.Image:
    if expression not in EXPRESSIONS:
        raise ValueError(f"unknown expression {expression!r}, expected one of {EXPRESSIONS}")
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    _eyes(draw, 1.3 if expression == "shocked" else 1.0)
    face_mouth = {
        "neutral": mouth,
        "happy": "wide_smile",
        "angry": "flat",
        "shocked": "o",
        "sad": "sad",
    }[expression]
    _mouth(draw, face_mouth)
    if expression == "angry":
        _angry_brows(draw)
    return img


def face_files(char_dir: str) -> list[str]:
    return [os.path.join(char_dir, "face_decal.png")] + [
        os.path.join(char_dir, "faces", f"{e}.png") for e in EXPRESSIONS
    ]


def render_face_set(char_dir: str, mouth: str) -> list[str]:
    """Write face_decal.png and faces/<expression>.png; existing files are never overwritten."""
    written = []
    os.makedirs(os.path.join(char_dir, "faces"), exist_ok=True)
    targets = {os.path.join(char_dir, "face_decal.png"): "neutral"}
    targets.update({os.path.join(char_dir, "faces", f"{e}.png"): e for e in EXPRESSIONS})
    for path, expression in targets.items():
        if os.path.exists(path):
            continue
        draw_face(mouth, expression).save(path)
        written.append(path)
    return written


# ---------------------------------------------------------------- Paste 11 swap set
# Extra decals for the automatic renderer, drawn from the same parts and written
# next to the Paste 4 faces (new files only; nothing existing is touched).
SWAP_EXPRESSIONS = ("neutral", "blink", "happy", "surprised", "worried", "sleeping", "deadpan", "talk")


def _closed_eyes(draw):
    for fx, fy in EYE_CENTERS:
        cx, cy = fx * WIDTH, fy * HEIGHT
        draw.line((cx - EYE_W * 0.8, cy, cx + EYE_W * 0.8, cy), fill=INK, width=LINE)


def draw_swap_face(mouth: str, expression: str):
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if expression in ("blink", "sleeping"):
        _closed_eyes(draw)
    else:
        _eyes(draw, 1.3 if expression == "surprised" else 1.0)
    face_mouth = {"neutral": mouth, "blink": mouth, "happy": "wide_smile", "surprised": "o", "worried": "sad",
                  "sleeping": "flat", "deadpan": "flat", "talk": "o"}[expression]
    _mouth(draw, face_mouth)
    if expression == "worried":
        y = 0.42 * HEIGHT - EYE_H / 2 - 16
        for fx, inward in ((0.38, -1), (0.62, 1)):
            cx = fx * WIDTH
            draw.line((cx - 26 * inward, y - 10, cx + 26 * inward, y + 8), fill=INK, width=LINE)
    return img


def render_swap_set(char_dir: str, mouth: str) -> list[str]:
    out = os.path.join(char_dir, "faces")
    os.makedirs(out, exist_ok=True)
    written = []
    for e in SWAP_EXPRESSIONS:
        path = os.path.join(out, f"swap_{e}.png")
        if not os.path.exists(path):
            draw_swap_face(mouth, e).save(path)
            written.append(path)
    return written
