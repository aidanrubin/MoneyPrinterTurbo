"""CLI for the cuberton mode.

python -m app.cuberton --episode N [--stop-at STAGE] [--bed PATH]
python -m app.cuberton --check-setup
python -m app.cuberton --build-pack
python -m app.cuberton --make-sample-dropins N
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
    action.add_argument("--check-setup", action="store_true",
                        help="check that Blender, Roblox Studio and ffmpeg/ffprobe are installed")
    action.add_argument("--build-pack", action="store_true",
                        help="build the missing pieces of the write-once asset pack in Blender")
    action.add_argument("--make-sample-dropins", type=int, metavar="EPISODE",
                        help="TEST tool: render contract-valid sample drop-ins for an episode")
    parser.add_argument(
        "--stop-at",
        choices=STAGES,
        default=None,
        help="with --episode: stop after this stage (pipeline order: " + " -> ".join(STAGES) + ")",
    )
    parser.add_argument(
        "--bed",
        metavar="PATH",
        default=None,
        help="with --episode: optional music bed for the compose stage (overrides [cuberton] bed_file)",
    )
    return parser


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

    if args.episode < 1:
        parser.error("--episode must be 1 or greater")
    run_episode(args.episode, stop_at=args.stop_at, bed=args.bed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
