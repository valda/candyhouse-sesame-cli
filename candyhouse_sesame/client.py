"""CANDY HOUSE Sesame Web API client (SesameOS2/OS3)."""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from typing import Any

from Crypto.Cipher import AES
from Crypto.Hash import CMAC

BASE_URL = "https://app.candyhouse.co/api/sesame2"

# SesameOS3 command codes. Numbers confirmed for Sesame 3/4/5 locks.
CMD_LOCK = 82
CMD_UNLOCK = 83
CMD_TOGGLE = 88

CMD_CODES = {
    "lock": CMD_LOCK,
    "unlock": CMD_UNLOCK,
    "toggle": CMD_TOGGLE,
}

DEFAULT_TIMEOUT = 15


class SesameError(Exception):
    """Raised on API-level failure (non-2xx response, network error, etc.)."""


class SesameClient:
    """Minimal SesameOS Web API client.

    Requires three credentials, all obtainable from the
    CANDY HOUSE business developer portal (https://biz.candyhouse.co/biz/developer):

    - api_key: per-account API key
    - secret_key: per-device AES-128 secret (32 hex chars)
    - device_uuid: per-device UUID
    """

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        device_uuid: str,
        *,
        base_url: str = BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
        history_tag: str = "candyhouse-sesame-cli",
    ) -> None:
        if not api_key or not secret_key or not device_uuid:
            raise SesameError(
                "api_key, secret_key, and device_uuid are all required"
            )
        try:
            secret_key_bytes = bytes.fromhex(secret_key)
        except ValueError as e:
            raise SesameError(
                "secret_key must be a 32-character hex string"
            ) from e
        if len(secret_key_bytes) != 16:
            raise SesameError(
                f"secret_key must decode to 16 bytes (got {len(secret_key_bytes)})"
            )
        self.api_key = api_key
        self.secret_key = secret_key
        self._secret_key_bytes = secret_key_bytes
        self.device_uuid = device_uuid
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.history_tag = history_tag

    def _generate_sign(self) -> str:
        """AES-CMAC signature over the 3 middle bytes of the LE-encoded timestamp.

        SesameOS signature layout:
            ts = current_unix_time.to_bytes(4, "little")
            message = ts[1:4]  # 3 bytes, skipping the LSB
            sign = CMAC(secret_key, message)
        """
        ts = int(time.time())
        ts_le = ts.to_bytes(4, byteorder="little")
        message = ts_le[1:4]
        cmac = CMAC.new(self._secret_key_bytes, ciphermod=AES)
        cmac.update(message)
        return cmac.hexdigest()

    def _request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {"x-api-key": self.api_key, "Content-Type": "application/json"}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            raise SesameError(
                f"HTTP {e.code} {e.reason}: {body_text[:500]}"
            ) from e
        except urllib.error.URLError as e:
            raise SesameError(f"Network error: {e.reason}") from e

    def status(self) -> dict[str, Any]:
        """GET /sesame2/{uuid} — returns current device state.

        Response includes CHSesame2Status ("locked"/"unlocked"),
        batteryPercentage, batteryVoltage, position, wm2State, timestamp.
        """
        return self._request("GET", f"/{self.device_uuid}")

    def command(self, cmd: str) -> dict[str, Any]:
        """POST /sesame2/{uuid}/cmd — send lock/unlock/toggle.

        Returns the API response (typically ``{"statusCode": 200}``).
        A 200 response only means the command was queued; it does not
        guarantee the physical device moved. Check :meth:`status` a few
        seconds later to confirm.
        """
        if cmd not in CMD_CODES:
            raise SesameError(
                f"Unknown command {cmd!r}; expected one of {sorted(CMD_CODES)}"
            )
        body = {
            "cmd": CMD_CODES[cmd],
            "history": base64.b64encode(self.history_tag.encode()).decode(),
            "sign": self._generate_sign(),
        }
        return self._request("POST", f"/{self.device_uuid}/cmd", body)
