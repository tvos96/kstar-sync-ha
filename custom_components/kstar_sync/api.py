"""Small async client for the KSTAR Sync portal (sync.ksdatacloud.com).

Unofficial: it makes the same requests as the portal's own web page.
"""
from __future__ import annotations

import base64
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

BASE = "https://sync.ksdatacloud.com/api"
# Public client id/secret that the portal's login page itself sends.
_CLIENT = base64.b64encode(b"kstar:kstarSecret").decode()


class KstarAuthError(Exception):
    """Login failed or the token is no longer accepted."""


class KstarApiError(Exception):
    """Any other API or connection problem."""


class KstarApi:
    def __init__(self, session: aiohttp.ClientSession, username: str, password: str) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._token: str | None = None
        self.station_id: str | None = None
        self.collect_id: str | None = None
        self.time_zone = "Europe/Amsterdam"

    async def _request(self, path: str, body: Any = None, basic: bool = False) -> Any:
        headers = {"Accept": "application/json", "Accept-Language": "en"}
        if basic:
            headers["Authorization"] = "Basic " + _CLIENT
        elif self._token:
            headers["Authorization"] = "Bearer " + self._token
        try:
            async with self._session.request(
                "POST" if body is not None else "GET",
                BASE + path,
                json=body,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=25),
            ) as resp:
                if resp.status == 401:
                    raise KstarAuthError("HTTP 401")
                if resp.status >= 400:
                    raise KstarApiError(f"HTTP {resp.status} {path.split('?')[0]}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise KstarApiError(str(err)) from err
        code = (data or {}).get("code")
        if code == 401:
            raise KstarAuthError("code 401")
        if code != 200:
            msg = (data or {}).get("msg")
            if basic:
                raise KstarAuthError(f"code {code} {msg}")
            raise KstarApiError(f"code {code} {msg} {path.split('?')[0]}")
        return data.get("data")

    async def login(self) -> None:
        token = await self._request(
            "/oauth/auth/login", {"username": self._username, "password": self._password}, basic=True
        )
        if isinstance(token, dict):
            token = token.get("access_token") or token.get("accessToken")
        if not token:
            raise KstarAuthError("no token")
        self._token = token

    async def _get(self, path: str, body: Any = None) -> Any:
        if not self._token:
            await self.login()
        try:
            return await self._request(path, body)
        except KstarAuthError:
            await self.login()
            return await self._request(path, body)

    async def discover(self) -> dict[str, Any]:
        """Find the first residential station and its collector (device) id."""
        stations = await self._get("/web/station/list/page/v2", {"current": 1, "size": 100})
        lst = (stations or {}).get("list") or []
        if not lst:
            raise KstarApiError("no station")
        self.station_id = str(lst[0]["stationId"])
        info = await self._get(f"/web/station/manager/getinfo?stationId={self.station_id}")
        collect = (info or {}).get("collectList") or []
        if not collect:
            raise KstarApiError("no collector")
        self.collect_id = str(collect[0])
        self.time_zone = info.get("timeZone") or "Europe/Amsterdam"
        return info

    def _stime(self) -> str:
        try:
            now = datetime.now(ZoneInfo(self.time_zone))
        except Exception:  # unknown zone name
            now = datetime.now()
        return now.strftime("%Y-%m-%d+%H:%M:%S")

    async def logic(self) -> dict[str, Any]:
        return await self._get(
            f"/residential/device/detail/logic?collectId={self.collect_id}&refreshFlag=false"
        ) or {}

    async def navigation(self) -> dict[str, Any]:
        return await self._get(f"/residential/device/detail/navigation/data?collectId={self.collect_id}") or {}

    async def version(self) -> dict[str, Any]:
        return await self._get(
            f"/residential/device/detail/overview/version?deviceId={self.collect_id}&stime={self._stime()}"
        ) or {}

    async def realdata(self) -> dict[str, float]:
        """Energy counters (kWh), flattened: {"PV Daily Generation": 1.2, ...}."""
        raw = await self._get(
            f"/residential/device/detail/overview/realdata/v2?deviceId={self.collect_id}&stime={self._stime()}"
        ) or []
        out: dict[str, float] = {}
        for cat in raw if isinstance(raw, list) else []:
            for row in (cat or {}).get("data") or []:
                for key, val in (row or {}).items():
                    try:
                        out[key] = float(val)
                    except (TypeError, ValueError):
                        continue
        return out
