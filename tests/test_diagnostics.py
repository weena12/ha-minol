"""Tests for the diagnostics download."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.minol.errors import MinolConnectionError

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
REDACTED = "**REDACTED**"


async def test_diagnostics_hide_personal_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_config_entry)

    assert result["entry"] == {"email": REDACTED, "password": REDACTED}
    assert result["options"] == {}
    assert result["state"] == "loaded"
    assert result["meters"] == [
        {
            "serial": REDACTED,
            "room": "Wohnzimmer",
            "reading_kwh": 1900.0,
            "reading_date": "2026-11-30",
        }
    ]
    assert len(result["months"]) == 6
    assert result["months"][0] == {"month": "2025-11-01", "kwh": 800.0, "measured": True}
    assert result["house_months"] == [
        {"month": "2025-11-01", "kwh": 500.0},
        {"month": "2026-11-01", "kwh": 600.0},
    ]


async def test_diagnostics_while_entry_is_not_loaded(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    """A download before the first successful update must not fail."""
    mock_client.async_fetch.side_effect = MinolConnectionError("Portal nicht erreichbar")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_config_entry)

    assert result == {
        "entry": {"email": REDACTED, "password": REDACTED},
        "options": {},
        "state": ConfigEntryState.SETUP_RETRY.value,
    }
