"""Diagnostics for the Minol integration (personal data redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .coordinator import MinolConfigEntry, MinolCoordinator

TO_REDACT = {CONF_EMAIL, CONF_PASSWORD, "serial"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MinolConfigEntry
) -> dict[str, Any]:
    """Return what the last update delivered."""
    base: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "state": entry.state.value,
    }
    # runtime_data only exists once the first refresh succeeded, so a download
    # during setup or while setup is retried has no portal data to show.
    coordinator: MinolCoordinator | None = getattr(entry, "runtime_data", None)
    if coordinator is None:
        return base
    data = coordinator.data
    meters = [
        {
            "serial": meter.serial,
            "room": meter.room,
            "reading_kwh": meter.reading_kwh,
            "reading_date": meter.reading_date.isoformat(),
        }
        for meter in data.meters
    ]
    months = [
        {"month": month.month.isoformat(), "kwh": month.kwh, "measured": month.measured}
        for month in data.months
    ]
    house_months = [
        {"month": month.month.isoformat(), "kwh": month.kwh} for month in data.house_months
    ]
    return {
        **base,
        "last_update_success": coordinator.last_update_success,
        "meters": async_redact_data(meters, TO_REDACT),
        "months": months,
        "house_months": house_months,
    }
