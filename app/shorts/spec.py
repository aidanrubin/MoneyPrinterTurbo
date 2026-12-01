"""Story spec: the single source of truth for one "In this town" short.

A spec is a YAML file (see ``shorts/stories/``). It holds the script, the
invented town and shop names, the cast, the escalation rule and the voice.
Everything downstream (audio, 3D scenes, overlays) is derived from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

BEAT_KINDS = {"open", "line", "hit", "closeup", "charge", "outro"}
REACTIONS = ["none", "glance", "wave", "cough", "cough_hard", "lost", "flee", "gone"]
ESCALATION_MODES = {"loudness", "effect"}


class SpecError(ValueError):
    pass


@dataclass
class Beat:
    kind: str
    say: str
    shot: str = ""
    compare: str = ""
    after: str | None = None
    react: str = "none"
    final: bool = False
    news: dict | None = None
    # filled in by Spec for hit beats
    hit_index: int = 0  # 1-based
    level: float = 0.0  # metric value at this hit


@dataclass
class Spec:
    path: Path
    id: str
    title: str
    approved: bool
    town: dict
    hero: dict
    neighbors: list[dict]
    punch_word: str
    escalation: dict
    voice: dict
    beats: list[Beat] = field(default_factory=list)

    @property
    def hits(self) -> list[Beat]:
        return [b for b in self.beats if b.kind == "hit"]

    @property
    def opening_line(self) -> str:
        return self.beats[0].say

    def level_parts(self, value: float) -> tuple[str, str]:
        unit = self.escalation.get("unit", "")
        if value == 1 and unit.endswith("s"):
            unit = unit[:-1]
        num = f"{int(value):,}" if value == int(value) else f"{value:g}"
        return num, unit

    def format_level(self, value: float) -> str:
        return " ".join(self.level_parts(value)).strip()


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise SpecError(msg)


def load_spec(path: str | Path) -> Spec:
    path = Path(path)
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    for key in ("id", "title", "town", "hero", "punch_word", "escalation", "beats"):
        _require(key in data, f"{path}: missing '{key}'")

    esc = dict(data["escalation"])
    esc.setdefault("mode", "loudness")
    esc.setdefault("start", 1)
    esc.setdefault("pill", "x2 EVERY TIME")
    esc.setdefault("metric", "LOUDNESS" if esc["mode"] == "loudness" else "SIZE")
    esc.setdefault("unit", "")
    _require(esc["mode"] in ESCALATION_MODES, f"escalation.mode must be one of {ESCALATION_MODES}")

    town = dict(data["town"])
    _require(bool(town.get("name")), "town.name is required (an invented name)")
    town.setdefault("shops", [])

    voice = {
        "engine": "auto",
        "edge_voice": "en-US-AndrewNeural",
        "edge_rate": "+20%",
        "kokoro_voice": "am_puck",
        "kokoro_speed": 1.2,
        **(data.get("voice") or {}),
    }

    beats: list[Beat] = []
    hit_no = 0
    for i, raw in enumerate(data["beats"]):
        _require(isinstance(raw, dict), f"beat {i}: must be a mapping")
        kind = raw.get("kind")
        _require(kind in BEAT_KINDS, f"beat {i}: kind must be one of {sorted(BEAT_KINDS)}")
        _require(bool(raw.get("say")), f"beat {i}: 'say' is required")
        react = raw.get("react", "none")
        _require(react in REACTIONS, f"beat {i}: react must be one of {REACTIONS}")
        beat = Beat(
            kind=kind,
            say=str(raw["say"]).strip(),
            shot=raw.get("shot", ""),
            compare=raw.get("compare", ""),
            after=raw.get("after"),
            react=react,
            final=bool(raw.get("final", False)),
            news=raw.get("news"),
        )
        if kind == "hit":
            hit_no += 1
            beat.hit_index = hit_no
            beat.level = float(esc["start"]) * (2 ** (hit_no - 1))
            _require(bool(beat.compare), f"beat {i}: hit beats need a 'compare'")
        beats.append(beat)

    _require(beats and beats[0].kind == "open", "the first beat must be kind: open")
    _require(beats[-1].kind == "outro", "the last beat must be kind: outro (it loops)")
    _require(
        beats[0].say.lower().startswith("in this town"),
        "the opening line must start with 'In this town'",
    )
    _require(1 <= hit_no <= 14, "use between 1 and 14 hit beats")

    return Spec(
        path=path,
        id=str(data["id"]),
        title=str(data["title"]),
        approved=bool(data.get("approved", False)),
        town=town,
        hero=dict(data["hero"]),
        neighbors=list(data.get("neighbors") or []),
        punch_word=str(data["punch_word"]),
        escalation=esc,
        voice=voice,
        beats=beats,
    )
