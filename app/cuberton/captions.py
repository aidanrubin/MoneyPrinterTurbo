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

from app.cuberton import settings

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


def find_font() -> tuple[str, str | None]:
    """First available caption font: (family name, directory holding it)."""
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
    events = render_ass(words, ass_path, settings.caption_style(), episode["hook_keywords"], font)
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
