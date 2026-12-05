"""What the energy the meters counted cost, hour by hour, for the Energy dashboard.

Each half hour of recorded energy is priced at the all-in price in force at its start, the same
price the Import and Export price sensors show. The standing charge is spread evenly over the
half hours of every recorded day, so the running total follows the bill. A tiered or demand
charge is not a price per kWh and is not in an hour's figure.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from utility_tariffs_lib.tariff import PriceSlot, SlotDay
from utility_tariffs_lib.tariff.defaults import SLOT_SECONDS

HOUR = timedelta(hours=1)
_SLOT = timedelta(seconds=SLOT_SECONDS)
Flow = Literal["import", "export"]


@dataclass(frozen=True)
class HourCost:
    """The money one hour cost, or earned for export, in the plan's currency."""

    start: datetime  # the top of the hour, UTC
    amount: float


@dataclass(frozen=True)
class CostBasis:
    """What a cost is priced from: the prices held, the standing charge and where to stop."""

    prices: Sequence[PriceSlot]
    standing_per_day: Decimal
    until: datetime  # the top of the current hour: an hour not yet finished is not written


def hourly_costs(days: Iterable[SlotDay], flow: Flow, basis: CostBasis) -> list[HourCost]:
    """The cost of each full hour before the basis's end, oldest first, for the days given.

    A half hour with energy but no price held adds no energy cost, so its hour is too low until
    the price arrives: `unpriced_kwh` counts that energy. For the import flow the standing charge
    is added to every hour of every day given.
    """
    starts = [slot.start for slot in basis.prices]
    totals: dict[datetime, float] = {}
    for day in days:
        for moment, amount in _half_hours(day, flow, basis, starts):
            hour = moment.replace(minute=0, second=0, microsecond=0)
            totals[hour] = totals.get(hour, 0.0) + amount
    return [
        HourCost(hour, totals[hour]) for hour in sorted(totals) if hour + HOUR <= basis.until
    ]


def unpriced_kwh(days: Iterable[SlotDay], flow: Flow, basis: CostBasis) -> float:
    """The energy of the finished half hours of the days given that has no price held."""
    starts = [slot.start for slot in basis.prices]
    total = 0.0
    for day in days:
        series = day.flows[flow]
        begin = day.start.astimezone(timezone.utc)
        for index in range(day.slot_count):
            moment = begin + _SLOT * index
            if moment + _SLOT > basis.until:
                break
            if series[index] and _price_at(moment, basis.prices, starts) is None:
                total += series[index]
    return total


def export_credit(days: Iterable[SlotDay], basis: CostBasis) -> float:
    """What the exported energy of the days given earned, over every finished half hour.

    A half hour with no price held earns nothing here, as in the hourly statistic.
    """
    starts = [slot.start for slot in basis.prices]
    return sum(amount for day in days for _, amount in _half_hours(day, "export", basis, starts))


def _half_hours(
    day: SlotDay, flow: Flow, basis: CostBasis, starts: list[datetime]
) -> Iterator[tuple[datetime, float]]:
    """Each finished half hour of *day* with its cost."""
    series = day.flows[flow]
    share = float(basis.standing_per_day) / day.slot_count if flow == "import" else 0.0
    begin = day.start.astimezone(timezone.utc)
    for index in range(day.slot_count):
        moment = begin + _SLOT * index
        if moment + _SLOT > basis.until:
            return
        slot = _price_at(moment, basis.prices, starts)
        yield moment, share + _energy_cost(series[index], slot, flow)


def _price_at(
    moment: datetime, prices: Sequence[PriceSlot], starts: list[datetime]
) -> PriceSlot | None:
    at = bisect_right(starts, moment) - 1
    if at < 0 or moment >= prices[at].end:
        return None
    return prices[at]


def _energy_cost(kwh: float, slot: PriceSlot | None, flow: Flow) -> float:
    if not kwh or slot is None:
        return 0.0
    return kwh * float(slot.import_price if flow == "import" else slot.export_price)


def running_sum(rows: Sequence[HourCost], base: float = 0.0) -> list[tuple[HourCost, float]]:
    """Each hour with the running total after it, starting from *base*."""
    out: list[tuple[HourCost, float]] = []
    total = base
    for row in rows:
        total += row.amount
        out.append((row, total))
    return out
