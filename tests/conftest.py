"""Shared fixtures for the Minol tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.minol.const import DOMAIN
from custom_components.minol.models import (
    MinolData,
    Tenant,
    parse_house_months,
    parse_meters,
    parse_months,
)

FIXTURES = Path(__file__).parent / "fixtures"
EMAIL = "test@example.com"
PASSWORD = "geheim"
USER_NUMBER = "000000000001"


def load_fixture(name: str) -> Any:
    """Load a synthetic portal response from the fixtures folder."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def window_payload() -> Any:
    """Return a readData response covering several months."""
    return load_fixture("read_data_window.json")


@pytest.fixture
def month_payload() -> Any:
    """Return a readData response for a single month."""
    return load_fixture("read_data_month.json")


@pytest.fixture
def tenants_payload() -> Any:
    """Return a getUserTenants response."""
    return load_fixture("tenants.json")


@pytest.fixture
def minol_data(window_payload: Any, month_payload: Any) -> MinolData:
    """Return what one update delivers for the synthetic account."""
    return MinolData(
        meters=parse_meters(month_payload, date(2026, 11, 1)),
        months=parse_months(window_payload),
        house_months=parse_house_months(window_payload),
    )


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry for the synthetic account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=EMAIL,
        unique_id=USER_NUMBER,
        data={CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD},
    )


@pytest.fixture
def mock_client_class(minol_data: MinolData) -> Iterator[MagicMock]:
    """Replace the portal client class used by the integration setup."""
    with patch("custom_components.minol.MinolClient", autospec=True) as client_class:
        client = client_class.return_value
        client.async_fetch.return_value = minol_data
        client.async_login.return_value = Tenant(USER_NUMBER, "000042")
        yield client_class


@pytest.fixture
def mock_client(mock_client_class: MagicMock) -> AsyncMock:
    """Return the portal client instance the integration setup creates."""
    return mock_client_class.return_value
