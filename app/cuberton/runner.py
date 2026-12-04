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
    logger.info(
        f"episode {ctx['episode_no']}: hook '{ctx['episode']['hook']}', "
        f"shape {ctx['episode']['shape']}, {len(ctx['episode']['beats'])} beats"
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
    _not_implemented("voiceover")


def stage_captions(ctx: dict):
    _not_implemented("captions")


def stage_visuals(ctx: dict):
    _not_implemented("visuals")


def stage_compose(ctx: dict):
    _not_implemented("compose")


def stage_qc(ctx: dict):
    _not_implemented("qc")


def stage_package(ctx: dict):
    _not_implemented("package")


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


def run_episode(episode_no: int, stop_at: str | None = None) -> dict:
    if stop_at is not None and stop_at not in STAGES:
        raise ValueError(f"invalid stop_at '{stop_at}', expected one of {STAGES}")

    ctx = {"episode_no": episode_no}
    logger.info(f"start cuberton episode: {episode_no}, stop_at: {stop_at}")
    for stage in STAGES:
        logger.info(f"## cuberton stage: {stage}")
        try:
            _STAGE_FUNCS[stage](ctx)
        except StageNotImplemented as e:
            logger.warning(f"stage '{e.stage}' is not implemented yet (arrives in Paste {e.paste}), stopping here")
            return ctx
        except Exception as e:
            logger.error(f"cuberton stage '{stage}' failed: {e}")
            raise StageError(stage, e) from e
        logger.success(f"## cuberton stage finished: {stage}")
        if stage == stop_at:
            logger.info(f"stop_at '{stop_at}' reached, stopping")
            break
    return ctx
