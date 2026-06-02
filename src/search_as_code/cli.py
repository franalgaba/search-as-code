from __future__ import annotations

import argparse
import json
import sys

from search_as_code import SearchSDK, make_provider
from search_as_code.runner import CodeRunner, RunnerError
from search_as_code.serialization import to_jsonable


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "search":
            return _search(args)
        if args.command == "run":
            return _run(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sac")
    parser.add_argument(
        "--provider",
        default=None,
        help="Search provider: duckduckgo, brave, or memory. Defaults to SEARCH_AS_CODE_PROVIDER or duckduckgo.",
    )
    subparsers = parser.add_subparsers(dest="command")

    search_parser = subparsers.add_parser("search", help="Run a single web search")
    search_parser.add_argument("query")
    search_parser.add_argument("--limit", type=int, default=10)

    run_parser = subparsers.add_parser("run", help="Run a Python search pipeline")
    run_parser.add_argument("pipeline")
    run_parser.add_argument("--timeout", type=int, default=60)
    return parser


def _search(args: argparse.Namespace) -> int:
    sdk = SearchSDK(make_provider(args.provider))
    results = sdk.search.web(args.query, limit=args.limit)
    print(json.dumps(to_jsonable(results), indent=2, ensure_ascii=False))
    return 0


def _run(args: argparse.Namespace) -> int:
    provider = args.provider or "duckduckgo"
    runner = CodeRunner(provider_name=provider, timeout_seconds=args.timeout)
    try:
        result = runner.run_file(args.pipeline)
    except RunnerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(result.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

