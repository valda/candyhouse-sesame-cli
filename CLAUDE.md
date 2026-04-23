# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

`candyhouse-sesame-cli` is a small CLI + Python library that controls CANDY HOUSE Sesame smart locks through the public Web API (`app.candyhouse.co/api/sesame2`). It targets SesameOS2/OS3 devices reachable via WiFi Module 2 or Sesame Hub 3. Matter-local flows and Sesame Touch/Bot/Bike are out of scope.

The project intentionally stays minimal: a single runtime dependency (`pycryptodome` for AES-CMAC), stdlib `urllib` for HTTP, `argparse` for the CLI. Don't introduce `requests`, `httpx`, `click`, etc. without a strong reason.

## Development commands

Use `uv` / `uvx` for everything — no system-wide installs. Runtime deps (`pycryptodome`) are declared in `pyproject.toml`, and `pytest` lives in the `test` dependency group — do **not** pass them via `--with` on the command line, that masks version drift. `uv sync` will manage a `.venv/` for test runs; the `uvx --from .` one-shot commands don't need it.

```sh
# Run the CLI from source (requires SESAME_* env vars for real calls)
uvx --from . sesame <status|lock|unlock|toggle>
# or, equivalently:
uvx --from . python -m candyhouse_sesame <status|lock|unlock|toggle>

# Ad-hoc Python against the source tree
uvx --from . python -c "from candyhouse_sesame import SesameClient; ..."

# Run the test suite (offline — HTTP is monkeypatched)
uv run --group test pytest

# Run a single test / file
uv run --group test pytest tests/test_client.py::test_generate_sign_matches_independent_cmac -v

# Build sdist + wheel
uvx --from build pyproject-build
```

No linter or type-checker is configured; don't add one without being asked. The test suite lives in `tests/` and uses pytest with a `urlopen` fixture from `tests/conftest.py` that records requests and stubs responses — **all tests are fully offline and must stay that way**. When adding tests, always monkeypatch `urllib.request.urlopen` (or extend the existing fixture); never hit the real Sesame Web API or PyPI from the suite, including in CI.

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

## Release

PyPI credentials live in `~/.pypirc`. Typical bump-to-release flow:

1. Bump the version in **both** `candyhouse_sesame/__init__.py` (`__version__`) and `pyproject.toml` (`[project].version`) — they must match.
2. Update `README.md` / `CHANGELOG` if the release is user-visible, then commit using a Conventional Commit subject (Japanese, ≤ 50 chars), e.g. `chore: v0.1.2 リリース`.
3. Tag the commit `vX.Y.Z` and push both the branch and the tag (`git push && git push origin vX.Y.Z`).
4. Clean previous artifacts and build: `rm -rf dist/ && uvx --from build pyproject-build` — produces `dist/*.tar.gz` and `dist/*.whl`.
5. Sanity-check the artifacts: `uvx twine check dist/*`.
6. Upload: `uvx twine upload dist/*` (reads `~/.pypirc`).

Do not upload without a matching git tag — the tag is the release's source of truth for reproducing the build later.
