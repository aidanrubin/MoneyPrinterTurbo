"""Episode queue and audience nominations (Paste 7).

next_episode(): a produced episode's part 2 ("continues_in": M) comes first,
because a part 2 is the strongest follow-up in this format; otherwise the
lowest episode_no with no entry in produced.json. Nominations are drafts for
human review: never auto-produced, ignored by the runner.
"""

import datetime as _dt
import json
import os

from app.cuberton import settings


def nominations_path() -> str:
    return settings.resolve_path("cuberton_nominations.json")


def next_episode(episodes: dict | None = None) -> int | None:
    from app.cuberton import episodes as eps
    from app.cuberton.package import load_produced

    episodes = episodes if episodes is not None else eps.load_episodes()
    produced = {e["episode_no"] for e in load_produced()}
    for no in sorted(produced):
        nxt = episodes.get(no, {}).get("continues_in")
        if nxt and nxt in episodes and nxt not in produced:
            return nxt
    pending = sorted(n for n in episodes if n not in produced)
    return pending[0] if pending else None


def load_nominations() -> list[dict]:
    path = nominations_path()
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def append_nomination(hook: str, source: str) -> dict:
    """Add one audience hook as a draft. One hook line, nothing more."""
    hook = (hook or "").strip()
    if not hook or "\n" in hook:
        raise ValueError("a nomination is a single hook line")
    entry = {"hook": hook, "source": source, "received_at": _dt.datetime.now().isoformat(timespec="seconds"),
             "status": "draft"}
    items = load_nominations() + [entry]
    with open(nominations_path(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    return entry
