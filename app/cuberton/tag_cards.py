"""Number tags as flat 2D cards (L52).

The 3D text outline tore the digits two ways: a curve offset/bevel tears Fredoka's self-overlapping 8 (L13), and
the 1.16x scaled black copy that replaced it misplaces the counters of 8, 9, 6, 0, so black loops and curls show
inside and beside the white digits (gate 06). A card drawn with PIL's stroke is a true offset outline of every
contour, so it cannot self-intersect. Blender has no PIL, so the cards are drawn here, before the render, and
stage_shot.py maps them onto a camera-facing plane.
"""
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


TAG_CARD_VERSION = 3
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "resource", "fonts", "cuberton",
                    "Fredoka-Bold.ttf")
EM_PX = 256  # the font size in pixels; stage_shot.py's 0.62-unit text size maps to this
STROKE_PX = 24  # black outline width (about the old 1.16x copy's visible rim)
PAD_PX = 6
WHITE, BLACK = (255, 255, 255, 255), (17, 17, 17, 255)  # outline #111111 (gate 07)


def card_dir() -> str:
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "storage", "cuberton", "tag_cards")
    return os.path.normpath(os.path.join(root, f"v{TAG_CARD_VERSION}"))


def card_path(value: str) -> str:
    return os.path.join(card_dir(), f"{value or '_empty'}.png")


EMPTY_W, EMPTY_H, EMPTY_LINE = 400, 220, 26  # px; about a 2-digit tag's size (TAG_UNITS_PER_PX)


def draw_empty() -> Image.Image:
    """L59 (director, batch 4/5): the EMPTY tag (no digits) in the same white-with-#111111-outline style as the
    number cards. The old thin 3D pill frame read as a black rectangle painted on the red door."""
    o = STROKE_PX
    w, h = EMPTY_W + 2 * (o + PAD_PX), EMPTY_H + 2 * (o + PAD_PX)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    box = (PAD_PX, PAD_PX, w - 1 - PAD_PX, h - 1 - PAD_PX)
    d.rounded_rectangle(box, radius=(h - 2 * PAD_PX) // 2, outline=BLACK, width=EMPTY_LINE + 2 * o)
    inset = (box[0] + o, box[1] + o, box[2] - o, box[3] - o)
    d.rounded_rectangle(inset, radius=(inset[3] - inset[1]) // 2, outline=WHITE, width=EMPTY_LINE)
    return img


def draw_card(value: str) -> Image.Image:
    if value == "":
        return draw_empty()
    font = ImageFont.truetype(FONT, EM_PX)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    x0, y0, x1, y1 = probe.textbbox((0, 0), value, font=font, stroke_width=STROKE_PX)
    w, h = x1 - x0 + 2 * PAD_PX, y1 - y0 + 2 * PAD_PX
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((PAD_PX - x0, PAD_PX - y0), value, font=font, fill=WHITE,
                             stroke_width=STROKE_PX, stroke_fill=BLACK)
    # small counters (8, 9, 6) close to pinholes under the inner stroke: fill every enclosed hole black
    m = img.getchannel("A").point(lambda v: 255 if v >= 250 else 0)
    ImageDraw.floodfill(m, (0, 0), 128)
    holes = m.point(lambda v: 255 if v == 0 else 0)
    img.paste(Image.new("RGBA", img.size, BLACK), (0, 0), holes)
    return img


def ensure_card(value: str) -> str:
    p = card_path(value)
    if not os.path.isfile(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        img = draw_card(value)
        probs = card_problems(img)
        if probs:
            raise RuntimeError(f"L52 tag card {value}: {'; '.join(probs)}")
        tmp = p + ".tmp.png"
        img.save(tmp)
        os.replace(tmp, p)
    return p


def _dilate(mask: Image.Image, r: int) -> Image.Image:
    for _ in range(r):
        mask = mask.filter(ImageFilter.MaxFilter(3))
    return mask


def card_problems(img: Image.Image) -> list:
    """L52 card check: no white pixel touches transparency (the outline closes around every contour) and no black
    pixel lies farther than the stroke from white (no stray strokes or curls)."""
    rgba = img.convert("RGBA")
    px = list(rgba.getdata())
    size = rgba.size

    def mask(pred):
        m = Image.new("L", size)
        m.putdata([255 if pred(p) else 0 for p in px])
        return m

    white = mask(lambda p: p[3] > 128 and min(p[:3]) > 200)
    black = mask(lambda p: p[3] > 128 and max(p[:3]) < 80)
    clear = mask(lambda p: p[3] <= 128)
    if not white.getbbox():
        return ["no white digits"]
    probs = []
    if ImageChops.multiply(white, _dilate(clear, 2)).getbbox():
        probs.append("white digit touches the transparent edge (outline gap)")
    far = ImageChops.invert(_dilate(white, STROKE_PX + 3))
    if ImageChops.multiply(black, far).getbbox():
        probs.append("black pixels away from the digits (stray stroke)")
    return probs
