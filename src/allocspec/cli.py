"""Command-line entry point: ``allocspec compile``, ``score``, and ``serve``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from allocspec.api import compile_policy
from allocspec.scoring import score_public
from allocspec.universe import load_universe

DISCLAIMER = (
    "Not investment advice. AllocSpec compiles a restricted policy language against a "
    "fictional in-repo universe. It is not a trading system and has no affiliation with "
    "any firm, exchange, or regulator."
)


def _print_result(result) -> None:
    payload = result.to_json_dict()
    print(json.dumps(payload, indent=2, sort_keys=False))
    print()
    print(DISCLAIMER)


def cmd_compile(args: argparse.Namespace) -> int:
    text = args.policy
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    if not text or not str(text).strip():
        print("Provide a policy with --policy or --file.", file=sys.stderr)
        return 2
    universe = load_universe(Path(args.universe)) if args.universe else load_universe()
    result = compile_policy(text, universe, spec_id=args.spec_id)
    _print_result(result)
    return 0 if result.outcome == "ok" else 1


def cmd_serve(args: argparse.Namespace) -> int:
    from allocspec.server import serve

    serve(host=args.host, port=args.port)
    return 0


def cmd_score(_args: argparse.Namespace) -> int:
    report = score_public()
    summary = {k: v for k, v in report.items() if k != "rows"}
    print(json.dumps(summary, indent=2))
    failed = [row for row in report["rows"] if not row["passed"]]
    if failed:
        print("\nFailures:", file=sys.stderr)
        for row in failed:
            print(f"  {row['spec_id']}: {'; '.join(row['reasons'])}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="allocspec",
        description="Compile a restricted English allocation policy into a verified IR and weights.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    compile_p = sub.add_parser("compile", help="Compile one policy paragraph.")
    compile_p.add_argument("--policy", "-p", help="Policy text.")
    compile_p.add_argument("--file", "-f", help="Read policy text from a file.")
    compile_p.add_argument("--universe", help="Optional universe JSON path.")
    compile_p.add_argument("--spec-id", default="pub-interactive")
    compile_p.set_defaults(func=cmd_compile)
    score_p = sub.add_parser("score", help="Score public gold cases.")
    score_p.set_defaults(func=cmd_score)
    serve_p = sub.add_parser("serve", help="Open the local compiler page.")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8765)
    serve_p.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
