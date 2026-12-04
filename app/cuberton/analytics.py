"""Read-only analytics feedback loop (Paste 7).

YouTube: the Data API v3 statistics for the channel's uploads (plain HTTPS,
read only). Instagram (posted first): the Data API cannot read it, so stats are
logged by hand with --log-stats. Every run appends snapshots to
performance_log.json (history is never overwritten) and rewrites
hooks_report.md, ranked by views and grouped by platform and by shape.
Nothing here posts, uploads, or touches engagement.
"""

import datetime as _dt
import json
import os
import re

import requests

from app.cuberton import assets, settings

API = "https://www.googleapis.com/youtube/v3"


def log_path() -> str:
    return os.path.join(assets.assets_root(), "performance_log.json")


def report_path() -> str:
    return os.path.join(assets.assets_root(), "hooks_report.md")


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _load_log() -> list[dict]:
    if not os.path.isfile(log_path()):
        return []
    with open(log_path(), encoding="utf-8") as f:
        return json.load(f)


def _append(records: list[dict]):
    os.makedirs(os.path.dirname(log_path()), exist_ok=True)
    data = _load_log() + records
    with open(log_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _episode_meta(no: int) -> dict:
    from app.cuberton import episodes

    try:
        ep = episodes.get_episode(no)
    except Exception:
        return {"hook": "", "shape": ""}
    return {"hook": ep.get("hook", ""), "shape": ep.get("shape", "schema 2")}


def log_manual(episode_no: int, platform: str, views: int, likes: int, comments: int,
               shares: int | None = None, saves: int | None = None) -> dict:
    rec = {"episode_no": episode_no, "platform": platform, **_episode_meta(episode_no), "video_id": None,
           "title": None, "views": views, "likes": likes, "comments": comments, "shares": shares, "saves": saves,
           "fetched_at": _now()}
    _append([rec])
    write_report()
    return rec


def average_view_duration(video_id: str) -> str:
    """Stub: average view duration needs the YouTube Analytics API (OAuth)."""
    return "not available via Data API"


def fetch_youtube() -> str:
    channel, key = settings.youtube_channel_id(), settings.youtube_api_key()
    if not channel or not key:
        return "not configured"
    ch = requests.get(f"{API}/channels", params={"part": "contentDetails", "id": channel, "key": key}, timeout=20).json()
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        params = {"part": "snippet", "playlistId": uploads, "maxResults": 50, "key": key}
        if token:
            params["pageToken"] = token
        page = requests.get(f"{API}/playlistItems", params=params, timeout=20).json()
        for item in page.get("items", []):
            title = item["snippet"]["title"]
            m = re.search(r"episode\s*(\d+)", title, re.I)
            if "cuberton" in title.lower() and m:
                ids.append((item["snippet"]["resourceId"]["videoId"], title, int(m.group(1))))
        token = page.get("nextPageToken")
        if not token:
            break
    records = []
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        stats = requests.get(f"{API}/videos", params={"part": "statistics", "id": ",".join(v for v, _, _ in batch),
                                                      "key": key}, timeout=20).json()
        by_id = {s["id"]: s["statistics"] for s in stats.get("items", [])}
        for vid, title, no in batch:
            st = by_id.get(vid, {})
            records.append({"episode_no": no, "platform": "youtube", **_episode_meta(no), "video_id": vid,
                            "title": title, "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                            "comments": int(st.get("commentCount", 0)), "fetched_at": _now()})
    _append(records)
    write_report()
    return f"{len(records)} youtube snapshot(s) appended"


def write_report() -> str:
    log = _load_log()
    latest = {}
    for r in log:
        latest[(r["platform"], r["episode_no"])] = r
    lines = ["# Cuberton hooks report", "", f"Generated {_now()} from {len(log)} snapshot(s).", ""]
    for platform in sorted({p for p, _ in latest}):
        rows = sorted((r for (p, _), r in latest.items() if p == platform), key=lambda r: -r["views"])
        lines += [f"## {platform.title()}", "", "| Ep | Hook | Shape | Views | Likes/views | Comments/views |",
                  "|---|---|---|---|---|---|"]
        for r in rows:
            v = max(1, r["views"])
            lines.append(f"| {r['episode_no']} | {r['hook']} | {r['shape']} | {r['views']} | "
                         f"{r['likes'] / v:.3f} | {r['comments'] / v:.3f} |")
        lines += ["", f"### {platform.title()} by shape", "", "| Shape | Episodes | Avg views |", "|---|---|---|"]
        shapes = {}
        for r in rows:
            shapes.setdefault(r["shape"] or "?", []).append(r["views"])
        for shape, views in sorted(shapes.items()):
            lines.append(f"| {shape} | {len(views)} | {sum(views) / len(views):.0f} |")
        lines.append("")
    lines.append("Average view duration: " + average_view_duration("") + ".")
    os.makedirs(os.path.dirname(report_path()), exist_ok=True)
    with open(report_path(), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return report_path()


if __name__ == "__main__":
    print(fetch_youtube())
