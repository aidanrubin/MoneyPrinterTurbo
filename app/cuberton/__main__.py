"""CLI for the cuberton mode.

python -m app.cuberton --episode N [--stop-at STAGE] [--from STAGE] [--preview] [--rerender-shot N[,M]] [--bed PATH]
python -m app.cuberton --make app/cuberton/prompts/epNNN.md [--preview] [--from STAGE] [--only-shot N]
python -m app.cuberton --check-setup
python -m app.cuberton --build-pack
python -m app.cuberton --make-sample-dropins N
python -m app.cuberton --log-stats N --platform instagram --views N --likes N --comments N [--shares N] [--saves N]
python -m app.cuberton --town-request app/cuberton/requests/<name>.md
python -m app.cuberton --new-character app/cuberton/requests/<id>.md
python -m app.cuberton --approve <id> <version>
"""

import argparse
import sys

from app.cuberton.runner import STAGES, run_episode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cuberton",
        description="Generate one episode of the cuberton short-form series.",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--episode", type=int, help="episode number to build")
    action.add_argument("--make", metavar="PROMPT", help="one EPISODE PROMPT file in, finished episode out (Paste 14)")
    action.add_argument("--check-setup", action="store_true",
                        help="check that Blender and ffmpeg/ffprobe are installed (Roblox Studio is optional)")
    action.add_argument("--build-pack", action="store_true",
                        help="build the missing pieces of the write-once asset pack in Blender")
    action.add_argument("--make-sample-dropins", type=int, metavar="EPISODE",
                        help="TEST tool: render contract-valid sample drop-ins for an episode")
    action.add_argument("--log-stats", type=int, metavar="EPISODE", help="log manual stats for a posted episode")
    action.add_argument("--town-request", metavar="FILE", help="run a TOWN REQUEST (Paste 13)")
    action.add_argument("--new-character", metavar="FILE", help="run a NEW CHARACTER block (Paste 15)")
    action.add_argument("--approve", nargs=2, metavar=("ID", "VERSION"), help="approve a registry model version")
    action.add_argument("--remodel-characters", nargs="?", const="", metavar="IDS",
                        help="rebuild the main cast as kits and kit characters on the current molds (new unapproved versions)")
    action.add_argument("--save-molds", nargs="?", const="", metavar="IDS",
                        help="save the built set molds as new unapproved kit versions (comma list; empty = all)")
    parser.add_argument("--stop-at", choices=STAGES, default=None,
                        help="stop after this stage (pipeline order: " + " -> ".join(STAGES) + ")")
    parser.add_argument("--from", dest="from_stage", choices=STAGES, default=None,
                        help="resume from this stage using the saved run context")
    parser.add_argument("--preview", action="store_true", help="fast low-res pass (540x960, 15 fps)")
    parser.add_argument("--rerender-shot", default=None, metavar="N[,M]", help="force re-render of these shots")
    parser.add_argument("--only-shot", type=int, default=None, metavar="N", help="render just this shot (visuals)")
    parser.add_argument("--bed", metavar="PATH", default=None,
                        help="optional music bed for the compose stage (overrides [cuberton] bed_file)")
    parser.add_argument("--qc-file", metavar="PATH", default=None, help="TEST: run the qc stage on this file")
    parser.add_argument("--platform", default="instagram", choices=("instagram", "youtube", "tiktok", "facebook"))
    for name in ("views", "likes", "comments", "shares", "saves"):
        parser.add_argument(f"--{name}", type=int, default=None)
    return parser


def _extra(args) -> dict:
    extra = {"preview": bool(args.preview)}
    if args.rerender_shot:
        extra["rerender_shots"] = [int(x) for x in args.rerender_shot.split(",") if x.strip()]
    if args.only_shot:
        extra["only_shot"] = args.only_shot
    if args.qc_file:
        extra["qc_target"] = args.qc_file
    return extra


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.check_setup:
        from app.cuberton import setup_check

        setup_check.check_tools()
        return 0

    if args.build_pack:
        from app.cuberton import assets, setup_check

        if not setup_check.check_tools():
            return 0
        created = assets.build_pack()
        missing = assets.ensure_pack()
        print(f"build-pack: {len(created)} file(s) created, {len(missing)} missing")
        return 0

    if args.make_sample_dropins is not None:
        from app.cuberton import sample_dropins

        written = sample_dropins.make_sample_dropins(args.make_sample_dropins)
        print(f"make-sample-dropins: {len(written)} file(s) written")
        return 0

    if args.log_stats is not None:
        from app.cuberton import analytics

        if args.views is None or args.likes is None or args.comments is None:
            parser.error("--log-stats needs --views, --likes and --comments")
        rec = analytics.log_manual(args.log_stats, args.platform, args.views, args.likes, args.comments,
                                   args.shares, args.saves)
        print(f"logged {rec['platform']} stats for episode {rec['episode_no']}; report: {analytics.report_path()}")
        return 0

    if args.town_request:
        from app.cuberton import town_request

        town_request.run_file(args.town_request)
        return 0

    if args.new_character:
        from app.cuberton import characters

        characters.run_file(args.new_character)
        return 0

    if args.remodel_characters is not None:
        from app.cuberton import characters, molds

        ids = [i for i in args.remodel_characters.split(",") if i] or None
        if not ids:
            for line in molds.save_cast_molds():
                print(f"saved cast mold {line}")
        for r in characters.remodel(ids):
            print(f"remodeled {r['id']} v{r['version']}")
        return 0

    if args.save_molds is not None:
        from app.cuberton import molds

        for line in molds.save_set_molds([i for i in args.save_molds.split(",") if i] or None):
            print(f"saved mold {line}")
        return 0

    if args.approve:
        from app.cuberton import registry

        registry.approve(args.approve[0], int(str(args.approve[1]).lstrip("v")))
        return 0

    if args.make:
        from app.cuberton import make

        result = make.make(args.make, from_stage=args.from_stage, stop_at=args.stop_at, extra=_extra(args))
        print(f"report: {result.get('report')}" if isinstance(result, dict) else result)
        return 0

    if args.episode < 1:
        parser.error("--episode must be 1 or greater")
    run_episode(args.episode, stop_at=args.stop_at, bed=args.bed, from_stage=args.from_stage, extra=_extra(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
