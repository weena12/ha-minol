"""Tests for the response parsers."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from custom_components.minol.errors import MinolParseError
from custom_components.minol.models import (
    MeterReading,
    MonthlyConsumption,
    Tenant,
    last_day_of_month,
    latest_measured_month,
    month_key,
    month_text,
    parse_house_months,
    parse_meters,
    parse_months,
    parse_tenant,
    shift_months,
)


def test_parse_months_keeps_heating_values_in_order(window_payload: Any) -> None:
    months = parse_months(window_payload)

    assert [m.month for m in months] == [
        date(2025, 11, 1),
        date(2025, 12, 1),
        date(2026, 1, 1),
        date(2026, 2, 1),
        date(2026, 10, 1),
        date(2026, 11, 1),
    ]
    assert months[0] == MonthlyConsumption(month=date(2025, 11, 1), kwh=800.0, measured=True)


def test_parse_house_months_reads_the_reference_values(window_payload: Any) -> None:
    months = parse_house_months(window_payload)

    assert months == (
        MonthlyConsumption(month=date(2025, 11, 1), kwh=500.0, measured=True),
        MonthlyConsumption(month=date(2026, 11, 1), kwh=600.0, measured=True),
    )


def test_parse_house_months_skips_empty_values() -> None:
    payload = {
        "chart": [
            {"category": "08.2026", "keyFigure": "REF", "value": None, "valueStatus": None},
            {"category": "09.2026", "keyFigure": "REF", "value": 62.8, "valueStatus": None},
            {"category": "10.2026", "keyFigure": "REF", "value": 561.6, "valueStatus": "F"},
        ]
    }

    assert parse_house_months(payload) == (
        MonthlyConsumption(month=date(2026, 9, 1), kwh=62.8, measured=True),
        MonthlyConsumption(month=date(2026, 10, 1), kwh=561.6, measured=False),
    )


def test_parse_months_marks_estimates_as_not_measured(window_payload: Any) -> None:
    months = {m.month: m for m in parse_months(window_payload)}

    assert months[date(2026, 2, 1)].measured is False
    assert months[date(2026, 11, 1)].measured is True


def test_latest_measured_month_ignores_estimates(window_payload: Any) -> None:
    assert latest_measured_month(parse_months(window_payload)) == date(2026, 11, 1)


def test_latest_measured_month_is_none_without_measurements() -> None:
    months = (MonthlyConsumption(month=date(2026, 2, 1), kwh=10.0, measured=False),)

    assert latest_measured_month(months) is None


def test_parse_meters_returns_only_measured_heat_meters(month_payload: Any) -> None:
    meters = parse_meters(month_payload, date(2026, 11, 1))

    assert meters == (
        MeterReading(
            serial="TEST0002",
            room="Wohnzimmer",
            reading_kwh=1900.0,
            reading_date=date(2026, 11, 30),
        ),
    )


def test_parse_tenant_returns_first_tenant(tenants_payload: Any) -> None:
    assert parse_tenant(tenants_payload) == Tenant(user_number="000000000001", unit_number="000042")


@pytest.mark.parametrize(
    "payload",
    [[], {}, [{"nenr": "1"}], [{"userNumber": "abc"}], ["kein Objekt"]],
)
def test_parse_tenant_rejects_unexpected_payload(payload: Any) -> None:
    with pytest.raises(MinolParseError):
        parse_tenant(payload)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {"table": []},
        {"chart": "kaputt"},
        {"chart": [{"keyFigure": "HZKWH", "category": "13.2026", "value": 1}]},
        {"chart": [{"keyFigure": "HZKWH", "category": "11.2026", "value": "viel"}]},
        {"chart": [{"keyFigure": "HZKWH", "category": "11.2026", "value": True}]},
    ],
)
def test_parse_months_rejects_unexpected_payload(payload: Any) -> None:
    with pytest.raises(MinolParseError):
        parse_months(payload)


def test_parse_meters_rejects_missing_table() -> None:
    with pytest.raises(MinolParseError):
        parse_meters({"chart": []}, date(2026, 11, 1))


@pytest.mark.parametrize(
    ("month", "expected"),
    [
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2028, 2, 1), date(2028, 2, 29)),
        (date(2026, 12, 1), date(2026, 12, 31)),
    ],
)
def test_last_day_of_month(month: date, expected: date) -> None:
    assert last_day_of_month(month) == expected


@pytest.mark.parametrize(
    ("month", "delta", "expected"),
    [
        (date(2026, 12, 1), -35, date(2024, 1, 1)),
        (date(2026, 1, 1), -1, date(2025, 12, 1)),
        (date(2026, 11, 1), 2, date(2027, 1, 1)),
    ],
)
def test_shift_months(month: date, delta: int, expected: date) -> None:
    assert shift_months(month, delta) == expected


def test_month_formats() -> None:
    assert month_key(date(2026, 3, 1)) == "202603"
    assert month_text(date(2026, 3, 1)) == "03.2026"
