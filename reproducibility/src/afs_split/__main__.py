# SPDX-License-Identifier: Apache-2.0
"""Console entry point for the reference examples and offline planner."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .engine import CUTS
from .sample import demo, worker
from .planner import Constraints, Profile, rank


def main():
    if sys.argv[1:] == ["_worker"]:
        worker()
        return 0
    if len(sys.argv) == 4 and sys.argv[1] == "_replay":
        from .replay import worker as replay_worker
        replay_worker(*sys.argv[2:])
        return 0
    from .replay import METHODS, replay
    parser = argparse.ArgumentParser(prog="afs-split")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="explain a placement decision").add_argument(
        "profile", type=Path, help="JSON profiles and constraints")
    run = commands.add_parser("demo", help="run the four-turn device/edge example")
    g = run.add_mutually_exclusive_group()
    g.add_argument("--cut", choices=["all", *CUTS], default="all")
    g.add_argument("--profile", type=Path, help="choose a cut before execution")
    play = commands.add_parser("replay", help="compare equivalent executions of a trusted adapter")
    play.add_argument("--adapter", required=True, type=Path, help="trusted Python file with make_operators()")
    play.add_argument("--trace", required=True, type=Path, help="trace JSON file")
    play.add_argument("--timing", action="store_true", help="also time one local session per method")
    group = play.add_mutually_exclusive_group()
    group.add_argument("--cut", choices=["all", *METHODS], default="all")
    group.add_argument("--profile", type=Path, help="use one feasible placement")
    args = parser.parse_args()
    path = args.profile
    result = {}
    if path:
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            rows = rank([Profile(**row) for row in data["profiles"]],
                        Constraints(**data["constraints"]))
        except (KeyError, OSError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        choice = next((row.cut for row in rows if not row.excluded), None)
        result.update(selected=choice, estimates=[asdict(row) for row in rows],
                      estimate_basis="user-supplied inputs, serialized execution")
        if choice is None:
            print(json.dumps(result, indent=2))
            return 2
    if args.command == "demo":
        cuts = [choice] if path else (CUTS if args.cut == "all" else [args.cut])
        result["runs"] = demo(cuts)
    if args.command == "replay":
        methods = [choice] if path else (METHODS if args.cut == "all" else [args.cut])
        try:
            trace = json.loads(args.trace.read_text(encoding="utf-8-sig"))
            result.update(replay(args.adapter, trace, methods, timing=args.timing))
        except (OSError, ValueError, TypeError, AttributeError, RuntimeError) as exc:
            parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
