# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

`candyhouse-sesame-cli` is a small CLI + Python library that controls CANDY HOUSE Sesame smart locks through the public Web API (`app.candyhouse.co/api/sesame2`). It targets SesameOS2/OS3 devices reachable via WiFi Module 2 or Sesame Hub 3. Matter-local flows and Sesame Touch/Bot/Bike are out of scope.

The project intentionally stays minimal: a single runtime dependency (`pycryptodome` for AES-CMAC), stdlib `urllib` for HTTP, `argparse` for the CLI. Don't introduce `requests`, `httpx`, `click`, etc. without a strong reason.

## Development commands

This repository has no venv of its own; use `uvx` to run against the project without installing.

```sh
# Run the CLI from source (requires SESAME_* env vars for real calls)
uvx --with pycryptodome --from . python -m candyhouse_sesame <status|lock|unlock|toggle>

# Ad-hoc Python against the source tree
uvx --with pycryptodome --from . python -c "from candyhouse_sesame import SesameClient; ..."

# Build sdist + wheel
uvx --from build python -m build

# Run the test suite (offline — HTTP is monkeypatched)
uvx --with pycryptodome --with-editable . --from pytest pytest

# Run a single test / file
uvx --with pycryptodome --with-editable . --from pytest pytest tests/test_client.py::test_generate_sign_matches_independent_cmac -v
```

No linter or type-checker is configured; don't add one without being asked. The test suite lives in `tests/` and uses pytest with a `urlopen` fixture from `tests/conftest.py` that records requests and stubs responses — all tests are fully offline.

## Architecture

Three modules, each with one responsibility:

- **`candyhouse_sesame/client.py`** — `SesameClient` + `SesameError`. Pure library layer: AES-CMAC signing, `urllib.request` calls, JSON decode. Never reads env vars, never prints, never calls `sys.exit`. All failure modes (bad credentials, HTTPError, URLError, unknown command) raise `SesameError`.
- **`candyhouse_sesame/cli.py`** — argparse entry point (`sesame`). Reads `SESAME_API_KEY`, `SESAME_SECRET_KEY`, `SESAME_UUID` from the environment, catches `SesameError` from the library, prints `ERROR: ...` to stderr and returns exit code 1. Success prints a single JSON line.
- **`candyhouse_sesame/__main__.py`** — enables `python -m candyhouse_sesame`. Must call `sys.exit(main())` so the module-run path propagates the CLI's exit code (not just the `sesame` console script).

### Library / CLI boundary

Keep the library usable standalone (the README documents `from candyhouse_sesame import SesameClient`). Concretely:

- Credential validation and error normalization belong in `SesameClient.__init__` so library users get `SesameError`, not raw `ValueError` from `bytes.fromhex()` downstream.
- The CLI wraps **both** `SesameClient(...)` construction and the subsequent call in one `try` block, because construction can now raise `SesameError`.

### Signing protocol

`_generate_sign()` is the one piece that isn't obvious from the code alone:

1. `ts = int(time.time()).to_bytes(4, "little")`
2. message = `ts[1:4]` — the **three middle bytes**, dropping the LSB
3. sign = AES-CMAC(secret_key_bytes, message).hex()

The secret key is 32 hex chars → 16 bytes (AES-128). It is decoded once in `__init__` and cached as `_secret_key_bytes`; don't re-decode on every call.

### Command codes

`CMD_CODES` in `client.py` maps CLI verbs to SesameOS numeric opcodes (`lock=82`, `unlock=83`, `toggle=88`). The CLI builds its subparsers by iterating this dict, so adding a new verb in one place adds it to the CLI automatically.

## Known design tradeoffs — do not "fix" without asking

- **`lock`/`unlock` return after cloud accepts the request**, not after the physical lock moves. A `{"statusCode":200}` response plus exit 0 does not guarantee the door actually locked. The README documents this and tells users to re-check `sesame status`. A previous review flagged this as risky; the project owner chose to keep the current behavior and not add polling. Do not add a `command_and_wait` / status-poll path unless explicitly asked.
- **Home Assistant example uses `optimistic: true`** in the README template lock. This is consistent with the point above — stays as-is.

## Packaging

- Build backend: `hatchling`. Wheel packages only `candyhouse_sesame/`.
- Console script: `sesame = candyhouse_sesame.cli:main` (defined in `pyproject.toml`).
- Python floor: 3.9. `from __future__ import annotations` is used so `tuple[str, str, str]` / `dict[str, Any]` syntax is fine at runtime on 3.9.
- Version is defined once in `candyhouse_sesame/__init__.py` as `__version__` and re-used by the CLI's `--version`; keep `pyproject.toml`'s `version` in sync when bumping.
