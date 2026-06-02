from __future__ import annotations

import argparse
import json
import sys

from search_as_code.openai_oauth import (
    OpenAIOAuthError,
    default_oauth_config,
    load_oauth_token,
)


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            return _status(args)
        if args.command == "token":
            return _token(args)
    except OpenAIOAuthError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sac-openai-oauth")
    subparsers = parser.add_subparsers(dest="command")

    status = subparsers.add_parser("status", help="Show discovered OAuth auth file and base URL")
    status.add_argument("--json", action="store_true")

    token = subparsers.add_parser("token", help="Resolve or refresh an OAuth access token")
    token.add_argument("--print-token", action="store_true", help="Print the bearer token to stdout")
    return parser


def _status(args: argparse.Namespace) -> int:
    config = default_oauth_config()
    payload = {
        "auth_file": str(config.auth_file),
        "base_url": config.base_url,
        "token_url": config.token_url,
        "write_back": config.write_back,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"auth_file: {payload['auth_file']}")
        print(f"base_url: {payload['base_url']}")
        print(f"token_url: {payload['token_url']}")
        print(f"write_back: {payload['write_back']}")
    return 0


def _token(args: argparse.Namespace) -> int:
    token = load_oauth_token()
    if args.print_token:
        print(token.access_token)
    else:
        print(f"token: available from {token.source}")
        print(f"base_url: {token.base_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

