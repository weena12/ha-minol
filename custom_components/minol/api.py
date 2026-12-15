"""Client for the Minol eMonitoring portal."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date
import json
import logging
import time
from typing import Any

import aiohttp
from yarl import URL

from .auth import async_login
from .const import B2C_BASE, HISTORY_MONTHS, PORTAL_BASE, REST_PATH, SESSION_MAX_AGE_SECONDS
from .errors import MinolConnectionError, MinolParseError
from .http import fetch
from .models import (
    MinolData,
    MonthlyConsumption,
    Tenant,
    latest_measured_month,
    month_key,
    month_text,
    parse_house_months,
    parse_meters,
    parse_months,
    parse_tenant,
    shift_months,
)

_LOGGER = logging.getLogger(__name__)

REDIRECT_OR_DENIED = frozenset({301, 302, 303, 307, 308, 401, 403})

# Comparison value REF: the building average per m², scaled to the unit's area. It makes
# the request about two seconds slower, so only the monthly window asks for it.
HOUSE_AVERAGE = "UPPER_LEVEL"
NO_REFERENCE = "NOREF"


class _SessionExpiredError(Exception):
    """The portal no longer accepts the ticket."""


class _HttpStatusError(MinolConnectionError):
    """The portal answered the request with an error status."""


class MinolClient:
    """Reads heat meter data for one Minol account."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        *,
        portal_base: str = PORTAL_BASE,
        b2c_base: str = B2C_BASE,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._portal = URL(portal_base)
        self._b2c = URL(b2c_base)
        self._clock = clock
        self._tenant: Tenant | None = None
        self._logged_in_at = 0.0

    async def async_login(self) -> Tenant:
        """Log in from scratch and return the usage unit of the account."""
        self._session.cookie_jar.clear()
        await async_login(
            self._session, self._email, self._password, str(self._portal), str(self._b2c)
        )
        try:
            payload = await self._rest("GET", "getUserTenants")
        except _SessionExpiredError as err:
            raise MinolParseError("Das Portal verweigert den Zugriff nach der Anmeldung.") from err
        self._tenant = parse_tenant(payload)
        self._logged_in_at = self._clock()
        return self._tenant

    async def async_fetch(self, today: date) -> MinolData:
        """Return monthly consumption and the latest measured meter readings."""
        window_end = date(today.year, today.month, 1)
        window_start = shift_months(window_end, -(HISTORY_MONTHS - 1))
        months, house_months = await self._read_window(window_start, window_end)
        latest = latest_measured_month(months)
        if latest is None:
            _LOGGER.debug("No measured month in the portal yet")
            return MinolData(meters=(), months=months, house_months=house_months)
        meters = parse_meters(await self._read(latest, latest), latest)
        return MinolData(meters=meters, months=months, house_months=house_months)

    async def _read_window(
        self, start: date, end: date
    ) -> tuple[tuple[MonthlyConsumption, ...], tuple[MonthlyConsumption, ...]]:
        """Read the months with the house average; without it if the portal refuses that.

        The house average is optional, the heating values are not: a unit without an
        upper level must not lose its sensor.
        """
        try:
            window = await self._read(start, end, ref_object=HOUSE_AVERAGE)
            return parse_months(window), parse_house_months(window)
        except (_HttpStatusError, MinolParseError) as err:
            _LOGGER.debug("House average not available, reading without it: %s", err)
        return parse_months(await self._read(start, end)), ()

    async def _read(self, start: date, end: date, ref_object: str = NO_REFERENCE) -> Any:
        return await self._with_session(
            lambda tenant: self._rest(
                "POST", "readData", json=_read_body(tenant, start, end, ref_object)
            )
        )

    async def _with_session(self, call: Callable[[Tenant], Awaitable[Any]]) -> Any:
        """Run ``call`` with a valid ticket; log in again once if the portal refuses it."""
        try:
            return await call(await self._current_tenant())
        except _SessionExpiredError:
            _LOGGER.debug("Portal session expired, logging in again")
        tenant = await self.async_login()
        try:
            return await call(tenant)
        except _SessionExpiredError as err:
            raise MinolConnectionError("Das Portal beendet die Sitzung sofort wieder.") from err

    async def _current_tenant(self) -> Tenant:
        """Reuse the session while the ticket is young; renew it before it expires."""
        is_fresh = self._clock() - self._logged_in_at < SESSION_MAX_AGE_SECONDS
        if self._tenant is not None and is_fresh:
            return self._tenant
        return await self.async_login()

    async def _rest(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        url = self._portal.with_path(f"{REST_PATH}/{endpoint}")
        response = await fetch(
            self._session, method, url, headers={"Accept": "application/json"}, **kwargs
        )
        if response.status in REDIRECT_OR_DENIED:
            raise _SessionExpiredError
        if response.status >= 400:
            raise _HttpStatusError(f"Portal antwortet mit HTTP {response.status}")
        if "json" not in response.headers.get("Content-Type", ""):
            raise _SessionExpiredError
        try:
            return json.loads(response.body)
        except ValueError as err:
            raise MinolParseError("Das Portal hat unlesbare Daten geschickt.") from err


def _read_body(tenant: Tenant, start: date, end: date, ref_object: str) -> dict[str, Any]:
    return {
        "userNum": tenant.user_number,
        "layer": "NE",
        "scale": "CALMONTH",
        "consType": "HZKWH",
        "dlgKey": "100KWH",
        "refObject": ref_object,
        "chartRefUnit": "ABS",
        "dashBoardKey": "PE",
        "valuesInKWH": True,
        "timelineStart": month_key(start),
        "timelineStartTxt": month_text(start),
        "timelineEnd": month_key(end),
        "timelineEndTxt": month_text(end),
    }
