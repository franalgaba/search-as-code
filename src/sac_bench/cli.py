from __future__ import annotations

import argparse
import json
import sys

from sac_bench.datasets import (
    PUBLIC_DATA_URLS,
    SUPPORTED_SUITES,
    DatasetError,
    fetch_public_dataset,
    load_tasks,
)
from sac_bench.openai_client import OpenAIError
from sac_bench.runner import BenchmarkRunner, summarize


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return _list()
        if args.command == "inspect":
            return _inspect(args)
        if args.command == "fetch":
            return _fetch(args)
        if args.command == "run":
            return _run(args)
    except (DatasetError, OpenAIError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sac-bench")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("list", help="List supported benchmark suites")

    inspect_parser = subparsers.add_parser("inspect", help="Load tasks and print a small sample")
    inspect_parser.add_argument("--suite", required=True, choices=sorted(SUPPORTED_SUITES))
    inspect_parser.add_argument("--data")
    inspect_parser.add_argument("--limit", type=int, default=3)

    fetch_parser = subparsers.add_parser("fetch", help="Download a public benchmark dataset")
    fetch_parser.add_argument("--suite", required=True, choices=sorted(PUBLIC_DATA_URLS))
    fetch_parser.add_argument("--output", required=True)

    run_parser = subparsers.add_parser("run", help="Run a benchmark suite through Search as Code")
    run_parser.add_argument("--suite", required=True, choices=sorted(SUPPORTED_SUITES))
    run_parser.add_argument("--data")
    run_parser.add_argument("--provider", default="memory")
    run_parser.add_argument("--limit", type=int)
    run_parser.add_argument("--output")
    run_parser.add_argument("--model")
    run_parser.add_argument(
        "--planner",
        choices=["model", "template"],
        default="model",
        help="Who writes each per-sample retrieval pipeline. Defaults to model.",
    )
    run_parser.add_argument("--planner-prompt", help="Optional extra prompt text for the model planner")
    run_parser.add_argument("--openai", action="store_true", help="Use OpenAI to synthesize answers from retrieved evidence")
    run_parser.add_argument("--judge", action="store_true", help="Use OpenAI to judge non-exact answers")
    run_parser.add_argument("--save-code", action="store_true", help="Include generated retrieval code in JSONL output")
    run_parser.add_argument("--max-plan-attempts", type=int, default=2)
    run_parser.add_argument("--fail-fast", action="store_true", help="Abort on the first failed sample")
    return parser


def _list() -> int:
    print("\n".join(sorted(SUPPORTED_SUITES)))
    return 0


def _inspect(args: argparse.Namespace) -> int:
    tasks = load_tasks(args.suite, args.data, args.limit)
    for task in tasks:
        print(json.dumps(task.__dict__, ensure_ascii=False))
    return 0


def _fetch(args: argparse.Namespace) -> int:
    output = fetch_public_dataset(args.suite, args.output)
    print(str(output))
    return 0


def _run(args: argparse.Namespace) -> int:
    runner = BenchmarkRunner(
        suite=args.suite,
        provider=args.provider,
        data_path=args.data,
        limit=args.limit,
        output_path=args.output,
        model=args.model,
        planner_name=args.planner,
        planner_prompt_path=args.planner_prompt,
        use_openai=args.openai,
        use_judge=args.judge,
        save_code=args.save_code,
        max_plan_attempts=args.max_plan_attempts,
        continue_on_error=not args.fail_fast,
    )
    results = runner.run()
    print(json.dumps(summarize(results), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
