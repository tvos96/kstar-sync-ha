from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import KstarApi, KstarApiError, KstarAuthError
from .const import DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class KstarCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: KstarApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.api = api
        self.model: str | None = None

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            if not self.api.collect_id:
                await self.api.discover()
            logic = await self.api.logic()
            version = await self.api.version()
            try:
                energy = await self.api.realdata()
            except KstarApiError as err:  # counters are a bonus; keep live data going
                _LOGGER.debug("realdata failed: %s", err)
                energy = (self.data or {}).get("energy", {})
        except KstarAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except KstarApiError as err:
            raise UpdateFailed(str(err)) from err
        self.model = version.get("Inverter Model") or self.model
        return {"logic": logic, "version": version, "energy": energy}
