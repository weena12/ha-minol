"""Tests for the Minol config flow."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.minol.const import CONF_COMPARISON_AREA, DOMAIN
from custom_components.minol.errors import (
    MinolAuthError,
    MinolConnectionError,
    MinolParseError,
)
from custom_components.minol.models import Tenant

from .conftest import EMAIL, PASSWORD, USER_NUMBER

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
USER_INPUT = {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}


@pytest.fixture
def flow_client() -> Iterator[AsyncMock]:
    with patch("custom_components.minol.config_flow.MinolClient", autospec=True) as client_class:
        client_class.return_value.async_login.return_value = Tenant(USER_NUMBER, "000042")
        yield client_class.return_value


@pytest.fixture(autouse=True)
def skip_setup() -> Iterator[None]:
    with patch("custom_components.minol.async_setup_entry", return_value=True):
        yield


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_user_flow_creates_entry(hass: HomeAssistant, flow_client: AsyncMock) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == EMAIL
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == USER_NUMBER


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (MinolAuthError("nein"), "invalid_auth"),
        (MinolConnectionError("weg"), "cannot_connect"),
        (MinolParseError("kaputt"), "unknown"),
        (RuntimeError("unerwartet"), "unknown"),
    ],
)
async def test_user_flow_shows_error_and_recovers(
    hass: HomeAssistant, flow_client: AsyncMock, error: Exception, key: str
) -> None:
    flow_client.async_login.side_effect = error
    result = await _start(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}

    flow_client.async_login.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_aborts_for_known_account(
    hass: HomeAssistant, flow_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await _start(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_updates_password(
    hass: HomeAssistant, flow_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "neu"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_PASSWORD] == "neu"


async def test_reauth_shows_error_for_wrong_password(
    hass: HomeAssistant, flow_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    flow_client.async_login.side_effect = MinolAuthError("nein")
    result = await mock_config_entry.start_reauth_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "falsch"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_reauth_rejects_other_account(
    hass: HomeAssistant, flow_client: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    flow_client.async_login.return_value = Tenant("000000000999", "000001")
    result = await mock_config_entry.start_reauth_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: PASSWORD}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unique_id_mismatch"


def _entry(hass: HomeAssistant, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=USER_NUMBER, data=USER_INPUT, options=options or {}
    )
    entry.add_to_hass(hass)
    return entry


async def test_options_flow_sets_the_comparison_area(hass: HomeAssistant) -> None:
    entry = _entry(hass)

    form = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {CONF_COMPARISON_AREA: 95}
    )

    assert form["type"] is FlowResultType.FORM
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_COMPARISON_AREA: 95}


async def test_options_flow_clears_the_comparison_area(hass: HomeAssistant) -> None:
    entry = _entry(hass, {CONF_COMPARISON_AREA: 95.0})

    form = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(form["flow_id"], {})

    assert entry.options == {}
