from __future__ import annotations

import argparse
from pathlib import Path

from cnpj_intel import pipeline


def _report(label: str, result: dict[str, int | float | str]) -> None:
    extra = "".join(f" {key}={result[key]}" for key in ("unmatched", "conflicts") if key in result)
    print(
        f"{label}: file={result['file']} rows={result['rows']} seconds={result['seconds']}{extra}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="cnpj-intel", description="Pipeline local CNPJ Receita Federal"
    )
    parser.add_argument("--root", type=Path, default=Path(".local/receita"))
    parser.add_argument("--month", required=True)
    parser.add_argument("--offline", action="store_true", help="Use only raw/<month> ZIP cache")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("list", "extract", "silver", "gold", "mart", "run"):
        item = sub.add_parser(command)
        if command in ("extract", "silver"):
            item.add_argument("--file", action="append", dest="files")
    args = parser.parse_args()
    if args.command == "list":
        for name in pipeline.discover(args.root, args.month, args.offline):
            print(name)
    elif args.command == "extract":
        for name in args.files or pipeline.discover(args.root, args.month, args.offline):
            print(pipeline.extract(args.root, args.month, name, args.offline))
    elif args.command == "silver":
        for result in pipeline.silver(args.root, args.month, args.files, args.offline):
            print(
                f"{result['file']}: rows={result['rows']} seconds={result['seconds']} "
                f"bytes={result['bytes']}"
            )
    elif args.command == "gold":
        _report("gold", pipeline.gold(args.root, args.month))
    elif args.command == "mart":
        _report("mart", pipeline.mart(args.root, args.month))
    else:
        _report("mart", pipeline.run(args.root, args.month, offline=args.offline))


if __name__ == "__main__":
    main()
