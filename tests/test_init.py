"""Tests for setup, coordinator and the meter sensor."""

from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock, MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.minol.const import CONF_COMPARISON_AREA, DOMAIN
from custom_components.minol.errors import MinolAuthError, MinolConnectionError
from custom_components.minol.models import MeterReading, MinolData

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
ENTITY_ID = "sensor.heat_meter_wohnzimmer_meter_reading"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_setup_creates_meter_sensor(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    await _setup(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert float(state.state) == 1900.0
    assert state.attributes["reading_date"] == "2026-11-30"
    assert state.attributes["room"] == "Wohnzimmer"
    assert state.attributes["unit_of_measurement"] == "kWh"
    assert state.attributes["state_class"] == "total_increasing"
    assert state.attributes["device_class"] == "energy"
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "TEST0002"), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.serial_number == "TEST0002"
    assert device.manufacturer == "Minol"


async def test_auth_error_starts_reauth(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    mock_client.async_fetch.side_effect = MinolAuthError("abgelehnt")

    await _setup(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_connection_error_retries_setup(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    mock_client.async_fetch.side_effect = MinolConnectionError("weg")

    await _setup(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_new_meter_appears_after_update(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    minol_data: MinolData,
) -> None:
    await _setup(hass, mock_config_entry)
    extra = MeterReading("TEST0009", "Bad", 10.0, date(2026, 11, 30))
    mock_client.async_fetch.return_value = MinolData(
        meters=(*minol_data.meters, extra), months=minol_data.months
    )

    await _refresh(hass, mock_config_entry)

    state = hass.states.get("sensor.heat_meter_bad_meter_reading")
    assert state is not None
    assert float(state.state) == 10.0


async def test_meter_unavailable_when_portal_drops_it(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
    minol_data: MinolData,
) -> None:
    await _setup(hass, mock_config_entry)
    mock_client.async_fetch.return_value = MinolData(meters=(), months=minol_data.months)

    await _refresh(hass, mock_config_entry)

    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE


async def test_unload_entry(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    await _setup(hass, mock_config_entry)

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)

    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_failed_update_keeps_last_reading(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    await _setup(hass, mock_config_entry)
    mock_client.async_fetch.side_effect = MinolConnectionError("weg")

    await _refresh(hass, mock_config_entry)

    assert float(hass.states.get(ENTITY_ID).state) == 1900.0


async def test_auth_error_after_setup_starts_reauth(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    await _setup(hass, mock_config_entry)
    mock_client.async_fetch.side_effect = MinolAuthError("abgelehnt")

    await _refresh(hass, mock_config_entry)

    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_setup_passes_the_comparison_area(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client_class: MagicMock
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=mock_config_entry.unique_id,
        data=dict(mock_config_entry.data),
        options={CONF_COMPARISON_AREA: 95.0},
    )

    await _setup(hass, entry)

    assert mock_client_class.call_args.kwargs["comparison_area"] == 95.0


async def test_setup_without_comparison_area_uses_the_portal_area(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client_class: MagicMock
) -> None:
    await _setup(hass, mock_config_entry)

    assert mock_client_class.call_args.kwargs["comparison_area"] is None


async def test_saving_the_options_reloads_with_the_new_area(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client_class: MagicMock
) -> None:
    await _setup(hass, mock_config_entry)

    form = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    await hass.config_entries.options.async_configure(form["flow_id"], {CONF_COMPARISON_AREA: 95})
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_client_class.call_args.kwargs["comparison_area"] == 95
