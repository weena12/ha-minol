"""Update coordinator for the Minol integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import MinolClient
from .const import DOMAIN, HOUSE_STATISTIC_NAME, STATISTIC_NAME, UPDATE_INTERVAL
from .errors import MinolAuthError, MinolError
from .models import MinolData
from .statistics import async_import_statistics

_LOGGER = logging.getLogger(__name__)

type MinolConfigEntry = ConfigEntry[MinolCoordinator]


class MinolCoordinator(DataUpdateCoordinator[MinolData]):
    """Fetches the portal data twice a day and keeps the statistics in sync."""

    config_entry: MinolConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MinolConfigEntry, client: MinolClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self.statistic_id = f"{DOMAIN}:heizung_{entry.unique_id}"
        self.house_statistic_id = f"{self.statistic_id}_haus"

    async def _async_update_data(self) -> MinolData:
        try:
            data = await self.client.async_fetch(dt_util.now().date())
        except MinolAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except MinolError as err:
            raise UpdateFailed(str(err)) from err
        if "recorder" in self.hass.config.components:
            await self._async_import_statistics(data)
        return data

    async def _async_import_statistics(self, data: MinolData) -> None:
        """Keep the sensor and the other statistic working if the recorder refuses one."""
        imports = (
            (self.statistic_id, STATISTIC_NAME, data.months),
            (self.house_statistic_id, HOUSE_STATISTIC_NAME, data.house_months),
        )
        for statistic_id, name, months in imports:
            try:
                await async_import_statistics(self.hass, statistic_id, name, months)
            except Exception:
                _LOGGER.exception("Could not import the Minol statistics %s", statistic_id)
