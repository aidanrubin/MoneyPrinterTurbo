"""Captions stage: word-by-word captions from Whisper word timings.

Kokoro returns no word timestamps, so this calls the Whisper service
(app/services/subtitle.py::create, word_level=True) directly. It never uses
the Edge subtitle path and never touches the global [app] subtitle_provider.
"""

import difflib
import json
import os
import re

from loguru import logger

ASS_WIDTH, ASS_HEIGHT = 1080, 1920
FONT_CANDIDATES = ("Archivo Black", "Arial Black", "DejaVu Sans")
FONT_DIRS = (
    os.path.expanduser("~/Library/Fonts"),
    "/Library/Fonts",
    "/System/Library/Fonts",
    "/System/Library/Fonts/Supplemental",
    "/usr/share/fonts",
    "/usr/local/share/fonts",
)
FONT_SIZE = 92
MARGIN_V = 210
OUTLINE = 8
YELLOW = "#FFE135"
WHITE = "#FFFFFF"
MAX_FIRST_WORD_START = 2.0
CAPTION_STYLES = ("yellow", "white_yellow")
MIN_ALIGNMENT = 0.85  # share of script words Whisper must hear exactly
MIN_WORD_SECONDS = 0.08

_SRT_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


class CaptionError(RuntimeError):
    pass


def _seconds(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_srt_words(srt_path: str) -> list[dict]:
    with open(srt_path, encoding="utf-8") as f:
        blocks = re.split(r"\n\s*\n", f.read().strip())
    words = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        for i, line in enumerate(lines):
            m = _SRT_TIME.search(line)
            if m:
                text = " ".join(lines[i + 1:]).strip()
                if text:
                    g = m.groups()
                    words.append({"word": text, "start": round(_seconds(*g[:4]), 3), "end": round(_seconds(*g[4:]), 3)})
                break
    return words


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9']", "", word.lower())


def align_to_script(heard: list[dict], script_text: str, audio_duration: float) -> tuple[list[dict], dict]:
    """Script words with Whisper timings.

    Whisper is the only timing source, but it misspells names and invents
    words at the end of long audio ("Jett" -> "Jet", "Willa" -> "Villa", a
    doubled "Except"). The displayed words are the script's, which is what
    the narration actually says: matched words take Whisper's timing,
    misheard spans share the misheard words' time span, words Whisper missed
    are interpolated, and words Whisper invented are dropped."""
    script = script_text.split()
    a = [_norm(w) for w in script]
    b = [_norm(w["word"]) for w in heard]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    timed: list[list] = [[w, None, None] for w in script]
    matched = 0

    def spread(i1, i2, t0, t1):
        weights = [max(1, len(a[i])) for i in range(i1, i2)]
        total, t = sum(weights), t0
        for i, wgt in zip(range(i1, i2), weights):
            span = (t1 - t0) * wgt / total
            timed[i][1], timed[i][2] = t, t + span
            t += span

    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                timed[i1 + k][1], timed[i1 + k][2] = heard[j1 + k]["start"], heard[j1 + k]["end"]
            matched += i2 - i1
        elif op == "replace":
            spread(i1, i2, heard[j1]["start"], heard[j2 - 1]["end"])
    # Words Whisper missed entirely: share the gap between their neighbors.
    i = 0
    while i < len(timed):
        if timed[i][1] is None:
            j = i
            while j < len(timed) and timed[j][1] is None:
                j += 1
            t0 = timed[i - 1][2] if i > 0 else 0.0
            t1 = timed[j][1] if j < len(timed) else audio_duration
            spread(i, j, t0, max(t0, t1))
            i = j
        else:
            i += 1
    # Monotonic, never zero-length (Whisper squeezes the final word at the end of the audio).
    out = []
    for k, (word, start, end) in enumerate(timed):
        start = max(start, out[-1]["end"]) if out else max(0.0, start)
        limit = timed[k + 1][1] if k + 1 < len(timed) else audio_duration
        end = max(end, min(start + MIN_WORD_SECONDS, max(limit, start + MIN_WORD_SECONDS)))
        if k == len(timed) - 1:
            end = min(max(end, start + 0.3), audio_duration)
        out.append({"word": word, "start": round(start, 3), "end": round(end, 3)})
    report = {
        "script_words": len(script),
        "whisper_words": len(heard),
        "matched": matched,
        "alignment": round(matched / max(1, len(script)), 3),
        "differences": [
            {"script": script[i1:i2], "whisper": [w["word"] for w in heard[j1:j2]]}
            for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"
        ],
    }
    return out, report


BUNDLED_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "resource", "fonts", "cuberton")
# Rounded, heavy and bubbly like the viral videos' captions (Aidan, Dec 4). Fredoka Bold: SIL OFL 1.1.
BUNDLED_FONT = ("Fredoka", "Fredoka-Bold.ttf", "SIL Open Font License 1.1 (resource/fonts/cuberton/FONTS.md)")


def find_font() -> tuple[str, str | None]:
    """The bundled caption font (Paste 12), else the first installed fallback."""
    if os.path.isfile(os.path.join(BUNDLED_FONT_DIR, BUNDLED_FONT[1])):
        return BUNDLED_FONT[0], BUNDLED_FONT_DIR
    for family in FONT_CANDIDATES:
        stem = family.replace(" ", "").lower()
        for d in FONT_DIRS:
            if not os.path.isdir(d):
                continue
            for root, _dirs, files in os.walk(d):
                for name in files:
                    base = os.path.splitext(name)[0].replace(" ", "").replace("-", "").lower()
                    if name.lower().endswith((".ttf", ".otf", ".ttc")) and base in (stem, stem + "regular"):
                        return family, root
    raise CaptionError(f"none of the caption fonts {FONT_CANDIDATES} is installed")


def _ass_color(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}".upper()


def _ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def render_ass(words: list[dict], ass_path: str, style: str, hook_keywords: list[str], font: str) -> int:
    if style not in CAPTION_STYLES:
        raise CaptionError(f"caption_style must be one of {CAPTION_STYLES}, got {style!r}")
    primary = YELLOW if style == "yellow" else WHITE
    keywords = [k.lower() for k in hook_keywords]
    yellow_override = "{\\c" + _ass_color(YELLOW).replace("&H00", "&H") + "&}"
    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {ASS_WIDTH}",
        f"PlayResY: {ASS_HEIGHT}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cuberton,{font},{FONT_SIZE},{_ass_color(primary)},{_ass_color(primary)},&H00000000,&H00000000,"
        f"1,0,0,0,100,100,0,0,1,{OUTLINE},0,2,40,40,{MARGIN_V},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events = []
    for w in words:
        text = _ass_escape(w["word"])
        if style == "white_yellow" and any(k in w["word"].lower() for k in keywords):
            text = yellow_override + text
        events.append(f"Dialogue: 0,{_ass_time(w['start'])},{_ass_time(w['end'])},Cuberton,,0,0,0,,{text}")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(header + events) + "\n")
    return len(events)


# ---------------------------------------------------------------- Paste 12: Reels-safe chunks

CHUNK_MIN, CHUNK_MAX = 1, 2  # the format shows one word at a time, sometimes two
LINE_CHARS = 18
SAFE_FONT_SIZE = 112
SAFE_OUTLINE, SAFE_SHADOW = 11, 6
# One-word bubbly captions (reference look): yellow fill, thick dark outline, soft drop shadow.
WORD_FONT_SIZE, WORD_OUTLINE, WORD_SHADOW = 118, 11, 6  # goopie size: about 6-7% of frame width per letter
WORD_OUTLINE_COLOR = "#1E1B2E"
SAFE_MARGIN_L, SAFE_MARGIN_R = 108, 200
ROLE_COLORS = {"INNOCENT": "#48C45C", "SHERIFF": "#347AEB", "MURDERER": "#EB4034"}
ROLE_TITLE_Y_PCT = 65
RAISED_Y_PCT = 26  # L46: close-ups put the face on the 60-72% band, so their captions sit above the face


def caption_raised(shot: dict) -> bool:
    """L46: a person close-up or reaction fills the caption band with the face (chin 66-80%, L9), so its captions
    move up to RAISED_Y_PCT. A tagged Guest close-up or reaction is framed waist to tag (face ~45%) and keeps the
    normal band. A shot can force either with caption_y: raised | normal."""
    if shot.get("caption_y") in ("raised", "normal"):  # a per-shot override from the shot plan
        return shot["caption_y"] == "raised"
    if shot.get("shot") not in ("CLOSE-UP", "REACTION"):
        return False
    tag_framed = str(shot.get("focus", "")).startswith("g_") and (
        not shot.get("hide_tags") or shot.get("focus") in shot.get("show_tags", []))
    return not tag_framed and shot.get("focus") not in (None, "dog")


def caption_band(shot: dict) -> tuple[float, float]:
    """The caption band (fraction of the height from the top) the preflight keeps faces and tags out of."""
    y = (RAISED_Y_PCT if caption_raised(shot) else 66) / 100.0
    return (round(y - 0.06, 2), round(y + 0.06, 2))
_NUMBERS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
            "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "twenty": "20", "thirty": "30",
            "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
            "hundred": "100"}
# Words that stay words even though they are numbers ("one" as a pronoun reads badly as "1").
_KEEP_WORDS = {"one"}


def display_tokens(words: list[dict]) -> list[str]:
    """Numbers as digits ("two percent" -> "2%", "a hundred" -> "100"), roles in caps."""
    out = []
    for i, w in enumerate(words):
        raw = w["word"]
        core = re.sub(r"[^A-Za-z]", "", raw).lower()
        tail = raw[len(raw.rstrip(".,!?;:—–-")):]
        if core == "percent" and out and re.fullmatch(r"\d+", re.sub(r"[^0-9]", "", out[-1]) or "x"):
            out.append("%" + tail)
            continue
        if core in _NUMBERS and core not in _KEEP_WORDS:
            out.append(_NUMBERS[core] + tail)
            continue
        if core.upper() in ROLE_COLORS:
            out.append(raw.upper())
            continue
        out.append(raw)
    return out


def chunk_words(words: list[dict]) -> list[list[int]]:
    """Indexes of 2-4 word chunks; a chunk never crosses a beat or a sentence end."""
    chunks, cur = [], []
    for i, w in enumerate(words):
        if cur and (words[cur[-1]].get("beat") != w.get("beat")):
            chunks.append(cur)
            cur = []
        cur.append(i)
        text = " ".join(words[k]["word"] for k in cur)
        end = w["word"].endswith((".", "?", "!", ",", "—", "–"))
        if len(cur) >= CHUNK_MAX or (end and len(cur) >= CHUNK_MIN) or len(text) > LINE_CHARS * 2 - 4:
            chunks.append(cur)
            cur = []
        elif end and len(cur) < CHUNK_MIN and w["word"].endswith((".", "?", "!")):
            chunks.append(cur)
            cur = []
    if cur:
        if chunks and len(cur) < CHUNK_MIN and words[chunks[-1][-1]].get("beat") == words[cur[0]].get("beat") \
                and len(chunks[-1]) < CHUNK_MAX:
            chunks[-1] += cur
        else:
            chunks.append(cur)
    return chunks


def _two_lines(tokens: list[str]) -> list[list[int]]:
    """Split token indexes into at most two lines of about 18 characters."""
    if len(" ".join(tokens)) <= LINE_CHARS or len(tokens) < 2:
        return [list(range(len(tokens)))]
    best, best_score = 1, 1e9
    for cut in range(1, len(tokens)):
        a, b = " ".join(tokens[:cut]), " ".join(tokens[cut:])
        score = max(len(a), len(b))
        if score < best_score:
            best, best_score = cut, score
    return [list(range(best)), list(range(best, len(tokens)))]


# Goopie-Motion-Specs v2 section 5, measured on "sprints": scale per 30 fps frame from the word's first frame.
WORD_POP_TABLE = (0.38, 0.65, 0.92, 1.16, 1.13, 1.08, 1.03, 1.00)


def _word_pop() -> str:
    first = round(WORD_POP_TABLE[0] * 100)
    parts = [f"\\fscx{first}\\fscy{first}"]
    for i, sc in enumerate(WORD_POP_TABLE[1:]):
        t0, t1 = round(i * 1000 / 30), round((i + 1) * 1000 / 30)
        parts.append(f"\\t({t0},{t1},\\fscx{round(sc * 100)}\\fscy{round(sc * 100)})")
    return "{" + "".join(parts) + "}"


WORD_POP = _word_pop()
WORD_LEAD_S = 3 / 30  # Aidan: captions felt a split second late; full size now lands on the word's sound


def _render_ass_words(words, ass_path, font, y_pct, fill, lowered, raised=()) -> dict:
    """One word at a time: Fredoka, yellow fill, thick dark outline, soft drop shadow, a bouncy pop on every word."""
    cx = SAFE_MARGIN_L + (ASS_WIDTH - SAFE_MARGIN_L - SAFE_MARGIN_R) / 2
    header = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {ASS_WIDTH}", f"PlayResY: {ASS_HEIGHT}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cuberton,{font},{WORD_FONT_SIZE},{_ass_color(fill)},{_ass_color(fill)},"
        f"{_ass_color(WORD_OUTLINE_COLOR)},&H78000000,-1,0,0,0,100,100,2,0,1,{WORD_OUTLINE},{WORD_SHADOW},5,"
        f"{SAFE_MARGIN_L},{SAFE_MARGIN_R},0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    tokens = display_tokens(words)
    events, positions = [], []
    for k, w in enumerate(words):
        # the pop needs 3 frames to reach readable size, so each word starts 3 frames before its sound
        w0 = max(0.0, w["start"] - WORD_LEAD_S)
        w1 = (max(0.0, words[k + 1]["start"] - WORD_LEAD_S) if k + 1 < len(words)
              and words[k + 1]["start"] - w["end"] < 0.35 else w["end"])
        if w1 <= w0 or not tokens[k].strip():
            continue
        y = ROLE_TITLE_Y_PCT if any(a <= w0 < b for a, b in lowered) else y_pct
        if any(a <= w0 < b for a, b in raised):  # L46
            y = RAISED_Y_PCT
        positions.append(y)
        tok = _ass_escape(tokens[k])
        role = re.sub(r"[^A-Z]", "", tok)
        color = ("{\\c" + _ass_color(ROLE_COLORS[role]).replace("&H00", "&H") + "&}") if role in ROLE_COLORS else ""
        pos = "{\\pos(%d,%d)}" % (cx, ASS_HEIGHT * y / 100.0)
        events.append(f"Dialogue: 0,{_ass_time(w0)},{_ass_time(w1)},Cuberton,,0,0,0,,{pos}{WORD_POP}{color}{tok}")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(header + events) + "\n")
    return {"events": len(events), "chunks": len(positions), "y_min_pct": min(positions) if positions else None,
            "y_max_pct": max(positions) if positions else None}


def render_ass_safe(words: list[dict], ass_path: str, font: str, y_pct: float | None = None,
                    highlight: str | None = None, lowered: list[tuple[float, float]] | None = None,
                    raised: list[tuple[float, float]] | None = None) -> dict:
    """Paste 12 captions: 2-4 word chunks, centered y_pct from the top, MarginL 108 /
    MarginR 200, the spoken word in the highlight color, a pop on each new chunk."""
    from app.cuberton import settings as _s

    y_pct = _s.caption_y_pct() if y_pct is None else y_pct
    highlight = highlight or _s.caption_highlight()
    lowered = lowered or []
    if _s.caption_chunk() == "word":
        return _render_ass_words(words, ass_path, font, y_pct, highlight, lowered, raised or [])
    cx = SAFE_MARGIN_L + (ASS_WIDTH - SAFE_MARGIN_L - SAFE_MARGIN_R) / 2
    header = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {ASS_WIDTH}", f"PlayResY: {ASS_HEIGHT}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cuberton,{font},{SAFE_FONT_SIZE},{_ass_color(WHITE)},{_ass_color(WHITE)},&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,1,0,1,{SAFE_OUTLINE},{SAFE_SHADOW},5,{SAFE_MARGIN_L},{SAFE_MARGIN_R},0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    hl = "{\\c" + _ass_color(highlight).replace("&H00", "&H") + "&}"
    white = "{\\c" + _ass_color(WHITE).replace("&H00", "&H") + "&}"
    events, positions = [], []
    tokens_all = display_tokens(words)
    for chunk in chunk_words(words):
        start = words[chunk[0]]["start"]
        end = words[chunk[-1]]["end"]
        y = y_pct
        if any(a <= start < b or a < end <= b for a, b in lowered):
            y = ROLE_TITLE_Y_PCT
        pos = "{\\pos(%d,%d)}" % (cx, ASS_HEIGHT * y / 100.0)
        positions.append(y)
        toks = [tokens_all[k] for k in chunk]
        lines = _two_lines(toks)
        for j, k in enumerate(chunk):
            w0 = words[k]["start"] if j else start
            w1 = words[chunk[j + 1]]["start"] if j + 1 < len(chunk) else end
            if w1 <= w0:
                continue
            parts = []
            for li, line in enumerate(lines):
                seg = []
                for t in line:
                    tok = _ass_escape(toks[t])
                    role = re.sub(r"[^A-Z]", "", tok)
                    if t == j:
                        seg.append(hl + tok + white)
                    elif role in ROLE_COLORS:
                        seg.append("{\\c" + _ass_color(ROLE_COLORS[role]).replace("&H00", "&H") + "&}" + tok + white)
                    else:
                        seg.append(tok)
                joined = ""
                for t, piece in zip(line, seg):
                    glue = "" if (not joined or toks[t].startswith("%")) else " "
                    joined += glue + piece
                parts.append(joined)
            text = "\\N".join(parts)
            # Bubbly pop-in on every new chunk: small, overshoot, settle.
            pop = ("{\\fscx60\\fscy60\\t(0,90,\\fscx114\\fscy114)\\t(90,160,\\fscx100\\fscy100)}"
                   if j == 0 else "")
            events.append(f"Dialogue: 0,{_ass_time(w0)},{_ass_time(w1)},Cuberton,,0,0,0,,{pos}{pop}{text}")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write("\n".join(header + events) + "\n")
    return {"events": len(events), "chunks": len(positions), "y_min_pct": min(positions) if positions else None,
            "y_max_pct": max(positions) if positions else None}


def run_v2(timing: dict, work_dir: str, episode: dict) -> dict:
    """Schema 2 captions: word timings from the timeline (Whisper when available),
    Reels-safe chunks, no captions on silent beats or the tail."""
    from app.cuberton import timeline as tl

    words, source = tl.word_timings(timing, work_dir)
    if not words:
        raise CaptionError("no spoken words in the episode")
    hook = [_norm(w) for w in episode["hook"].split()]
    head = [_norm(w["word"]) for w in words[:len(hook)]]
    if head != hook:
        raise CaptionError(f"first caption words {head} do not spell the hook {hook}")
    if words[0]["start"] > MAX_FIRST_WORD_START:
        raise CaptionError(f"first word starts at {words[0]['start']:.2f}s, after {MAX_FIRST_WORD_START:.1f}s")
    words_json = os.path.join(work_dir, "captions_words.json")
    with open(words_json, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, indent=1)
    lowered = [(s["start"], s["start"] + s["duration"]) for s in timing["shots"]
               if any((p if isinstance(p, str) else p.get("id")) == "role_title" for p in s.get("props", []))]
    font, font_dir = find_font()
    ass_path = os.path.join(work_dir, "captions.ass")
    raised = [(s["start"], s["start"] + s["duration"]) for s in timing["shots"] if caption_raised(s)]
    info = render_ass_safe(words, ass_path, font, lowered=lowered, raised=raised)
    logger.info(f"captions: {len(words)} words (timing: {source}), {info['events']} events, "
                f"y {info['y_min_pct']}-{info['y_max_pct']}%, font {font}")
    hook_end = words[len(hook) - 1]["end"]
    return {"captions_words": words_json, "captions_ass": ass_path, "caption_font": font,
            "caption_font_dir": font_dir, "premise_end": hook_end, "caption_word_count": len(words),
            "caption_timing_source": source, "caption_layout": info}


def run(narration_file: str, work_dir: str, episode: dict, premise_line: str,
        script_text: str, narration_duration: float) -> dict:
    from app.services import subtitle

    raw_srt = os.path.join(work_dir, "captions_raw.srt")
    if os.path.exists(raw_srt):
        os.remove(raw_srt)
    subtitle.create(audio_file=narration_file, subtitle_file=raw_srt, word_level=True)
    if not os.path.isfile(raw_srt):
        raise CaptionError(
            f"Whisper produced no subtitle file for {narration_file} "
            "(is faster-whisper installed and the [whisper] model available?)"
        )

    heard = parse_srt_words(raw_srt)
    if not heard:
        raise CaptionError(f"no words parsed from {raw_srt}")
    words, report = align_to_script(heard, script_text, narration_duration)
    if report["alignment"] < MIN_ALIGNMENT:
        raise CaptionError(
            f"Whisper heard only {report['alignment']:.0%} of the script words exactly "
            f"(needs {MIN_ALIGNMENT:.0%}): the timing failed. Differences: {report['differences'][:10]}"
        )
    with open(os.path.join(work_dir, "captions_alignment.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    if words[0]["start"] > MAX_FIRST_WORD_START:
        raise CaptionError(
            f"first word '{words[0]['word']}' starts at {words[0]['start']:.2f}s, after "
            f"{MAX_FIRST_WORD_START:.1f}s: the premise line must land in the first 2 seconds"
        )
    premise_words = [_norm(w) for w in premise_line.split()]
    tail = [_norm(w["word"]) for w in words[-len(premise_words):]]
    if tail != premise_words:
        raise CaptionError(f"last caption words {tail} do not spell the premise line {premise_words}")
    head = [_norm(w["word"]) for w in words[:len(premise_words)]]
    if head != premise_words:
        raise CaptionError(f"first caption words {head} do not spell the premise line {premise_words}")

    words_json = os.path.join(work_dir, "captions_words.json")
    with open(words_json, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, indent=1)

    font, font_dir = find_font()
    ass_path = os.path.join(work_dir, "captions.ass")
    # Paste 12: captions sit in the Reels safe zone (the Paste 5 bottom style sat under the buttons).
    events = render_ass_safe(words, ass_path, font)["events"]
    premise_end = words[len(premise_words) - 1]["end"]
    logger.info(
        f"captions: {len(words)} words ({report['alignment']:.1%} heard exactly by Whisper), "
        f"{events} events, font {font}, premise ends at {premise_end:.2f}s"
    )
    return {
        "captions_raw": raw_srt,
        "captions_words": words_json,
        "captions_ass": ass_path,
        "caption_font": font,
        "caption_font_dir": font_dir,
        "premise_end": premise_end,
        "caption_word_count": len(words),
    }
