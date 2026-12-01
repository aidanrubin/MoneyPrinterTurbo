"""Human-readable script for review, generated from a story spec."""

from __future__ import annotations

from app.shorts.spec import Spec

WORDS_PER_SECOND = 3.4  # fast narrator
HIT_SECONDS = 1.9  # shout + cloud bloom hold


def estimate_seconds(spec: Spec) -> float:
    words = 0
    extra = 0.0
    for b in spec.beats:
        words += len(b.say.split())
        if b.after:
            words += len(b.after.split())
        if b.news:
            words += len(b.news.get("say", "").split())
            extra += 1.0
        if b.kind == "hit":
            extra += HIT_SECONDS
        extra += 0.25
    return words / WORDS_PER_SECOND + extra


def _volume_label(spec: Spec, hit: int) -> str:
    if spec.escalation["mode"] == "effect":
        return "same volume"
    return f"{2 ** (hit - 1)}x as loud as the first"


def render_script(spec: Spec) -> str:
    esc = spec.escalation
    pw = spec.punch_word
    lines: list[str] = []
    lines.append(f"# {spec.title}")
    lines.append("")
    lines.append(f"- Town: **{spec.town['name']}** (invented)")
    if spec.town.get("shops"):
        lines.append(f"- Shops: {', '.join(spec.town['shops'])} (all invented)")
    lines.append(f"- Hero: **{spec.hero['name']}**")
    if spec.neighbors:
        lines.append(f"- Neighbors: {', '.join(n['name'] for n in spec.neighbors)}")
    if esc["mode"] == "effect":
        rule = f"\"{pw}\" stays the SAME volume every hit; the {esc['metric'].lower()} doubles"
    else:
        rule = f"\"{pw}\" doubles in loudness every time"
    lines.append(f"- Escalation: {rule}")
    lines.append(f"- Stat card: {esc['metric']} in {esc['unit'] or 'units'} + comparison, red pill \"{esc['pill']}\"")
    lines.append(f"- Estimated length: ~{estimate_seconds(spec):.0f}s")
    lines.append(f"- Approved for render: {'YES' if spec.approved else 'no (set approved: true)'}")
    lines.append("")
    lines.append("| # | On screen | Narrator (V.O.) | Stat card |")
    lines.append("|---|---|---|---|")

    row = 0

    def add(screen: str, vo: str, card: str = "") -> None:
        nonlocal row
        row += 1
        lines.append(f"| {row} | {screen} | {vo} | {card} |")

    for b in spec.beats:
        if b.kind == "open":
            add("Wide shot of the town street, everyone puffing on yarts", f"\"{b.say}\"")
        elif b.kind == "line":
            add(_shot_text(b.shot), f"\"{b.say}\"")
        elif b.kind == "hit":
            card = (
                f"HIT #{b.hit_index} · **{spec.format_level(b.level)}** = {b.compare}"
                f" ({_volume_label(spec, b.hit_index)})"
            )
            screen = f"{spec.hero['name']} hits the yart, shouts {pw}, cloud blooms"
            if b.react != "none":
                screen += f"; neighbors: {_react_text(b.react)}"
            vo = f"\"{b.say}\" → **{pw}** "
            if b.after:
                vo += f"→ \"{b.after}\""
            add(screen, vo, card)
            if b.news:
                add(
                    "BREAKING NEWS cutaway, ticker: " + b.news.get("ticker", "").strip(" •"),
                    f"\"{b.news.get('say', '')}\" (same narrator)",
                )
        elif b.kind == "closeup":
            add(
                "CLOSE-UP: Gary in the cloud, completely geeked, bloodshot eyes, blank grin",
                f"\"{b.say}\"",
            )
        elif b.kind == "charge":
            add("Yart blinking red, cloud swirling, camera shakes", f"\"{b.say}\"")
        elif b.kind == "outro":
            add(
                "Cloud drifts off; street looks exactly like the opening shot",
                f"\"{b.say}…\" → loops into \"{spec.opening_line}\"",
            )
    lines.append("")
    lines.append("Click track: soft metronome tick under the whole video. No music.")
    return "\n".join(lines)


def _shot_text(shot: str) -> str:
    return {
        "shop_strip": "Shop strip: mailman, barber, Grandma each puffing",
        "yart_mart": "Hero walks out of the Yart Mart with a new yart",
    }.get(shot, shot.replace("_", " "))


def _react_text(react: str) -> str:
    return {
        "glance": "one turns to look",
        "wave": "Mrs. Pebble waves smoke away",
        "cough": "everyone coughing",
        "cough_hard": "doubled over coughing",
        "lost": "Gary wanders into the cloud",
        "flee": "people running",
        "gone": "town swallowed by cloud",
    }.get(react, react)
