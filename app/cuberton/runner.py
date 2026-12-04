"""Pipeline skeleton for the cuberton mode.

Stages run in pipeline order. Each stage is implemented by a later paste;
until then it raises :class:`StageNotImplemented`, which ends the run cleanly.
"""

import json
import os

from loguru import logger

from app.cuberton import settings

STAGES = ["episode", "script", "voiceover", "captions", "visuals", "compose", "qc", "package"]

# Which paste in the build sequence implements each stage.
_IMPLEMENTED_IN = {
    "episode": 2,
    "script": 2,
    "voiceover": 3,
    "visuals": 4,
    "captions": 5,
    "compose": 5,
    "qc": 6,
    "package": 6,
}


class StageNotImplemented(Exception):
    def __init__(self, stage: str, paste: int):
        self.stage = stage
        self.paste = paste
        super().__init__(f"stage '{stage}' is not implemented yet (Paste {paste})")


class SetupIncomplete(Exception):
    """A required external tool is missing; the run stops cleanly (exit 0)."""


class StageError(RuntimeError):
    """A stage failed; carries the stage name alongside the original error."""

    def __init__(self, stage: str, error: Exception):
        self.stage = stage
        super().__init__(f"cuberton stage '{stage}' failed: {type(error).__name__}: {error}")


def _not_implemented(stage: str):
    raise StageNotImplemented(stage, _IMPLEMENTED_IN[stage])


def work_dir(episode_no: int) -> str:
    return settings.resolve_path(os.path.join("storage", "cuberton", "work", f"ep{episode_no:03d}"))


def stage_episode(ctx: dict):
    from app.cuberton import bible, episodes

    ctx["bible"] = bible.load_bible()
    ctx["episode"] = episodes.get_episode(ctx["episode_no"], bible=ctx["bible"])
    ctx["work_dir"] = work_dir(ctx["episode_no"])
    ep = ctx["episode"]
    logger.info(
        f"episode {ctx['episode_no']}: hook '{ep['hook']}', "
        f"{'schema 2, ending ' + ep['ending'] if ep.get('schema') == 2 else 'shape ' + ep['shape']}, "
        f"{len(ep['beats'])} beats"
    )


def stage_script(ctx: dict):
    from app.cuberton import script

    text, source = script.build_script(ctx["episode"], ctx["bible"])
    os.makedirs(ctx["work_dir"], exist_ok=True)
    script_file = os.path.join(ctx["work_dir"], "script.txt")
    with open(script_file, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    beats_file = os.path.join(ctx["work_dir"], "beats.json")
    with open(beats_file, "w", encoding="utf-8") as f:
        json.dump(ctx["episode"]["beats"], f, ensure_ascii=False, indent=2)
    ctx["script"] = text
    ctx["script_file"] = script_file
    ctx["beats_file"] = beats_file
    logger.info(f"script ({source}, {script.word_count(text)} words) written to {script_file}")


def stage_voiceover(ctx: dict):
    from app.cuberton import voiceover

    script_file = os.path.join(ctx["work_dir"], "script.txt")
    if not os.path.isfile(script_file):
        raise FileNotFoundError(f"script not found, run the script stage first: {script_file}")
    with open(script_file, encoding="utf-8") as f:
        script_text = f.read().strip()

    voiceover.health_check()
    from app.services import voice

    if ctx["episode"].get("schema") == 2:
        from app.cuberton import timeline

        timing = timeline.run(ctx["episode"], ctx["work_dir"])
        ctx["timeline"] = timing
        narration_path, narration_duration = timing["narration_file"], timing["planned_total"]
    else:
        narration_path, narration_duration = voiceover.render_narration(script_text, ctx["work_dir"], ctx["episode"])
        if ctx["episode"].get("_voice"):
            ctx["voice_parts"] = ctx["episode"]["_voice"]
    chant_path = voiceover.render_chant(ctx["episode"], ctx["work_dir"])

    ctx["narration_file"] = narration_path
    ctx["narration_duration"] = narration_duration
    ctx["voice_rate"] = voiceover.rate_for(ctx["episode"])
    ctx["chant_file"] = chant_path
    ctx["chant"] = chant_path or "none"
    ctx["chant_duration"] = float(voice.get_audio_duration(chant_path)) if chant_path else 0.0


def stage_captions(ctx: dict):
    from app.cuberton import captions, script

    if "narration_file" not in ctx:
        raise RuntimeError("no narration in the run context; the voiceover stage must run first")
    if ctx["episode"].get("schema") == 2:
        ctx.update(captions.run_v2(ctx["timeline"], ctx["work_dir"], ctx["episode"]))
        return
    ctx.update(captions.run(
        ctx["narration_file"], ctx["work_dir"], ctx["episode"], script.premise_line(ctx["episode"]),
        ctx["script"], ctx["narration_duration"],
    ))


def stage_visuals(ctx: dict):
    from app.cuberton import assets, setup_check, shots

    if not setup_check.check_tools():
        raise SetupIncomplete("visuals")
    if ctx["episode"].get("schema") == 2:
        from app.cuberton import render

        ctx.update(render.run(ctx))
        return
    missing = assets.ensure_pack(ctx["bible"])
    if missing:
        raise RuntimeError(
            f"asset pack incomplete ({len(missing)} missing; run python -m app.cuberton --build-pack first):\n"
            + "\n".join(missing)
        )
    if "narration_duration" not in ctx:
        raise RuntimeError("no narration duration in the run context; the voiceover stage must run first")

    beats_file = os.path.join(ctx["work_dir"], "beats.json")
    with open(beats_file, encoding="utf-8") as f:
        beats = json.load(f)
    episode = dict(ctx["episode"], beats=beats)
    targets = shots.beat_targets(ctx["script"], beats, ctx["narration_duration"])
    by_beat = {t["beat"]: t for t in targets}
    shot_list = shots.write_shot_list(episode, targets, ctx["bible"])
    logger.info(f"shot list (work order): {shot_list}")

    loop = shots.loop_beat(episode)
    problems, found = [], {}
    for i, beat in enumerate(beats):
        k = shots.beat_no(beat, i)
        if k == loop:
            continue
        path, missing_problems = shots.find_shot(ctx["episode_no"], k)
        if missing_problems:
            problems += missing_problems
            continue
        beat_problems = shots.validate_shot(path, dict(beat, beat=k), ctx["bible"], by_beat[k]["target_duration"])
        problems += [f"beat {k}: {p}" for p in beat_problems]
        found[k] = path
    if problems:
        raise shots.ShotContractError(
            f"{len(problems)} drop-in problem(s) for episode {ctx['episode_no']} "
            f"(work order: {shot_list}):\n" + "\n".join(f"  - {p}" for p in problems)
        )

    from app.cuberton.episodes import peak_beat

    peak = peak_beat(episode)
    entries = []
    for i, beat in enumerate(beats):
        k = shots.beat_no(beat, i)
        shot = found[1] if k == loop else found[k]
        with open(shots.sidecar_path(shot), encoding="utf-8") as f:
            source = json.load(f)["source"]
        entries.append({
            "beat": k,
            "shot_file": shot,
            "target_duration": by_beat[k]["target_duration"],
            "actual_duration": shots.media_duration(shot),
            "cast": beat["cast"],
            "location": beat["location"],
            "source": source,
            "loop_of": 1 if k == loop else None,
            "peak_beat": k == peak,
        })
    shots_file = os.path.join(ctx["work_dir"], "shots.json")
    with open(shots_file, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)
    ctx["shots"] = entries
    ctx["shots_file"] = shots_file
    logger.info(f"{len(entries)} shots validated -> {shots_file}")


def stage_compose(ctx: dict):
    from app.cuberton import compose

    if ctx["episode"].get("schema") == 2:
        ctx.update(compose.compose_v2(ctx))
        return
    for key in ("shots_file", "captions_ass", "narration_file", "chant_file"):
        if key not in ctx:
            raise RuntimeError(f"'{key}' missing from the run context; earlier stages must run first")
    bed = ctx.get("bed") or settings.bed_file() or None
    if bed:
        bed = settings.resolve_path(bed)
    ctx.update(compose.compose(ctx, bed_file=bed))


def stage_qc(ctx: dict):
    from app.cuberton import qc

    final = ctx.get("qc_target") or ctx.get("final_file") or os.path.join(ctx["work_dir"], "final.mp4")
    report = qc.run_all(ctx, final=final)
    ctx["qc_report"] = report
    for c in report["checks"]:
        logger.info(f"QC {c['status']:>7}  {c['check']}: {c['value']}")
    for w in report["warnings"]:
        logger.warning(f"QC WARNING {w}")


def stage_package(ctx: dict):
    from app.cuberton import package

    if not ctx.get("qc_report", {}).get("passed"):
        raise RuntimeError("QC has not passed in this run; nothing is packaged")
    ctx.update(package.package(ctx))


_STAGE_FUNCS = {
    "episode": stage_episode,
    "script": stage_script,
    "voiceover": stage_voiceover,
    "captions": stage_captions,
    "visuals": stage_visuals,
    "compose": stage_compose,
    "qc": stage_qc,
    "package": stage_package,
}


def save_context(ctx: dict):
    """Persist the JSON-safe part of the run context so --from <stage> can resume."""
    if "work_dir" not in ctx:
        return
    keep = {k: v for k, v in ctx.items() if k not in ("bible", "episode")}
    try:
        text = json.dumps(keep, default=str, indent=1)
    except (TypeError, ValueError):
        return
    os.makedirs(ctx["work_dir"], exist_ok=True)
    with open(os.path.join(ctx["work_dir"], "run_context.json"), "w", encoding="utf-8") as f:
        f.write(text)


def load_context(episode_no: int) -> dict:
    path = os.path.join(work_dir(episode_no), "run_context.json")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def run_episode(episode_no: int, stop_at: str | None = None, bed: str | None = None,
                from_stage: str | None = None, extra: dict | None = None) -> dict:
    if stop_at is not None and stop_at not in STAGES:
        raise ValueError(f"invalid stop_at '{stop_at}', expected one of {STAGES}")
    if from_stage is not None and from_stage not in STAGES:
        raise ValueError(f"invalid from_stage '{from_stage}', expected one of {STAGES}")

    ctx = {"episode_no": episode_no, "skipped": [], "bed": bed}
    if from_stage and from_stage != "episode":
        ctx.update(load_context(episode_no))
        ctx["skipped"] = []
    ctx.update(extra or {})
    skip_until = STAGES.index(from_stage) if from_stage else 0
    logger.info(f"start cuberton episode: {episode_no}, stop_at: {stop_at}")
    for i, stage in enumerate(STAGES):
        if 0 < i < skip_until:
            continue
        if i == 0 and skip_until:
            stage_episode(ctx)  # always reload the episode and bible
            continue
        logger.info(f"## cuberton stage: {stage}")
        try:
            _STAGE_FUNCS[stage](ctx)
        except StageNotImplemented as e:
            # Skip and keep going, so later implemented stages still run.
            logger.warning(f"stage '{e.stage}' is not implemented yet (arrives in Paste {e.paste}), skipping")
            ctx["skipped"].append(e.stage)
        except SetupIncomplete:
            logger.warning(f"stage '{stage}' stopped: setup incomplete (see above); nothing was written")
            return ctx
        except Exception as e:
            logger.error(f"cuberton stage '{stage}' failed: {e}")
            raise StageError(stage, e) from e
        else:
            logger.success(f"## cuberton stage finished: {stage}")
            save_context(ctx)
        if stage == stop_at:
            logger.info(f"stop_at '{stop_at}' reached, stopping")
            break
    return ctx
