"""Import the monthly consumption as external long-term statistics."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from itertools import accumulate

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter

from .const import DOMAIN
from .models import MonthlyConsumption

# Lower bound for the lookup of the sum that precedes the imported window.
_HISTORY_START = datetime(2000, 1, 1, tzinfo=UTC)


async def async_import_statistics(
    hass: HomeAssistant,
    statistic_id: str,
    name: str,
    months: Sequence[MonthlyConsumption],
) -> None:
    """Write one row per month (consumption and running sum), replacing older rows.

    The running sum continues from the last stored row before the window, so a
    shorter window never resets the total.
    """
    if not months:
        return
    starts = [_month_start(month.month) for month in months]
    base = await _sum_before(hass, statistic_id, starts[0])
    sums = list(accumulate((month.kwh for month in months), initial=base))[1:]
    rows = [
        StatisticData(start=start, state=month.kwh, sum=total)
        for start, month, total in zip(starts, months, sums, strict=True)
    ]
    async_add_external_statistics(hass, _metadata(statistic_id, name), rows)


def _month_start(month: date) -> datetime:
    """Local midnight of the first day, moved to the next full UTC hour if needed.

    Statistics must start on a full hour; in half-hour time zones local midnight does not.
    """
    start = dt_util.as_utc(dt_util.start_of_local_day(month))
    if start.minute == 0:
        return start
    return start.replace(minute=0) + timedelta(hours=1)


async def _sum_before(hass: HomeAssistant, statistic_id: str, start: datetime) -> float:
    stored = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        _HISTORY_START,
        start,
        {statistic_id},
        "hour",
        None,
        {"sum"},
    )
    rows = stored.get(statistic_id)
    if not rows:
        return 0.0
    return float(rows[-1].get("sum") or 0.0)


def _metadata(statistic_id: str, name: str) -> StatisticMetaData:
    return StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=name,
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class=EnergyConverter.UNIT_CLASS,
        unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    )
