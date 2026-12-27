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
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import SolplanetApiError, SolplanetAuthError, SolplanetProApi
from .procloud import (
    ProCloudAuthError,
    ProCloudError,
    ProCloudNoMeterError,
    ProCloudPortalClient,
)
from .const import (
    CONF_APP_KEY,
    CONF_APP_SECRET,
    CONF_PLANT_API_KEY,
    CONF_PLANT_NAME,
    CONF_PROCLOUD_EMAIL,
    CONF_PROCLOUD_PASSWORD,
    CONF_PROCLOUD_PLANT_ID,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    PROCLOUD_CONF_KEYS,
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


PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _procloud_fields(defaults: dict[str, Any]) -> dict[Any, Any]:
    """Optional ProCloud portal fields (smart meter)."""
    return {
        vol.Optional(
            CONF_PROCLOUD_EMAIL,
            description={"suggested_value": defaults.get(CONF_PROCLOUD_EMAIL) or ""},
        ): str,
        vol.Optional(
            CONF_PROCLOUD_PASSWORD,
            description={"suggested_value": defaults.get(CONF_PROCLOUD_PASSWORD) or ""},
        ): PASSWORD_SELECTOR,
        vol.Optional(
            CONF_PROCLOUD_PLANT_ID,
            description={"suggested_value": defaults.get(CONF_PROCLOUD_PLANT_ID) or ""},
        ): str,
    }


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}


def _procloud_state(values: dict[str, Any]) -> str:
    """'none' (all empty), 'partial' or 'full'."""
    filled = [bool(str(values.get(k) or "").strip()) for k in PROCLOUD_CONF_KEYS]
    if all(filled):
        return "full"
    if any(filled):
        return "partial"
    return "none"


async def _validate_procloud(hass, values: dict[str, Any]) -> str | None:
    """Validate optional portal settings; return an error key or None."""
    state = _procloud_state(values)
    if state == "none":
        return None
    if state == "partial":
        return "procloud_incomplete"
    client = ProCloudPortalClient(
        async_get_clientsession(hass),
        str(values[CONF_PROCLOUD_EMAIL]),
        str(values[CONF_PROCLOUD_PASSWORD]),
        str(values[CONF_PROCLOUD_PLANT_ID]),
    )
    try:
        await client.async_validate()
    except ProCloudAuthError:
        return "procloud_invalid_auth"
    except ProCloudNoMeterError:
        return "procloud_no_meters"
    except ProCloudError as err:
        _LOGGER.debug("ProCloud portal validation failed: %s", err)
        return "procloud_cannot_connect"
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unexpected error validating ProCloud portal credentials")
        return "unknown"
    return None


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
            cleaned = _clean(user_input)
            error, hub = await self._validate(cleaned)
            if not error:
                error = await _validate_procloud(self.hass, cleaned)
            if error:
                errors["base"] = error
            else:
                if _procloud_state(cleaned) == "none":
                    for key in PROCLOUD_CONF_KEYS:
                        cleaned.pop(key, None)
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
                **_procloud_fields(defaults),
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
    """Options: scan interval and optional ProCloud portal smart meter."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self.config_entry

        def current(key: str, default: Any = None) -> Any:
            if key in entry.options:
                return entry.options[key]
            return entry.data.get(key, default)

        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            # An empty password field keeps the previously saved password.
            if not cleaned.get(CONF_PROCLOUD_PASSWORD) and (
                cleaned.get(CONF_PROCLOUD_EMAIL) or cleaned.get(CONF_PROCLOUD_PLANT_ID)
            ):
                cleaned[CONF_PROCLOUD_PASSWORD] = current(CONF_PROCLOUD_PASSWORD, "") or ""
            error = await _validate_procloud(self.hass, cleaned)
            if error:
                errors["base"] = error
            else:
                new_options = dict(entry.options)
                new_options[CONF_SCAN_INTERVAL] = int(
                    cleaned.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                )
                if _procloud_state(cleaned) == "full":
                    for key in PROCLOUD_CONF_KEYS:
                        new_options[key] = cleaned[key]
                else:
                    # Explicitly cleared: store empty values so entry.data is not reused.
                    for key in PROCLOUD_CONF_KEYS:
                        new_options[key] = ""
                return self.async_create_entry(title="", data=new_options)

        defaults = user_input if user_input is not None else {
            CONF_PROCLOUD_EMAIL: current(CONF_PROCLOUD_EMAIL, ""),
            CONF_PROCLOUD_PLANT_ID: current(CONF_PROCLOUD_PLANT_ID, ""),
        }
        interval = current(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=int((user_input or {}).get(CONF_SCAN_INTERVAL, interval)),
                ): SCAN_INTERVAL_SELECTOR,
                vol.Optional(
                    CONF_PROCLOUD_EMAIL,
                    description={"suggested_value": defaults.get(CONF_PROCLOUD_EMAIL) or ""},
                ): str,
                vol.Optional(CONF_PROCLOUD_PASSWORD): PASSWORD_SELECTOR,
                vol.Optional(
                    CONF_PROCLOUD_PLANT_ID,
                    description={"suggested_value": defaults.get(CONF_PROCLOUD_PLANT_ID) or ""},
                ): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
