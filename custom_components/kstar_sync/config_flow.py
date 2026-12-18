from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import KstarApi, KstarApiError, KstarAuthError
from .const import CONF_PASSWORD, CONF_USERNAME, DOMAIN

SCHEMA = vol.Schema({vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): str})


class KstarConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _check(self, data: dict[str, Any]) -> tuple[str | None, str | None]:
        api = KstarApi(async_get_clientsession(self.hass), data[CONF_USERNAME], data[CONF_PASSWORD])
        try:
            await api.login()
            await api.discover()
        except KstarAuthError:
            return None, "invalid_auth"
        except KstarApiError:
            return None, "cannot_connect"
        return api.station_id, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            station_id, error = await self._check(user_input)
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(station_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="KSTAR thuisbatterij", data=user_input)
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            station_id, error = await self._check(user_input)
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(station_id)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(self._get_reauth_entry(), data=user_input)
        return self.async_show_form(step_id="reauth_confirm", data_schema=SCHEMA, errors=errors)
