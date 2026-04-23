"""Tests for candyhouse_sesame.cli."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from candyhouse_sesame import cli


# ---------- credential loading ----------


def test_load_credentials_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESAME_API_KEY", "a")
    monkeypatch.setenv("SESAME_SECRET_KEY", "b")
    monkeypatch.setenv("SESAME_UUID", "c")
    assert cli._load_credentials() == ("a", "b", "c")


@pytest.mark.parametrize("missing", ["SESAME_API_KEY", "SESAME_SECRET_KEY", "SESAME_UUID"])
def test_load_credentials_exits_when_any_missing(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    for name in ("SESAME_API_KEY", "SESAME_SECRET_KEY", "SESAME_UUID"):
        monkeypatch.setenv(name, "x")
    monkeypatch.delenv(missing, raising=False)

    with pytest.raises(SystemExit) as ei:
        cli._load_credentials()

    # sys.exit(<str>) stores the string on SystemExit.code; the interpreter
    # would print it to stderr on unwind, but pytest catches SystemExit first
    # so we assert against the code value directly.
    assert isinstance(ei.value.code, str)
    assert missing in ei.value.code


# ---------- main() ----------


def _set_env(monkeypatch: pytest.MonkeyPatch, secret: str = "00" * 16) -> None:
    monkeypatch.setenv("SESAME_API_KEY", "api")
    monkeypatch.setenv("SESAME_SECRET_KEY", secret)
    monkeypatch.setenv("SESAME_UUID", "uuid")


def test_main_status_prints_json_and_returns_zero(
    urlopen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    _set_env(monkeypatch)
    urlopen.set_response({"CHSesame2Status": "locked", "batteryPercentage": 99})

    rc = cli.main(["status"])

    assert rc == 0
    out = capsys.readouterr().out.strip()
    assert json.loads(out) == {"CHSesame2Status": "locked", "batteryPercentage": 99}
    # compact JSON, no spaces
    assert ", " not in out and ": " not in out


def test_main_command_returns_zero(
    urlopen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    _set_env(monkeypatch)
    urlopen.set_response({"statusCode": 200})

    rc = cli.main(["lock"])

    assert rc == 0
    assert json.loads(capsys.readouterr().out) == {"statusCode": 200}


def test_main_wraps_sesame_error_with_exit_one(
    urlopen, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    _set_env(monkeypatch)
    urlopen.set_http_error(403, "Forbidden", body=b'{"msg":"denied"}')

    rc = cli.main(["status"])

    assert rc == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("ERROR:")
    assert "HTTP 403" in captured.err


def test_main_rejects_bad_secret_via_env(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Non-hex SESAME_SECRET_KEY must become a clean ERROR line, not a traceback."""
    _set_env(monkeypatch, secret="z" * 32)

    rc = cli.main(["status"])

    assert rc == 1
    err = capsys.readouterr().err
    assert err.startswith("ERROR:")
    assert "hex" in err


def test_main_requires_subcommand(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch)
    with pytest.raises(SystemExit) as ei:
        cli.main([])
    # argparse exits with code 2 on usage error
    assert ei.value.code == 2


# ---------- python -m candyhouse_sesame (exit-code propagation) ----------


def test_module_run_propagates_non_zero_exit() -> None:
    """`python -m candyhouse_sesame` must exit non-zero when main() returns 1."""
    # No env vars → _load_credentials sys.exit(1). This path doesn't even
    # reach main()'s return value, but it still proves the module-run entry
    # does not swallow failures.
    result = subprocess.run(
        [sys.executable, "-m", "candyhouse_sesame", "status"],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin"},  # strip SESAME_* if they're set in CI
    )
    assert result.returncode != 0
    assert "SESAME_API_KEY" in result.stderr
