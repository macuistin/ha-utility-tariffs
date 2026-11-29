"""Hourly price figures from half-hourly price slots, the way the recorder keeps them.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from utility_tariffs_lib.tariff import PriceSlot

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class HourlyPrice:
    """The mean, lowest and highest price in one hour, per kWh."""

    start: datetime  # the top of the hour, UTC
    mean: float
    low: float
    high: float


def hourly_prices(
    slots: Iterable[PriceSlot], flow: Literal["import", "export"]
) -> list[HourlyPrice]:
    """Each hour the slots touch, with the time-weighted mean of the price and its range.

    A slot that crosses an hour is split at the boundary, so every hour is weighted by the time it
    was priced for."""
    seconds: dict[datetime, float] = {}
    total: dict[datetime, float] = {}
    low: dict[datetime, float] = {}
    high: dict[datetime, float] = {}
    for slot in slots:
        price = float(slot.import_price if flow == "import" else slot.export_price)
        moment = slot.start.astimezone(timezone.utc)
        end = slot.end.astimezone(timezone.utc)
        while moment < end:
            hour = moment.replace(minute=0, second=0, microsecond=0)
            piece_end = min(end, hour + HOUR)
            length = (piece_end - moment).total_seconds()
            seconds[hour] = seconds.get(hour, 0.0) + length
            total[hour] = total.get(hour, 0.0) + price * length
            low[hour] = min(low.get(hour, price), price)
            high[hour] = max(high.get(hour, price), price)
            moment = piece_end
    return [
        HourlyPrice(hour, total[hour] / seconds[hour], low[hour], high[hour])
        for hour in sorted(seconds)
    ]
