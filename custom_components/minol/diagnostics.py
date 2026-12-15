"""Diagnostics for the Minol integration (personal data redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .coordinator import MinolConfigEntry

TO_REDACT = {CONF_EMAIL, CONF_PASSWORD, "serial"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MinolConfigEntry
) -> dict[str, Any]:
    """Return what the last update delivered."""
    coordinator = entry.runtime_data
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
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "meters": async_redact_data(meters, TO_REDACT),
        "months": months,
        "house_months": house_months,
    }
