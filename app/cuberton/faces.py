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
EYE_W, EYE_H = 63, 95  # goopie review: eyes about 13% of head width
EYE_CENTERS = ((0.36, 0.38), (0.64, 0.38))
MOUTH_CENTER = (0.50, 0.72)
M = 1.6  # mouth size multiplier

MOUTHS = ("smile", "wide_smile", "grin", "flat", "small_smile", "o", "sad")
EXPRESSIONS = ("neutral", "happy", "angry", "shocked", "sad")


EYE_SHINE = True  # goopie-style rulebook: a white highlight dot (about 30% of the eye) at the upper left


def _eyes(draw: ImageDraw.ImageDraw, scale: float = 1.0):
    w, h = EYE_W * scale, EYE_H * scale
    for fx, fy in EYE_CENTERS:
        cx, cy = fx * WIDTH, fy * HEIGHT
        draw.ellipse((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), fill=INK)
        if EYE_SHINE:
            r = w * 0.17
            hx, hy = cx - w * 0.16, cy - h * 0.2
            draw.ellipse((hx - r, hy - r, hx + r, hy + r), fill=(255, 255, 255, 255))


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
    elif mouth == "talk_open":  # lip flap, wide: a dark open mouth (goopie talk frame)
        draw.rounded_rectangle((cx - 34 * M, cy - 16 * M, cx + 34 * M, cy + 20 * M), radius=16 * M, fill=INK)
    elif mouth == "talk_mid":  # lip flap, half open
        draw.rounded_rectangle((cx - 28 * M, cy - 8 * M, cx + 28 * M, cy + 10 * M), radius=9 * M, fill=INK)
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
FACE_STYLE = 4  # 2 = goopie rulebook: eye shine, brows on every face, bigger eyes
SWAP_EXPRESSIONS = ("neutral", "blink", "happy", "surprised", "worried", "sleeping", "deadpan", "talk")


def _closed_eyes(draw):
    for fx, fy in EYE_CENTERS:
        cx, cy = fx * WIDTH, fy * HEIGHT
        draw.line((cx - EYE_W * 0.8, cy, cx + EYE_W * 0.8, cy), fill=INK, width=LINE)


def draw_swap_face(mouth: str, expression: str, mouth_override: str | None = None):
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if expression in ("blink", "sleeping"):
        _closed_eyes(draw)
    else:
        _eyes(draw, 1.3 if expression == "surprised" else 1.0)
    face_mouth = {"neutral": mouth, "blink": mouth, "happy": "wide_smile", "surprised": "o", "worried": "sad",
                  "sleeping": "flat", "deadpan": "flat", "talk": "o"}[expression]
    _mouth(draw, mouth_override or face_mouth)
    if FACE_STYLE >= 2 and expression in ("neutral", "blink", "happy", "talk", "deadpan"):
        lift = {"happy": 6, "talk": 4}.get(expression, 0)
        _brows(draw, (2, 2), (2, 2), lift=lift) if expression != "deadpan" else _brows(draw, (6, 6), (6, 6), lift=-6)
    if FACE_STYLE >= 2 and expression == "surprised":
        _brows(draw, (4, -4), (4, -4), lift=20)
    if expression == "worried":
        y = 0.42 * HEIGHT - EYE_H / 2 - 16
        for fx, inward in ((0.38, -1), (0.62, 1)):
            cx = fx * WIDTH
            draw.line((cx - 26 * inward, y - 10, cx + 26 * inward, y + 8), fill=INK, width=LINE)
    return img


TALK_MOUTHS = ("talk_open", "talk_mid")  # plus the face's own mouth: open, mid, closed, mid ...


def talk_faces(faces_dir: str, mouth: str, expression: str) -> list[str]:
    """Lip-flap frames for one face: the character's own eyes and brows for this expression, only the mouth
    changes (review 5: no shocked eyes or stacked mouths while talking). Written once, cached by name."""
    expr = expression if expression in SWAP_EXPRESSIONS and expression not in ("talk", "blink", "sleeping") \
        else "neutral"
    out = []
    for m in TALK_MOUTHS:
        path = os.path.join(faces_dir, f"swap_talk_{expr}_{m}_v{FACE_STYLE}.png")
        if not os.path.exists(path):
            draw_swap_face(mouth, expr, mouth_override=m).save(path)
        out.append(path)
    return out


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


# ---------------------------------------------------------------- Dec 4 expression pack (draft, needs Aidan's OK)
# More life on screen: each face is the same thin-ink block-face language (dot eyes, one mouth, brows only
# for emotion), plus a few color accents (tears, sweat, hearts, stars, blush). Original designs.
EXTRA_EXPRESSIONS = ("angry", "wide_eyed", "smug", "laughing", "crying", "scared", "confused", "love", "wink",
                     "locked_in", "nervous", "disgusted", "sleepy", "starstruck", "blush")
TEAR, SWEAT, HEART, STAR, CHEEK = (90, 170, 255, 255), (120, 200, 255, 255), (232, 67, 63, 255), \
    (255, 205, 40, 255), (255, 140, 160, 170)


def _brows(draw, left, right, lift=0):
    """left/right: (outer dy, inner dy) in px; positive = lower."""
    # clear gap above the eye (a brow touching the eye reads as a scowl on every neutral face)
    y = EYE_CENTERS[0][1] * HEIGHT - EYE_H / 2 - 28 - lift
    for fx, (o, i), sgn in ((0.36, left, -1), (0.64, right, 1)):
        cx = fx * WIDTH
        draw.line((cx + 32 * sgn, y + o, cx - 32 * sgn, y + i), fill=INK, width=LINE - 4)


def _closed_arc(draw, cx, cy, up=True):
    _arc(draw, cx, cy + (10 if up else -10), EYE_W * 1.5, EYE_H * 0.7, 200 if up else 20, 340 if up else 160)


def _heart(draw, cx, cy, s, fill):
    draw.ellipse((cx - s, cy - s * 0.7, cx, cy + s * 0.3), fill=fill)
    draw.ellipse((cx, cy - s * 0.7, cx + s, cy + s * 0.3), fill=fill)
    draw.polygon([(cx - s * 0.97, cy - s * 0.05), (cx + s * 0.97, cy - s * 0.05), (cx, cy + s)], fill=fill)


def _star(draw, cx, cy, r, fill):
    import math

    pts = [(cx + (r if k % 2 == 0 else r * 0.45) * math.sin(k * math.pi / 5),
            cy - (r if k % 2 == 0 else r * 0.45) * math.cos(k * math.pi / 5)) for k in range(10)]
    draw.polygon(pts, fill=fill)


def _drop(draw, cx, cy, s, fill):
    draw.ellipse((cx - s, cy, cx + s, cy + 2 * s), fill=fill)
    draw.polygon([(cx - s * 0.9, cy + s * 0.7), (cx + s * 0.9, cy + s * 0.7), (cx, cy - s * 1.2)], fill=fill)


def _wavy(draw, cx, cy, w, amp=10, n=4):
    pts = [(cx - w / 2 + w * k / (n * 4), cy + (amp if (k // 2) % 2 else -amp) * (k % 2)) for k in range(n * 4 + 1)]
    draw.line(pts, fill=INK, width=LINE - 4, joint="curve")


def draw_extra_face(expression: str, mouth: str = "smile") -> Image.Image:
    if expression not in EXTRA_EXPRESSIONS:
        raise ValueError(f"unknown expression {expression!r}, expected one of {EXTRA_EXPRESSIONS}")
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    (lx, ly), (rx, ry) = [(fx * WIDTH, fy * HEIGHT) for fx, fy in EYE_CENTERS]
    mx, my = MOUTH_CENTER[0] * WIDTH, MOUTH_CENTER[1] * HEIGHT
    e = expression
    if e == "angry":
        _eyes(d)
        _brows(d, (-14, 14), (-14, 14))
        _arc(d, mx, my + 26, 110, 50, 200, 340)
    elif e == "wide_eyed":  # big white rings, pin-dot pupils: wired and fast
        for cx, cy in ((lx, ly), (rx, ry)):
            d.ellipse((cx - 46, cy - 52, cx + 46, cy + 52), fill=(255, 255, 255, 255), outline=INK, width=10)
            d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=INK)
        _brows(d, (8, -6), (8, -6), lift=16)
        r = 18
        d.ellipse((mx - r, my - r, mx + r, my + r), outline=INK, width=LINE - 6)
    elif e == "smug":
        for cx, cy in ((lx, ly), (rx, ry)):
            d.chord((cx - EYE_W / 2, cy - EYE_H / 2, cx + EYE_W / 2, cy + EYE_H / 2), 0, 180, fill=INK)
            d.line((cx - EYE_W * 0.7, cy, cx + EYE_W * 0.7, cy), fill=INK, width=12)
        _arc(d, mx + 30, my - 26, 120, 50, 20, 120)
    elif e == "laughing":
        _closed_arc(d, lx, ly)
        _closed_arc(d, rx, ry)
        d.chord((mx - 80, my - 60, mx + 80, my + 50), 0, 180, fill=INK)
    elif e == "crying":
        _eyes(d, 0.9)
        _brows(d, (10, -10), (10, -10))
        for cx, cy in ((lx, ly), (rx, ry)):
            d.rounded_rectangle((cx - 12, cy + 30, cx + 12, HEIGHT - 6), 12, fill=TEAR)
        _arc(d, mx, my + 30, 90, 50, 200, 340)
    elif e == "scared":
        _eyes(d, 1.2)
        _brows(d, (12, -12), (12, -12), lift=10)
        _wavy(d, mx, my, 130)
        _drop(d, rx + 70, ly - 50, 14, SWEAT)
    elif e == "confused":
        _eyes(d)
        _brows(d, (-16, -16), (6, -6), lift=0)
        d.line((lx - 30, ly - 74, lx + 30, ly - 90), fill=INK, width=LINE - 4)
        _wavy(d, mx, my, 100, amp=8, n=3)
    elif e == "love":
        _heart(d, lx, ly, 40, HEART)
        _heart(d, rx, ry, 40, HEART)
        _mouth(d, "smile")
    elif e == "wink":
        _eyes(d)
        d.rectangle((rx - 40, ry - 50, rx + 40, ry + 50), fill=(0, 0, 0, 0))
        img2 = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(img2)
        d2.ellipse((lx - EYE_W / 2, ly - EYE_H / 2, lx + EYE_W / 2, ly + EYE_H / 2), fill=INK)
        _closed_arc(d2, rx, ry)
        _mouth(d2, "grin")
        return img2
    elif e == "locked_in":  # the gym face: narrow eyes, hard flat brows, small set mouth
        for cx, cy in ((lx, ly), (rx, ry)):
            d.rounded_rectangle((cx - 28, cy - 12, cx + 28, cy + 16), 10, fill=INK)
        _brows(d, (-6, 10), (-6, 10), lift=-14)
        d.line((mx - 40, my, mx + 40, my), fill=INK, width=LINE)
    elif e == "nervous":
        _eyes(d)
        d.line((mx - 70, my - 10, mx + 70, my - 10), fill=INK, width=LINE - 6)
        for k in range(-2, 3):
            d.line((mx + k * 28, my - 22, mx + k * 28, my + 2), fill=INK, width=8)
        _drop(d, rx + 70, ly - 50, 14, SWEAT)
    elif e == "disgusted":
        _closed_arc(d, lx, ly, up=False)
        _eyes(d) if False else d.ellipse((rx - 20, ry - 30, rx + 20, ry + 30), fill=INK)
        _brows(d, (-10, 10), (10, -10))
        _wavy(d, mx, my + 6, 120, amp=12, n=3)
    elif e == "sleepy":
        for cx, cy in ((lx, ly), (rx, ry)):
            d.chord((cx - EYE_W / 2, cy - EYE_H / 2, cx + EYE_W / 2, cy + EYE_H / 2), 20, 160, fill=INK)
            d.line((cx - EYE_W * 0.7, cy + 8, cx + EYE_W * 0.7, cy + 8), fill=INK, width=10)
        d.ellipse((mx - 24, my - 30, mx + 24, my + 30), fill=INK)
    elif e == "starstruck":
        _star(d, lx, ly, 48, STAR)
        _star(d, rx, ry, 48, STAR)
        d.chord((mx - 70, my - 50, mx + 70, my + 40), 0, 180, fill=INK)
    elif e == "blush":
        _eyes(d, 0.85)
        for cx in (lx - 30, rx + 30):
            d.ellipse((cx - 38, ly + 40, cx + 38, ly + 70), fill=CHEEK)
        _mouth(d, "small_smile")
    return img


def restyle_dir(char_dir: str, mouth: str) -> int:
    """Rewrite one character's swap faces (and the extra pack) in the current FACE_STYLE. A marker file keeps
    it to once per style; the old faces are replaced because the style itself changed."""
    out = os.path.join(char_dir, "faces")
    os.makedirs(out, exist_ok=True)
    marker = os.path.join(out, f".style_v{FACE_STYLE}")
    if os.path.exists(marker):
        return 0
    n = 0
    for e in SWAP_EXPRESSIONS:
        draw_swap_face(mouth, e).save(os.path.join(out, f"swap_{e}.png"))
        n += 1
    for e in EXTRA_EXPRESSIONS:
        draw_extra_face(e, mouth).save(os.path.join(out, f"swap_{e}.png"))
        n += 1
    open(marker, "w").close()
    return n
