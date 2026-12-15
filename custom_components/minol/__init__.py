"""The Minol eMonitoring integration."""

from __future__ import annotations

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant

from .api import MinolClient
from .const import CONF_COMPARISON_AREA
from .coordinator import MinolConfigEntry, MinolCoordinator
from .session import async_create_minol_session

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MinolConfigEntry) -> bool:
    """Set up Minol from a config entry."""
    session = async_create_minol_session(hass)
    client = MinolClient(
        session,
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
        comparison_area=entry.options.get(CONF_COMPARISON_AREA),
    )
    coordinator = MinolCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MinolConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
