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
LINE = 14
EYE_W, EYE_H = 30, 44
EYE_CENTERS = ((0.38, 0.42), (0.62, 0.42))
MOUTH_CENTER = (0.50, 0.68)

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
        _arc(draw, cx, cy - 20, 100, 56, 20, 160)
    elif mouth == "wide_smile":
        _arc(draw, cx, cy - 30, 160, 90, 15, 165)
    elif mouth == "grin":
        _arc(draw, cx, cy - 22, 130, 70, 0, 180)
        draw.line((cx - 65, cy - 22, cx + 65, cy - 22), fill=INK, width=LINE)
    elif mouth == "flat":
        draw.line((cx - 50, cy, cx + 50, cy), fill=INK, width=LINE)
    elif mouth == "small_smile":
        _arc(draw, cx, cy - 10, 60, 30, 25, 155)
    elif mouth == "o":
        r = 22
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=LINE)
    elif mouth == "sad":
        _arc(draw, cx, cy + 22, 100, 56, 200, 340)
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
