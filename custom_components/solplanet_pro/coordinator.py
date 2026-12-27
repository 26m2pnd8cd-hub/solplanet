"""Data update coordinator for Solplanet Pro Cloud."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SolplanetApiError, SolplanetAuthError, SolplanetProApi
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .parser import build_dataset

_LOGGER = logging.getLogger(__name__)


class SolplanetProCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the Solplanet Pro cloud and expose a parsed dataset."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: SolplanetProApi,
        scan_interval: int = DEFAULT_SCAN_INTERVAL,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
            config_entry=entry,
        )
        self.api = api
        self.entry = entry

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            overview = await self.api.get_plant_overview()
            devices = await self.api.get_device_list()
            sns: list[str] = []
            for logger in devices:
                for inv in (logger or {}).get("inverters") or []:
                    if inv.get("isn") and inv["isn"] not in sns:
                        sns.append(inv["isn"])
            if not sns and self.data:
                sns = list(self.data.get("inverters", {}))
            last_ts = await self.api.get_last_ts_data(sns) if sns else []
        except SolplanetAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SolplanetApiError as err:
            raise UpdateFailed(str(err)) from err
        return build_dataset(overview, devices, last_ts)
