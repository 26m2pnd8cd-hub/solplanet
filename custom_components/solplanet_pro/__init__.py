"""The Solplanet Pro Cloud integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolplanetProApi
from .const import (
    CONF_APP_KEY,
    CONF_APP_SECRET,
    CONF_PLANT_API_KEY,
    CONF_PROCLOUD_EMAIL,
    CONF_PROCLOUD_PASSWORD,
    CONF_PROCLOUD_PLANT_ID,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import SolplanetProCoordinator
from .procloud import ProCloudPortalClient

PLATFORMS: list[Platform] = [Platform.SENSOR]


def get_entry_value(entry: ConfigEntry, key: str, default: Any = None) -> Any:
    """Read a setting from entry.options, falling back to entry.data."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


def procloud_settings(entry: ConfigEntry) -> tuple[str, str, str] | None:
    """Return (email, password, plant_id) if the optional portal meter is configured."""
    email = str(get_entry_value(entry, CONF_PROCLOUD_EMAIL, "") or "").strip()
    password = str(get_entry_value(entry, CONF_PROCLOUD_PASSWORD, "") or "")
    plant_id = str(get_entry_value(entry, CONF_PROCLOUD_PLANT_ID, "") or "").strip()
    if email and password and plant_id:
        return email, password, plant_id
    return None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Solplanet Pro Cloud from a config entry."""
    session = async_get_clientsession(hass)
    api = SolplanetProApi(
        session,
        entry.data[CONF_APP_KEY],
        entry.data[CONF_APP_SECRET],
        entry.data[CONF_TOKEN],
        entry.data[CONF_PLANT_API_KEY],
    )
    scan_interval = int(
        get_entry_value(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    procloud = None
    if settings := procloud_settings(entry):
        procloud = ProCloudPortalClient(session, *settings)
    coordinator = SolplanetProCoordinator(hass, entry, api, scan_interval, procloud)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
