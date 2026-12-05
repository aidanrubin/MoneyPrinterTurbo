"""Hand-placed shot lists: python -m app.cuberton.shot_plan <plan.json>

A plan file pins exact shots for an episode the prompt importer can't place well (e.g. Everyone Is a Guest:
numbered Guests, a night beat, one held reveal). It replaces the shots of the listed beats and sets
episode-level flags in cuberton_episodes.json; lines, timing and everything else stay from --make.
Plan: {"episode_no": 11, "episode": {...flags}, "beats": {"<beat id>": [shot, ...]}}
"""

import json
import os
import sys

EPISODES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "cuberton_episodes.json")


def apply(plan: dict, path: str = EPISODES) -> int:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    eps = data["episodes"] if isinstance(data, dict) else data
    ep = next(e for e in eps if e.get("episode_no") == plan["episode_no"])
    ep.update(plan.get("episode", {}))
    n = 0
    for beat in ep["beats"]:
        shots = plan.get("beats", {}).get(str(beat["id"]))
        if shots is not None:
            beat["shots"] = [dict(s) for s in shots]
            n += 1
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return n


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        print(f"replaced shots in {apply(json.load(fh))} beats")
