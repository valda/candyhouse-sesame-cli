"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .client import CMD_CODES, SesameClient, SesameError

ENV_API_KEY = "SESAME_API_KEY"
ENV_SECRET_KEY = "SESAME_SECRET_KEY"
ENV_UUID = "SESAME_UUID"


def _load_credentials() -> tuple[str, str, str]:
    api_key = os.environ.get(ENV_API_KEY, "")
    secret_key = os.environ.get(ENV_SECRET_KEY, "")
    uuid = os.environ.get(ENV_UUID, "")
    missing = [
        name
        for name, value in [
            (ENV_API_KEY, api_key),
            (ENV_SECRET_KEY, secret_key),
            (ENV_UUID, uuid),
        ]
        if not value
    ]
    if missing:
        sys.exit(
            f"ERROR: missing environment variable(s): {', '.join(missing)}\n"
            f"Obtain these from https://biz.candyhouse.co/biz/developer"
        )
    return api_key, secret_key, uuid


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sesame",
        description=(
            "Control CANDY HOUSE Sesame smart locks via the public Web API. "
            "Credentials are read from SESAME_API_KEY, SESAME_SECRET_KEY, "
            "and SESAME_UUID environment variables."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Fetch current device status")
    for cmd in CMD_CODES:
        sub.add_parser(cmd, help=f"Send {cmd} command to the device")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    api_key, secret_key, uuid = _load_credentials()

    try:
        client = SesameClient(api_key, secret_key, uuid)
        if args.command == "status":
            result = client.status()
        else:
            result = client.command(args.command)
    except SesameError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    json.dump(result, sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
