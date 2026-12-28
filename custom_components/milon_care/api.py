"""Async client for the milon care member API (used by the milonME NEXT app).

Authentication uses the Keycloak realm of milon (public client ``milon-member``).
The password is only used once during setup to obtain an *offline* refresh
token. The integration stores that refresh token, never the password.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .const import (
    API_BASE,
    API_VERSION,
    CLIENT_ID,
    LOGOUT_URL,
    SCOPE,
    TOKEN_URL,
)

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=30)
USER_AGENT = "HomeAssistant-milon-care (+https://github.com/HalmSascha/ha-milon-care)"


class MilonError(Exception):
    """Generic communication error."""


class MilonAuthError(MilonError):
    """Credentials or refresh token rejected."""


async def async_login(
    session: aiohttp.ClientSession, email: str, password: str
) -> dict[str, Any]:
    """Exchange e-mail and password for tokens (Keycloak password grant)."""
    data = {
        "grant_type": "password",
        "client_id": CLIENT_ID,
        "scope": SCOPE,
        "username": email,
        "password": password,
    }
    return await _token_request(session, data)


async def async_logout(session: aiohttp.ClientSession, refresh_token: str) -> None:
    """End the (offline) session belonging to a refresh token. Errors are ignored."""
    try:
        async with session.post(
            LOGOUT_URL,
            data={"client_id": CLIENT_ID, "refresh_token": refresh_token},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        ) as resp:
            _LOGGER.debug("Logout returned HTTP %s", resp.status)
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        _LOGGER.debug("Logout failed: %s", err)


async def _token_request(
    session: aiohttp.ClientSession, data: dict[str, str]
) -> dict[str, Any]:
    try:
        async with session.post(
            TOKEN_URL,
            data=data,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        ) as resp:
            body = await resp.json(content_type=None)
            if resp.status in (400, 401):
                error = (body or {}).get("error", "")
                if error in ("invalid_grant", "unauthorized_client", "invalid_client"):
                    raise MilonAuthError(error)
            if resp.status != 200 or "access_token" not in (body or {}):
                raise MilonError(f"Token endpoint returned HTTP {resp.status}")
            return body
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        raise MilonError(f"Token request failed: {err}") from err


class MilonCareClient:
    """Member API client with automatic token refresh."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        refresh_token: str,
        on_refresh_token: Callable[[str], Awaitable[None] | None] | None = None,
    ) -> None:
        self._session = session
        self._refresh_token = refresh_token
        self._on_refresh_token = on_refresh_token
        self._access_token: str | None = None
        self._expires_at = 0.0
        self._lock = asyncio.Lock()

    @property
    def refresh_token(self) -> str:
        return self._refresh_token

    async def _async_ensure_token(self, force: bool = False) -> str:
        async with self._lock:
            if not force and self._access_token and time.monotonic() < self._expires_at:
                return self._access_token
            tokens = await _token_request(
                self._session,
                {
                    "grant_type": "refresh_token",
                    "client_id": CLIENT_ID,
                    "refresh_token": self._refresh_token,
                },
            )
            self._access_token = tokens["access_token"]
            # Refresh 30 s before the token actually expires.
            self._expires_at = time.monotonic() + max(
                int(tokens.get("expires_in", 300)) - 30, 30
            )
            new_refresh = tokens.get("refresh_token")
            if new_refresh and new_refresh != self._refresh_token:
                # Keycloak may rotate refresh tokens; always keep the newest one.
                self._refresh_token = new_refresh
                if self._on_refresh_token:
                    result = self._on_refresh_token(new_refresh)
                    if asyncio.iscoroutine(result):
                        await result
            return self._access_token

    async def async_get(self, path: str) -> Any:
        """GET an API path (relative to the member API base) and return JSON.

        Error texts end up in logs and diagnostics. They name only the first path
        segment and the exception type, because the full path and the text of some
        aiohttp errors contain the user id.
        """
        endpoint = path.lstrip("/").split("/")[0]
        for attempt in (1, 2):
            token = await self._async_ensure_token(force=attempt == 2)
            try:
                async with self._session.get(
                    f"{API_BASE}/{path.lstrip('/')}",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "x-api-version": API_VERSION,
                        "Accept": "application/json",
                        "User-Agent": USER_AGENT,
                    },
                    timeout=TIMEOUT,
                ) as resp:
                    if resp.status == 401 and attempt == 1:
                        continue  # token revoked early, refresh once and retry
                    if resp.status == 401:
                        raise MilonAuthError("API rejected a fresh access token")
                    if resp.status != 200:
                        raise MilonError(f"GET {endpoint} returned HTTP {resp.status}")
                    return await resp.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                raise MilonError(f"GET {endpoint} failed: {type(err).__name__}") from err
        raise MilonError(f"GET {endpoint} failed")
