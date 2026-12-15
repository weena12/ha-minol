"""Data models and parsers for Minol eMonitoring responses.

The portal answers `EMData/readData` with two lists:

* ``chart``: one entry per month and key figure. ``HZKWH`` is the heating
  consumption of the whole usage unit in kWh; ``valueStatus`` ``"F"`` marks a
  month without a measured value (estimate or missing). ``REF`` is the
  comparison value; with ``refObject`` ``UPPER_LEVEL`` it is the average of the
  building per m², scaled to the area of the usage unit.
* ``table``: one row per device. ``ablesung`` is the absolute meter reading at
  the end of the requested period.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from .errors import MinolParseError

HEATING_KEY_FIGURE = "HZKWH"
HOUSE_KEY_FIGURE = "REF"
HEAT_METER_DIALOG = "100KWH"


@dataclass(frozen=True, slots=True)
class Tenant:
    """The usage unit the account belongs to."""

    user_number: str
    unit_number: str


@dataclass(frozen=True, slots=True)
class MeterReading:
    """Absolute reading of one heat meter at the end of a month."""

    serial: str
    room: str
    reading_kwh: float
    reading_date: date


@dataclass(frozen=True, slots=True)
class MonthlyConsumption:
    """Heating consumption of the usage unit in one month."""

    month: date
    kwh: float
    measured: bool


@dataclass(frozen=True, slots=True)
class MinolData:
    """Everything one update delivers."""

    meters: tuple[MeterReading, ...]
    months: tuple[MonthlyConsumption, ...]
    house_months: tuple[MonthlyConsumption, ...] = ()


def parse_tenant(payload: Any) -> Tenant:
    """Return the first usage unit from a getUserTenants response."""
    if not isinstance(payload, list) or not payload:
        raise MinolParseError("Das Portal meldet keine Nutzeinheit.")
    first = payload[0]
    if not isinstance(first, Mapping):
        raise MinolParseError("Unerwartetes Format der Nutzeinheit.")
    user_number = first.get("userNumber")
    if not isinstance(user_number, str) or not user_number.isdigit():
        raise MinolParseError("Die Antwort enthält keine Nutzernummer.")
    return Tenant(user_number=user_number, unit_number=str(first.get("nenr") or ""))


def parse_months(payload: Any) -> tuple[MonthlyConsumption, ...]:
    """Return the monthly heating consumption, oldest first, without empty months."""
    return _parse_key_figure(payload, HEATING_KEY_FIGURE)


def parse_house_months(payload: Any) -> tuple[MonthlyConsumption, ...]:
    """Return the building average for the usage unit, oldest first, without empty months."""
    return _parse_key_figure(payload, HOUSE_KEY_FIGURE)


def _parse_key_figure(payload: Any, key_figure: str) -> tuple[MonthlyConsumption, ...]:
    months = [
        MonthlyConsumption(
            month=_parse_category(entry.get("category")),
            kwh=_to_float(entry.get("value")),
            measured=entry.get("valueStatus") is None,
        )
        for entry in _list_field(payload, "chart")
        if isinstance(entry, Mapping)
        and entry.get("keyFigure") == key_figure
        and entry.get("value") is not None
    ]
    return tuple(sorted(months, key=lambda item: item.month))


def latest_measured_month(months: Iterable[MonthlyConsumption]) -> date | None:
    """Return the newest month with a measured value."""
    return max((item.month for item in months if item.measured), default=None)


def parse_meters(payload: Any, month: date) -> tuple[MeterReading, ...]:
    """Return the heat meters with a measured reading for a single-month response."""
    reading_date = last_day_of_month(month)
    return tuple(
        MeterReading(
            serial=row["gerNr"],
            room=str(row.get("raum") or ""),
            reading_kwh=_to_float(row["ablesung"]),
            reading_date=reading_date,
        )
        for row in _list_field(payload, "table")
        if _is_measured_heat_meter(row)
    )


def last_day_of_month(month: date) -> date:
    """Return the last day of the month that contains ``month``."""
    return date(month.year, month.month, calendar.monthrange(month.year, month.month)[1])


def shift_months(month: date, delta: int) -> date:
    """Return the first day of the month ``delta`` months away from ``month``."""
    index = month.year * 12 + month.month - 1 + delta
    return date(index // 12, index % 12 + 1, 1)


def month_key(month: date) -> str:
    """Format a month the way the portal expects it in requests (JJJJMM)."""
    return f"{month.year:04d}{month.month:02d}"


def month_text(month: date) -> str:
    """Format a month the way the portal shows it (MM.JJJJ)."""
    return f"{month.month:02d}.{month.year:04d}"


def _is_measured_heat_meter(row: Any) -> bool:
    if not isinstance(row, Mapping):
        return False
    count = row.get("anzValues")
    serial = row.get("gerNr")
    return (
        row.get("dlgKey") == HEAT_METER_DIALOG
        and row.get("valueStatus") is None
        and isinstance(count, int)
        and count > 0
        and isinstance(serial, str)
        and bool(serial)
        and row.get("ablesung") is not None
    )


def _parse_category(value: Any) -> date:
    try:
        month_part, year_part = str(value).split(".")
        return date(int(year_part), int(month_part), 1)
    except (TypeError, ValueError) as err:
        raise MinolParseError(f"Unbekanntes Monatsformat: {value!r}") from err


def _to_float(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MinolParseError(f"Unerwarteter Zahlenwert: {value!r}")
    return float(value)


def _list_field(payload: Any, key: str) -> list[Any]:
    if not isinstance(payload, Mapping) or not isinstance(payload.get(key), list):
        raise MinolParseError(f"Die Antwort enthält kein Feld '{key}'.")
    return payload[key]
