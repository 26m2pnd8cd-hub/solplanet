"""Async client for the (unofficial) Solplanet ProCloud web portal.

The official Business API does not expose smart meters connected to an Ai-Hub.
The ProCloud portal (https://pro-cloud.solplanet.net) does, via the same JSON
endpoints its web UI uses:

  POST /api/user/login
  GET  /api/plant/meterListV2?plantId=<plant_id>&current=1&pageSize=10

Uses Home Assistant's shared aiohttp session; no extra requirements.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp

from .const import (
    EP_PROCLOUD_LOGIN,
    EP_PROCLOUD_METER_LIST,
    PROCLOUD_BASE_URL,
    REQUEST_TIMEOUT,
)
from .parser import parse_meter_list

_LOGGER = logging.getLogger(__name__)

# HTTP status the portal uses for an expired / invalid session token.
HTTP_TOKEN_EXPIRED = 444
# Body codes that indicate an expired / invalid session token.
TOKEN_EXPIRED_CODES = {401, 403, 444, 10001, 10002}
_TOKEN_WORDS = ("token", "login", "log in", "session", "unauthor", "expired", "登录", "登陆")


class ProCloudError(Exception):
    """Generic portal / network error."""


class ProCloudAuthError(ProCloudError):
    """Portal login failed (wrong email / password)."""


class ProCloudNoMeterError(ProCloudError):
    """Login worked but the plant has no smart meter."""


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _looks_like_token_error(payload: dict[str, Any]) -> bool:
    code = _to_int(payload.get("code"))
    if code == 200:
        return False
    if code in TOKEN_EXPIRED_CODES:
        return True
    msg = str(payload.get("msg") or payload.get("message") or "").lower()
    return any(word in msg for word in _TOKEN_WORDS)


class ProCloudPortalClient:
    """Minimal async client for ProCloud portal login + smart meter list."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        plant_id: str,
        base_url: str = PROCLOUD_BASE_URL,
        timeout: int = REQUEST_TIMEOUT,
    ) -> None:
        self._session = session
        self._email = str(email).strip()
        self._password = str(password)
        self._plant_id = str(plant_id).strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._token: str | None = None
        self._lock = asyncio.Lock()

    @property
    def plant_id(self) -> str:
        return self._plant_id

    @staticmethod
    def _base_headers() -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "factory": "aiswei",
            "localE": "en_US",
        }

    async def _request(
        self, method: str, path: str, *, params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None, token: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        headers = self._base_headers()
        if token:
            headers["token"] = token
        url = f"{self._base_url}{path}"
        try:
            async with self._session.request(
                method,
                url,
                params=params,
                data=json.dumps(body) if body is not None else None,
                headers=headers,
                timeout=self._timeout,
            ) as resp:
                status = resp.status
                text = await resp.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ProCloudError(f"Connection error on {path}: {err}") from err
        try:
            payload = json.loads(text) if text else {}
        except ValueError as err:
            if status == HTTP_TOKEN_EXPIRED:
                return status, {}
            raise ProCloudError(f"Invalid JSON from {path} (HTTP {status})") from err
        if not isinstance(payload, dict):
            raise ProCloudError(f"Unexpected response from {path}")
        return status, payload

    async def async_login(self) -> str:
        """Log in and cache the portal token."""
        status, payload = await self._request(
            "POST",
            EP_PROCLOUD_LOGIN,
            body={"account": self._email, "pwd": self._password, "type": "account"},
        )
        if status >= 500:
            raise ProCloudError(f"Portal login HTTP {status}")
        code = _to_int(payload.get("code"))
        result = payload.get("result")
        token = result.get("token") if isinstance(result, dict) else None
        if status >= 400 or code != 200 or not token:
            msg = payload.get("msg") or payload.get("message") or ""
            raise ProCloudAuthError(
                f"ProCloud portal login failed (HTTP {status}, code {code}): {msg}".strip()
            )
        self._token = str(token)
        return self._token

    async def _authed_get(
        self, path: str, params: dict[str, str]
    ) -> dict[str, Any]:
        if not self._token:
            async with self._lock:
                if not self._token:
                    await self.async_login()
        status, payload = await self._request("GET", path, params=params, token=self._token)
        if status == HTTP_TOKEN_EXPIRED or (status < 500 and _looks_like_token_error(payload)):
            _LOGGER.debug("ProCloud portal token expired; logging in again")
            self._token = None
            async with self._lock:
                if not self._token:
                    await self.async_login()
            status, payload = await self._request(
                "GET", path, params=params, token=self._token
            )
            if status == HTTP_TOKEN_EXPIRED or _looks_like_token_error(payload):
                self._token = None
                raise ProCloudAuthError(f"ProCloud portal rejected the session on {path}")
        if status >= 400:
            raise ProCloudError(f"HTTP {status} on {path}")
        code = _to_int(payload.get("code"))
        if code != 200:
            raise ProCloudError(
                f"Portal code {code} on {path}: {payload.get('msg') or ''}".strip()
            )
        return payload

    async def async_get_meters(self) -> list[dict[str, Any]]:
        """Return the parsed smart meters of the plant."""
        payload = await self._authed_get(
            EP_PROCLOUD_METER_LIST,
            {"plantId": self._plant_id, "current": "1", "pageSize": "10"},
        )
        return parse_meter_list(payload)

    async def async_validate(self) -> list[dict[str, Any]]:
        """Log in and fetch meters; raise if login fails or no meter is found."""
        await self.async_login()
        meters = await self.async_get_meters()
        if not meters:
            raise ProCloudNoMeterError(
                f"No smart meter found for ProCloud plant {self._plant_id}"
            )
        return meters
