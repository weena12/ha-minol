"""Tests for the portal client against a local fake of the portal and B2C."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date

import aiohttp
from aiohttp.test_utils import TestServer
import pytest

from custom_components.minol.api import MinolClient
from custom_components.minol.errors import (
    MinolAuthError,
    MinolConnectionError,
    MinolParseError,
)
from custom_components.minol.models import MeterReading

from .fake_portal import EMAIL, PASSWORD, FakePortal

TODAY = date(2026, 12, 14)
PortalFactory = Callable[..., Awaitable[FakePortal]]

# The fake portal is a real local HTTP server; HA's test plugin blocks sockets otherwise.
pytestmark = pytest.mark.usefixtures("socket_enabled")


@pytest.fixture
async def make_portal() -> AsyncIterator[PortalFactory]:
    servers: list[TestServer] = []

    async def _make(**options: object) -> FakePortal:
        fake = FakePortal(**options)  # type: ignore[arg-type]
        server = TestServer(fake.app(), host="127.0.0.1")
        await server.start_server()
        fake.base = str(server.make_url("")).rstrip("/")
        servers.append(server)
        return fake

    yield _make
    for server in servers:
        await server.close()


@pytest.fixture
async def session() -> AsyncIterator[aiohttp.ClientSession]:
    jar = aiohttp.CookieJar(unsafe=True, quote_cookie=False)
    async with aiohttp.ClientSession(cookie_jar=jar) as client_session:
        yield client_session


class FakeClock:
    """Monotonic clock the tests can move forward."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _client(
    session: aiohttp.ClientSession,
    portal: FakePortal,
    password: str = PASSWORD,
    clock: FakeClock | None = None,
    comparison_area: float | None = None,
) -> MinolClient:
    return MinolClient(
        session,
        EMAIL,
        password,
        portal_base=portal.base,
        b2c_base=portal.base,
        clock=clock or FakeClock(),
        comparison_area=comparison_area,
    )


async def test_fetch_logs_in_and_returns_readings(make_portal, session) -> None:
    portal = await make_portal()

    data = await _client(session, portal).async_fetch(TODAY)

    assert portal.logins == 1
    assert data.meters == (
        MeterReading(
            serial="TEST0002",
            room="Wohnzimmer",
            reading_kwh=1900.0,
            reading_date=date(2026, 11, 30),
        ),
    )
    assert len(data.months) == 6
    assert [(m.month, m.kwh) for m in data.house_months] == [
        (date(2025, 11, 1), 500.0),
        (date(2026, 11, 1), 600.0),
    ]
    window, month = portal.read_bodies
    assert window["refObject"] == "UPPER_LEVEL"
    assert month["refObject"] == "NOREF"
    assert (window["timelineStart"], window["timelineEnd"]) == ("202401", "202612")
    assert (month["timelineStart"], month["timelineEnd"]) == ("202611", "202611")
    assert window["userNum"] == "000000000001"
    assert window["consType"] == "HZKWH"
    assert window["timelineStartTxt"] == "01.2024"


async def test_login_returns_tenant(make_portal, session) -> None:
    portal = await make_portal()

    tenant = await _client(session, portal).async_login()

    assert tenant.user_number == "000000000001"
    assert tenant.unit_number == "000042"


async def test_wrong_password_raises_auth_error(make_portal, session) -> None:
    portal = await make_portal()

    with pytest.raises(MinolAuthError, match="Falsches Passwort"):
        await _client(session, portal, password="falsch").async_login()
    assert portal.logins == 0


async def test_login_with_logon_identifier_field(make_portal, session) -> None:
    portal = await make_portal(username_field="logonIdentifier")

    await _client(session, portal).async_login()

    assert portal.logins == 1


async def test_active_b2c_session_skips_credentials(make_portal, session) -> None:
    portal = await make_portal(sso_active=True)

    tenant = await _client(session, portal).async_login()

    assert portal.logins == 0
    assert tenant.user_number == "000000000001"


async def test_expired_session_triggers_one_new_login(make_portal, session) -> None:
    portal = await make_portal()
    client = _client(session, portal)
    await client.async_fetch(TODAY)

    portal.expire_sessions()
    data = await client.async_fetch(TODAY)

    assert portal.logins == 2
    assert portal.rejected == 1
    assert data.meters


async def test_missing_ticket_raises_parse_error(make_portal, session) -> None:
    portal = await make_portal(issue_ticket=False)

    with pytest.raises(MinolParseError, match="Anmelde-Ticket"):
        await _client(session, portal).async_login()


async def test_missing_saml_redirect_raises_parse_error(make_portal, session) -> None:
    portal = await make_portal(saml_location=None)

    with pytest.raises(MinolParseError, match="Weiterleitung"):
        await _client(session, portal).async_login()


async def test_form_chain_refuses_foreign_host(make_portal, session) -> None:
    portal = await make_portal(acs_action="https://fremd.example/abgreifen")

    with pytest.raises(MinolParseError, match="fremden Server"):
        await _client(session, portal).async_login()


async def test_server_error_raises_connection_error(make_portal, session) -> None:
    portal = await make_portal()
    client = _client(session, portal)
    await client.async_login()
    portal.rest_status = 500

    with pytest.raises(MinolConnectionError):
        await client.async_fetch(TODAY)


async def test_unreachable_portal_raises_connection_error(session) -> None:
    client = MinolClient(
        session, EMAIL, PASSWORD, portal_base="http://127.0.0.1:9", b2c_base="http://127.0.0.1:9"
    )

    with pytest.raises(MinolConnectionError):
        await client.async_login()


async def test_no_measured_month_means_no_meters(make_portal, session) -> None:
    portal = await make_portal(window_fixture="read_data_estimates_only.json")

    data = await _client(session, portal).async_fetch(TODAY)

    assert data.meters == ()
    assert data.house_months == ()
    assert len(portal.read_bodies) == 1


async def test_old_session_is_renewed_before_fetching(make_portal, session) -> None:
    portal = await make_portal()
    clock = FakeClock()
    client = _client(session, portal, clock=clock)
    await client.async_fetch(TODAY)

    clock.now += 7 * 3600
    await client.async_fetch(TODAY)

    assert portal.logins == 2
    assert portal.rejected == 0


async def test_portal_that_keeps_rejecting_the_ticket(make_portal, session) -> None:
    portal = await make_portal(read_data_denied=True)

    with pytest.raises(MinolConnectionError, match="sofort"):
        await _client(session, portal).async_fetch(TODAY)
    assert portal.logins == 2


async def test_b2c_outage_is_a_connection_error(make_portal, session) -> None:
    portal = await make_portal(b2c_down=True)

    with pytest.raises(MinolConnectionError):
        await _client(session, portal).async_login()


async def test_saml_redirect_to_foreign_host_is_refused(make_portal, session) -> None:
    portal = await make_portal(saml_location="https://fremd.example/login")

    with pytest.raises(MinolParseError, match="fremden Server"):
        await _client(session, portal).async_login()
    assert portal.logins == 0


async def test_redirect_after_credentials_is_refused(make_portal, session) -> None:
    portal = await make_portal(self_asserted_redirect="https://fremd.example/abgreifen")

    with pytest.raises(MinolParseError, match="weitergeleitet"):
        await _client(session, portal).async_login()


async def test_oversized_response_is_refused(make_portal, session) -> None:
    portal = await make_portal(entry_padding=3 * 1024 * 1024)

    with pytest.raises(MinolParseError, match="groß"):
        await _client(session, portal).async_login()


async def test_unreadable_json_raises_parse_error(make_portal, session) -> None:
    portal = await make_portal(tenants_body="{kaputt")

    with pytest.raises(MinolParseError, match="unlesbar"):
        await _client(session, portal).async_login()


async def test_refused_house_average_falls_back_to_heating_only(make_portal, session) -> None:
    portal = await make_portal(house_average_status=500)

    data = await _client(session, portal).async_fetch(TODAY)

    assert len(data.months) == 6
    assert len(data.meters) == 1
    assert data.house_months == ()
    assert [body["refObject"] for body in portal.read_bodies] == ["UPPER_LEVEL", "NOREF", "NOREF"]


async def test_comparison_area_scales_the_house_average_per_m2(make_portal, session) -> None:
    portal = await make_portal()

    data = await _client(session, portal, comparison_area=95.0).async_fetch(TODAY)

    assert len(data.months) == 6
    assert [(m.month, m.kwh) for m in data.house_months] == [
        (date(2025, 11, 1), 475.0),
        (date(2026, 11, 1), 587.29),
    ]
    window, house, month = portal.read_bodies
    assert (window["refObject"], window["chartRefUnit"]) == ("NOREF", "ABS")
    assert (house["refObject"], house["chartRefUnit"]) == ("UPPER_LEVEL", "M2")
    assert (month["refObject"], month["chartRefUnit"]) == ("NOREF", "ABS")


async def test_refused_house_average_with_comparison_area_keeps_heating(
    make_portal, session, caplog
) -> None:
    portal = await make_portal(house_average_status=500)

    data = await _client(session, portal, comparison_area=95.0).async_fetch(TODAY)

    assert len(data.months) == 6
    assert len(data.meters) == 1
    assert data.house_months == ()
    assert "House average per m² not available" in caplog.text
