"""Async client for the Solplanet / Aiswei Pro Business Cloud API.

Uses only aiohttp (bundled with Home Assistant) and the Python standard library.
Requests are signed with the Alibaba Cloud API Gateway HMAC-SHA256 scheme.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import time
import uuid
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import (
    API_BASE_URL,
    EP_DEVICE_LIST,
    EP_LAST_TS_DATA,
    EP_PLANT_OVERVIEW,
    REQUEST_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)

ACCEPT = "application/json"

# Business status codes that mean the credentials / permissions are wrong.
AUTH_STATUSES = {10403, 20006}


class SolplanetApiError(Exception):
    """Generic API / network error."""


class SolplanetAuthError(SolplanetApiError):
    """Authentication or authorization failed (bad AppKey/AppSecret/token/apikey)."""


def build_string_to_sign(
    method: str,
    path: str,
    params: dict[str, str],
    signed_headers: dict[str, str],
    accept: str = ACCEPT,
    content_md5: str = "",
    content_type: str = "",
    date: str = "",
) -> str:
    """Build the Alibaba Cloud API Gateway StringToSign.

    Query parameter values are used raw (NOT URL-encoded) in the signature.
    """
    parts = [method.upper(), accept, content_md5, content_type, date]
    header_block = "".join(f"{k}:{signed_headers[k]}\n" for k in sorted(signed_headers))
    if params:
        query = "&".join(
            f"{k}={params[k]}" if params[k] != "" else k for k in sorted(params)
        )
        url = f"{path}?{query}"
    else:
        url = path
    return "\n".join(parts) + "\n" + header_block + url


def sign(string_to_sign: str, secret: str) -> str:
    """Return Base64(HMAC-SHA256(secret, StringToSign))."""
    digest = hmac.new(
        secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256
    ).digest()
    return base64.b64encode(digest).decode("ascii")


class SolplanetProApi:
    """Minimal async client for the three read endpoints used by the integration."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        app_key: str,
        app_secret: str,
        token: str,
        plant_api_key: str,
        base_url: str = API_BASE_URL,
        timeout: int = REQUEST_TIMEOUT,
    ) -> None:
        self._session = session
        self._app_key = str(app_key).strip()
        self._app_secret = str(app_secret).strip()
        self._token = str(token).strip()
        self._plant_api_key = str(plant_api_key).strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    def _headers(self, path: str, params: dict[str, str]) -> dict[str, str]:
        signed = {
            "X-Ca-Key": self._app_key,
            "X-Ca-Nonce": str(uuid.uuid4()),
            "X-Ca-Timestamp": str(int(time.time() * 1000)),
            "X-Ca-Stage": "RELEASE",
        }
        sts = build_string_to_sign("GET", path, params, signed)
        headers = dict(signed)
        headers.update(
            {
                "Accept": ACCEPT,
                "X-Ca-Signature": sign(sts, self._app_secret),
                "X-Ca-Signature-Headers": ",".join(sorted(signed)),
                "X-Ca-Signature-Method": "HmacSHA256",
            }
        )
        return headers

    async def _get(self, path: str, params: dict[str, str]) -> Any:
        headers = self._headers(path, params)
        # Encode the query for transport; the signature used the raw values.
        query = "&".join(
            f"{quote(k, safe='')}={quote(str(v), safe='')}" for k, v in sorted(params.items())
        )
        url = f"{self._base_url}{path}?{query}"
        try:
            async with self._session.get(
                url, headers=headers, timeout=self._timeout
            ) as resp:
                text = await resp.text()
                if resp.status in (401, 403):
                    raise SolplanetAuthError(
                        f"HTTP {resp.status} from gateway: "
                        f"{resp.headers.get('X-Ca-Error-Message', '')}".strip()
                    )
                if resp.status >= 400:
                    msg = resp.headers.get("X-Ca-Error-Message", "")
                    if "signature" in msg.lower() or "app" in msg.lower():
                        raise SolplanetAuthError(f"HTTP {resp.status}: {msg}")
                    raise SolplanetApiError(f"HTTP {resp.status} on {path}: {msg}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SolplanetApiError(f"Connection error on {path}: {err}") from err

        try:
            payload = json.loads(text)
        except ValueError as err:
            raise SolplanetApiError(f"Invalid JSON from {path}") from err

        status = payload.get("status")
        try:
            status = int(status)
        except (TypeError, ValueError):
            pass
        if status != 200:
            info = payload.get("info", "")
            if status in AUTH_STATUSES:
                raise SolplanetAuthError(f"API status {status}: {info}")
            raise SolplanetApiError(f"API status {status} on {path}: {info}")
        return payload.get("data")

    async def get_plant_overview(self) -> dict[str, Any]:
        """Return the plant overview (section 3.2)."""
        data = await self._get(
            EP_PLANT_OVERVIEW,
            {"apikey": self._plant_api_key, "token": self._token},
        )
        return data if isinstance(data, dict) else {}

    async def get_device_list(self) -> list[dict[str, Any]]:
        """Return the list of data loggers (Ai-Hub) with their inverters (section 3.5)."""
        data = await self._get(
            EP_DEVICE_LIST,
            {"apikey": self._plant_api_key, "token": self._token},
        )
        return data if isinstance(data, list) else []

    async def get_last_ts_data(self, inverter_sns: list[str]) -> list[dict[str, Any]]:
        """Return the latest telemetry for the given inverter serials (section 3.7)."""
        if not inverter_sns:
            return []
        data = await self._get(
            EP_LAST_TS_DATA,
            {"isnos": ",".join(inverter_sns), "token": self._token},
        )
        return data if isinstance(data, list) else []

    async def validate(self) -> list[dict[str, Any]]:
        """Validate credentials; return the device list on success."""
        await self.get_plant_overview()
        return await self.get_device_list()
