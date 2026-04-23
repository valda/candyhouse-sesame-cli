"""Tests for candyhouse_sesame.client."""
from __future__ import annotations

import base64
import json

import pytest
from Crypto.Cipher import AES
from Crypto.Hash import CMAC

from candyhouse_sesame.client import (
    BASE_URL,
    CMD_CODES,
    SesameClient,
    SesameError,
)


# ---------- __init__ validation ----------


def test_init_accepts_valid_credentials(valid_secret: str) -> None:
    c = SesameClient("api", valid_secret, "uuid")
    assert c.api_key == "api"
    assert c.device_uuid == "uuid"
    assert c.secret_key == valid_secret
    assert c._secret_key_bytes == bytes.fromhex(valid_secret)
    assert len(c._secret_key_bytes) == 16


@pytest.mark.parametrize(
    "api_key, secret, uuid",
    [
        ("", "00" * 16, "uuid"),
        ("api", "", "uuid"),
        ("api", "00" * 16, ""),
    ],
)
def test_init_rejects_empty_credential(api_key: str, secret: str, uuid: str) -> None:
    with pytest.raises(SesameError, match="all required"):
        SesameClient(api_key, secret, uuid)


def test_init_rejects_non_hex_secret() -> None:
    with pytest.raises(SesameError, match="32-character hex string"):
        SesameClient("api", "z" * 32, "uuid")


@pytest.mark.parametrize("secret", ["00" * 8, "00" * 32])
def test_init_rejects_wrong_length_secret(secret: str) -> None:
    with pytest.raises(SesameError, match="16 bytes"):
        SesameClient("api", secret, "uuid")


def test_init_strips_trailing_slash_from_base_url(valid_secret: str) -> None:
    c = SesameClient("api", valid_secret, "uuid", base_url="https://example.com/api/")
    assert c.base_url == "https://example.com/api"


# ---------- _generate_sign ----------


def test_generate_sign_matches_independent_cmac(
    valid_secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sign must be AES-CMAC over the 3 middle bytes of the LE 4-byte timestamp."""
    monkeypatch.setattr("candyhouse_sesame.client.time.time", lambda: 1_700_000_000.5)

    c = SesameClient("api", valid_secret, "uuid")
    sign = c._generate_sign()

    ts = 1_700_000_000
    message = ts.to_bytes(4, "little")[1:4]
    cmac = CMAC.new(bytes.fromhex(valid_secret), ciphermod=AES)
    cmac.update(message)
    assert sign == cmac.hexdigest()
    assert len(sign) == 32


def test_generate_sign_differs_by_key(
    valid_secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("candyhouse_sesame.client.time.time", lambda: 1_700_000_000)

    a = SesameClient("api", valid_secret, "uuid")._generate_sign()
    b = SesameClient("api", "ff" * 16, "uuid")._generate_sign()
    assert a != b


# ---------- status ----------


def test_status_issues_get_with_headers(urlopen, valid_secret: str) -> None:
    urlopen.set_response({"CHSesame2Status": "locked"})
    c = SesameClient("api-xyz", valid_secret, "dev-uuid")

    result = c.status()

    assert result == {"CHSesame2Status": "locked"}
    req = urlopen.last_request
    assert req.full_url == f"{BASE_URL}/dev-uuid"
    assert req.get_method() == "GET"
    assert req.data is None
    assert req.headers["X-api-key"] == "api-xyz"
    assert urlopen.last_timeout == c.timeout


def test_status_returns_empty_dict_on_empty_body(urlopen, valid_secret: str) -> None:
    urlopen.set_response(b"")
    c = SesameClient("api", valid_secret, "uuid")
    assert c.status() == {}


# ---------- command ----------


@pytest.mark.parametrize("verb", sorted(CMD_CODES))
def test_command_posts_expected_body(urlopen, valid_secret: str, verb: str) -> None:
    urlopen.set_response({"statusCode": 200})
    c = SesameClient("api", valid_secret, "dev-uuid", history_tag="claude-tests")

    result = c.command(verb)

    assert result == {"statusCode": 200}
    req = urlopen.last_request
    assert req.full_url == f"{BASE_URL}/dev-uuid/cmd"
    assert req.get_method() == "POST"
    assert req.headers["Content-type"] == "application/json"

    body = json.loads(req.data)
    assert body["cmd"] == CMD_CODES[verb]
    assert body["history"] == base64.b64encode(b"claude-tests").decode()
    assert len(body["sign"]) == 32
    int(body["sign"], 16)  # must be hex


def test_command_rejects_unknown_verb(valid_secret: str) -> None:
    c = SesameClient("api", valid_secret, "uuid")
    with pytest.raises(SesameError, match="Unknown command"):
        c.command("explode")


# ---------- error normalization ----------


def test_http_error_is_wrapped(urlopen, valid_secret: str) -> None:
    urlopen.set_http_error(403, "Forbidden", body=b'{"message":"nope"}')
    c = SesameClient("api", valid_secret, "uuid")
    with pytest.raises(SesameError) as ei:
        c.status()
    assert "HTTP 403" in str(ei.value)
    assert "nope" in str(ei.value)


def test_url_error_is_wrapped(urlopen, valid_secret: str) -> None:
    urlopen.set_url_error("name resolution failed")
    c = SesameClient("api", valid_secret, "uuid")
    with pytest.raises(SesameError, match="Network error"):
        c.status()
