"""Config flow for Solplanet Pro Cloud."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolplanetApiError, SolplanetAuthError, SolplanetProApi
from .const import (
    CONF_APP_KEY,
    CONF_APP_SECRET,
    CONF_PLANT_API_KEY,
    CONF_PLANT_NAME,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    DEFAULT_PLANT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL_SELECTOR = vol.All(
    vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
)


def _unique_id(plant_api_key: str) -> str:
    """Derive a non-reversible unique id from the plant API key."""
    return hashlib.sha256(plant_api_key.strip().encode("utf-8")).hexdigest()[:16]


class SolplanetProConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the UI configuration."""

    VERSION = 1

    async def _validate(self, data: dict[str, Any]) -> tuple[str | None, str | None]:
        """Return (error_key, hub_serial)."""
        api = SolplanetProApi(
            async_get_clientsession(self.hass),
            data[CONF_APP_KEY],
            data[CONF_APP_SECRET],
            data[CONF_TOKEN],
            data[CONF_PLANT_API_KEY],
        )
        try:
            devices = await api.validate()
        except SolplanetAuthError:
            return "invalid_auth", None
        except SolplanetApiError as err:
            _LOGGER.debug("Solplanet validation failed: %s", err)
            return "cannot_connect", None
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error validating Solplanet credentials")
            return "unknown", None
        hub = None
        for logger in devices:
            if isinstance(logger, dict) and logger.get("psn"):
                hub = logger["psn"]
                break
        return None, hub

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = {k: (v.strip() if isinstance(v, str) else v) for k, v in user_input.items()}
            error, hub = await self._validate(cleaned)
            if error:
                errors["base"] = error
            else:
                await self.async_set_unique_id(hub or _unique_id(cleaned[CONF_PLANT_API_KEY]))
                self._abort_if_unique_id_configured()
                title = cleaned.get(CONF_PLANT_NAME) or DEFAULT_PLANT_NAME
                return self.async_create_entry(title=f"Solplanet {title}", data=cleaned)

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_APP_KEY, default=defaults.get(CONF_APP_KEY, "")): str,
                vol.Required(CONF_APP_SECRET, default=defaults.get(CONF_APP_SECRET, "")): str,
                vol.Required(CONF_TOKEN, default=defaults.get(CONF_TOKEN, "")): str,
                vol.Required(
                    CONF_PLANT_API_KEY, default=defaults.get(CONF_PLANT_API_KEY, "")
                ): str,
                vol.Optional(
                    CONF_PLANT_NAME, default=defaults.get(CONF_PLANT_NAME, DEFAULT_PLANT_NAME)
                ): str,
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): SCAN_INTERVAL_SELECTOR,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            new_data = {**entry.data, **{k: v.strip() for k, v in user_input.items()}}
            error, _hub = await self._validate(new_data)
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(entry, data=new_data)
        schema = vol.Schema(
            {
                vol.Required(CONF_APP_KEY, default=entry.data.get(CONF_APP_KEY, "")): str,
                vol.Required(CONF_APP_SECRET, default=entry.data.get(CONF_APP_SECRET, "")): str,
                vol.Required(CONF_TOKEN, default=entry.data.get(CONF_TOKEN, "")): str,
                vol.Required(
                    CONF_PLANT_API_KEY, default=entry.data.get(CONF_PLANT_API_KEY, "")
                ): str,
            }
        )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SolplanetProOptionsFlow()


class SolplanetProOptionsFlow(OptionsFlow):
    """Options: scan interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        schema = vol.Schema(
            {
                vol.Optional(CONF_SCAN_INTERVAL, default=int(current)): SCAN_INTERVAL_SELECTOR,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
