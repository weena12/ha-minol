"""Tests for the long-term statistics import."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from homeassistant.components.recorder import Recorder, get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.minol.models import MinolData, MonthlyConsumption
from custom_components.minol.statistics import async_import_statistics

from .conftest import USER_NUMBER

STATISTIC_ID = "minol:heizung_test"


@pytest.fixture(autouse=True)
def _recorder_first(recorder_mock: Recorder, enable_custom_integrations: None) -> None:
    """The recorder must start before hass, so it is requested ahead of the integrations."""


async def _rows(hass: HomeAssistant, statistic_id: str = STATISTIC_ID) -> list[dict]:
    result = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2020, 1, 1, tzinfo=UTC),
        None,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )
    return result.get(statistic_id, [])


async def test_months_are_imported_with_running_sum(
    hass: HomeAssistant, minol_data: MinolData
) -> None:
    await async_import_statistics(hass, STATISTIC_ID, "Minol Heizung", minol_data.months)
    await async_wait_recording_done(hass)

    rows = await _rows(hass)

    assert [row["state"] for row in rows] == [800, 1000, 1000, 150, 500, 1400]
    assert [row["sum"] for row in rows] == [800, 1800, 2800, 2950, 3450, 4850]


async def test_shorter_window_continues_stored_sum(
    hass: HomeAssistant, minol_data: MinolData
) -> None:
    await async_import_statistics(hass, STATISTIC_ID, "Minol Heizung", minol_data.months)
    await async_wait_recording_done(hass)
    *older, last = minol_data.months[2:]
    revised = (*older, MonthlyConsumption(last.month, 1500.0, True))

    await async_import_statistics(hass, STATISTIC_ID, "Minol Heizung", revised)
    await async_wait_recording_done(hass)

    assert [row["sum"] for row in await _rows(hass)] == [800, 1800, 2800, 2950, 3450, 4950]


async def test_nothing_to_import(hass: HomeAssistant) -> None:
    await async_import_statistics(hass, STATISTIC_ID, "Minol Heizung", ())
    await async_wait_recording_done(hass)

    assert await _rows(hass) == []


async def test_update_imports_statistics(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    rows = await _rows(hass, f"minol:heizung_{USER_NUMBER}")
    house_rows = await _rows(hass, f"minol:heizung_{USER_NUMBER}_haus")

    assert len(rows) == 6
    assert [row["state"] for row in house_rows] == [500, 600]
    assert [row["sum"] for row in house_rows] == [500, 1100]


async def test_half_hour_time_zone_starts_on_full_hours(
    hass: HomeAssistant, minol_data: MinolData
) -> None:
    await hass.config.async_set_time_zone("Asia/Kolkata")

    await async_import_statistics(hass, STATISTIC_ID, "Minol Heizung", minol_data.months)
    await async_wait_recording_done(hass)

    rows = await _rows(hass)
    assert len(rows) == 6
    first = datetime.fromtimestamp(rows[0]["start"], UTC)
    assert (first.minute, first.astimezone(dt_util.get_default_time_zone()).day) == (0, 1)


async def test_statistics_failure_keeps_sensor_working(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    mock_config_entry.add_to_hass(hass)
    with patch(
        "custom_components.minol.coordinator.async_import_statistics",
        side_effect=ValueError("kaputt"),
    ):
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_house_statistics_failure_keeps_heating_statistics(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: AsyncMock,
) -> None:
    real_import = async_import_statistics

    async def _fail_for_house(hass_, statistic_id, name, months):
        if statistic_id.endswith("_haus"):
            raise ValueError("kaputt")
        await real_import(hass_, statistic_id, name, months)

    mock_config_entry.add_to_hass(hass)
    with patch(
        "custom_components.minol.coordinator.async_import_statistics",
        side_effect=_fail_for_house,
    ):
        await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    assert len(await _rows(hass, f"minol:heizung_{USER_NUMBER}")) == 6
    assert await _rows(hass, f"minol:heizung_{USER_NUMBER}_haus") == []
