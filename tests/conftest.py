"""Shared pytest fixtures for offline tests."""
from __future__ import annotations

import io
import json
import urllib.error
from typing import Any, Callable

import pytest


class FakeResponse:
    """Minimal context-manager stand-in for urlopen()'s return value."""

    def __init__(self, payload: bytes) -> None:
        self._buf = io.BytesIO(payload)

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_: object) -> None:
        self._buf.close()

    def read(self) -> bytes:
        return self._buf.read()


class UrlopenRecorder:
    """Records the last urlopen() call and returns a pre-configured result."""

    def __init__(self) -> None:
        self.last_request: Any = None
        self.last_timeout: Any = None
        self._result: Callable[[], Any] = lambda: FakeResponse(b"{}")

    def set_response(self, payload: dict[str, Any] | bytes) -> None:
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self._result = lambda: FakeResponse(data)

    def set_http_error(self, code: int, reason: str, body: bytes = b"") -> None:
        def _raise() -> Any:
            raise urllib.error.HTTPError(
                url="http://example/", code=code, msg=reason, hdrs=None, fp=io.BytesIO(body)
            )

        self._result = _raise

    def set_url_error(self, reason: str) -> None:
        def _raise() -> Any:
            raise urllib.error.URLError(reason)

        self._result = _raise

    def __call__(self, request: Any, timeout: Any = None) -> Any:
        self.last_request = request
        self.last_timeout = timeout
        return self._result()


@pytest.fixture
def urlopen(monkeypatch: pytest.MonkeyPatch) -> UrlopenRecorder:
    recorder = UrlopenRecorder()
    monkeypatch.setattr("candyhouse_sesame.client.urllib.request.urlopen", recorder)
    return recorder


VALID_SECRET = "00112233445566778899aabbccddeeff"  # 32 hex chars == 16 bytes


@pytest.fixture
def valid_secret() -> str:
    return VALID_SECRET
