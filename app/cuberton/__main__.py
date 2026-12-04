"""CLI for the cuberton mode: python -m app.cuberton --episode N [--stop-at STAGE]."""

import argparse
import sys

from app.cuberton.runner import STAGES, run_episode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cuberton",
        description="Generate one episode of the cuberton short-form series.",
    )
    parser.add_argument("--episode", type=int, required=True, help="episode number to build")
    parser.add_argument(
        "--stop-at",
        choices=STAGES,
        default=None,
        help="stop after this stage (pipeline order: " + " -> ".join(STAGES) + ")",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.episode < 1:
        build_parser().error("--episode must be 1 or greater")
    run_episode(args.episode, stop_at=args.stop_at)
    return 0


if __name__ == "__main__":
    sys.exit(main())
