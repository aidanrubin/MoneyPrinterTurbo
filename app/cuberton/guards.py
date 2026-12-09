"""Pre-render guards: checks on the built render jobs that fail an episode BEFORE Blender spends hours on it.

Every rule here exists because the error reached review once (see app/cuberton/LESSONS.md, lesson ids L1-L16).
In-Blender guards that need the posed scene (tags in frame, hands crossing, frozen bodies, close-up framing) live
in blender/stage_shot.py preflight(). Run: guards.check_jobs(episode, jobs) -> list of problems ("" = clean).
"""

from __future__ import annotations

import math
import os

# L2/L5: what each character's face may do. Guests never speak and never change expression; Joe stays deadpan.
FACE_RULES = {
    "guest": {"talk": False, "punch_face": False},
    "narrator_extra": {"talk": True, "punch_face": False},
}
MIN_GUEST_GAP = 2.8  # L6: crowd Guests closer than this cross arms and stack their tags
MAX_SAME_SETUP_RUN = 2  # L11: at most 2 consecutive shots with the same plate, shot type and subject
MAX_LOCKED_RUN = 3  # L11 / M8.5
LOCKED_SHARE = (0.35, 0.55)  # M8.5 (warning only)
MAX_FLY = 1  # L3 / M8.3: one fly-through per episode
EMPTY_STILL_RUN = 15  # L82: longest still run on an empty locked shot (render.FROZEN_RUN_MAX, the pixel gate)
POOF_FRAMES_S = 0.6  # props_lib.POOF_SECONDS


def _members(job: dict) -> list[dict]:
    return job.get("cast", [])


def check_job(job: dict) -> list[str]:
    errs = []
    ids = {m.get("uid"): m.get("id") for m in _members(job)}
    for uid in job.get("talkers", []):
        rule = FACE_RULES.get(ids.get(uid, ""), {})
        if rule.get("talk") is False:
            errs.append(f"L2 shot {job.get('index')}: {uid} ({ids.get(uid)}) lip-flaps, but that character never talks")
    pos = [(m.get("uid"), m["pos"]) for m in _members(job) if m.get("id") == "guest" and m.get("pos")]
    for i, (a, pa) in enumerate(pos):
        for b, pb in pos[i + 1:]:
            if math.dist(pa[:2], pb[:2]) < MIN_GUEST_GAP:
                errs.append(f"L6 shot {job.get('index')}: Guests {a} and {b} are {math.dist(pa[:2], pb[:2]):.1f} apart "
                            f"(min {MIN_GUEST_GAP}: arms and tags overlap)")
    from app.cuberton import render  # L23: no optical-flow in-betweens on a shot with fast limbs (ghosting)

    if render.fast_motion(job) and "minterpolate" in render._to30(job):
        errs.append(f"L23 shot {job.get('index')}: optical-flow interpolation on a shot with fast motion (ghosting)")
    # L35 (Aidan): Joe never jumps with the Guests (the opening and one more shot had him hopping)
    for a in job.get("actions", []):
        if a.get("who") == "narrator_extra" and a.get("act") in ("jump", "hop", "circle_jump", "hop_travel", "cheer"):
            errs.append(f"L35 shot {job.get('index')}: Joe has '{a['act']}' (Joe never jumps with the Guests)")
    # L27: fast limbs plus a moving camera at 15 fps judder when doubled; the move must be flat (2D) or 30 fps
    if render.fast_motion(job) and int(job.get("fps", 30)) < 30 and job.get("camera") in render.MOVING_CAMERAS \
            and not job.get("flat_move"):
        errs.append(f"L27 shot {job.get('index')}: hop shot with a {job.get('camera')} camera at 15 fps (judder)")
    errs += empty_locked_errors(job)
    tags = [m.get("tag") for m in _members(job) if m.get("tag")]
    dupes = {t for t in tags if tags.count(t) > 1}
    if dupes:
        errs.append(f"L6 shot {job.get('index')}: number tags repeat in one shot: {sorted(dupes)}")
    return errs


def empty_locked_errors(job: dict) -> list[str]:
    """L82 (p2 Mac batch): a locked shot with no cast only moves during its events (poofs, the clock click), so a
    long still stretch encodes as a frozen frame (shot 17: 95% identical, shot 23: an 18-frame still run).
    Needs a creep camera, or events that keep every still stretch within EMPTY_STILL_RUN frames."""
    if job.get("camera", "locked") != "locked" or _members(job):
        return []
    fps, frames = int(job.get("fps", 30)), int(job.get("frames", 0))
    pad = float(job.get("pad_seconds", 0))
    moving = [False] * (frames + 2)
    for pf in job.get("poof_far") or []:
        f0 = 1 + int(round((float(pf.get("at", 0)) + pad) * fps))
        for f in range(f0, min(frames + 1, f0 + int(round(POOF_FRAMES_S * fps)))):
            moving[f] = True
    run = worst = 0
    for f in range(1, frames + 1):
        run = 0 if moving[f] else run + 1
        worst = max(worst, run)
    if worst > EMPTY_STILL_RUN:
        return [f"L82 shot {job.get('index')}: locked shot with no cast stays still for {worst} frames "
                f"(max {EMPTY_STILL_RUN}); use camera creep"]
    return []


def check_sequence(jobs: list[dict]) -> tuple[list[str], list[str]]:
    """Episode-level rules over the shot order. Returns (errors, warnings)."""
    errs, warns = [], []
    jobs = sorted(jobs, key=lambda j: j.get("index", 0))
    setup = lambda j: (j.get("plate", {}).get("id") if isinstance(j.get("plate"), dict) else j.get("plate"),  # noqa: E731
                       j.get("shot"), j.get("focus"), j.get("lens"), str(j.get("orbit")),
                       str((j.get("cam") or {}).get("loc")))  # L39: a new lens, orbit or camera is a new setup
    # L68: a light cut (same frame, only the sky preset changes) continues one shot, it is not a new one
    relit = lambda a, b: setup(a) == setup(b) and a.get("sky_preset") != b.get("sky_preset")  # noqa: E731
    run = 1
    for a, b in zip(jobs, jobs[1:]):
        if relit(a, b):
            continue
        run = run + 1 if setup(a) == setup(b) else 1
        if run > MAX_SAME_SETUP_RUN:
            errs.append(f"L11 shots {b['index'] - run + 1}-{b['index']}: {run} shots in a row with the same setup {setup(b)}")
    run = 0
    for i, j in enumerate(jobs):
        if i and relit(jobs[i - 1], j):
            continue
        run = run + 1 if j.get("camera") == "locked" else 0
        if run > MAX_LOCKED_RUN:
            errs.append(f"L11 shot {j['index']}: {run} locked shots in a row (max {MAX_LOCKED_RUN})")
    flies = [j["index"] for j in jobs if j.get("camera") == "fly"]
    if len(flies) > MAX_FLY:
        errs.append(f"L3 shots {flies}: more than {MAX_FLY} fly-through")
    # L12: no lone-shot light flip (one shot lit sunset between day shots made a white Guest read as brown)
    skies = [j.get("sky_preset", "day") for j in jobs]
    for k in range(1, len(skies) - 1):
        if skies[k] not in ("night", "dawn") and skies[k] != skies[k - 1] and skies[k] != skies[k + 1]:
            errs.append(f"L12 shot {jobs[k]['index']}: lit '{skies[k]}' between '{skies[k - 1]}' and '{skies[k + 1]}' shots")
    if len(skies) >= 3 and skies[-1] != "night" and skies.count(skies[-1]) == 1:
        errs.append(f"L12 shot {jobs[-1]['index']}: the last shot alone is lit '{skies[-1]}'")
    if jobs:
        cuts = [j for i, j in enumerate(jobs) if not (i and relit(jobs[i - 1], j))]  # L68
        share = sum(j.get("camera") == "locked" for j in cuts) / len(cuts)
        if not LOCKED_SHARE[0] <= share <= LOCKED_SHARE[1]:
            warns.append(f"M8.5 locked share {share:.0%} (target {LOCKED_SHARE[0]:.0%}-{LOCKED_SHARE[1]:.0%})")
    return errs, warns


def check_jobs(jobs: list[dict]) -> tuple[list[str], list[str]]:
    errs = [e for j in jobs for e in check_job(j)]
    seq_errs, warns = check_sequence(jobs)
    # L28 (reviewer): sub-1080 plates need the toon upscaler; a plain lanczos 2x reads soft next to goopie
    from app.cuberton import upscale

    small = [j.get("index") for j in jobs if j.get("resolution") and j["resolution"][1] < 1920]
    if small and not upscale.available() and os.environ.get("CUBERTON_UPSCALE", "1") != "0":
        errs.append(f"L28 shots {small[:6]} render below 1080x1920 and the upscaler model is missing "
                    "(assets/cuberton/models/realesr-animevideov3.onnx; copy in project files cuberton-models/)")
    return errs + seq_errs, warns
