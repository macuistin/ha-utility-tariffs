"""What the energy the meters counted cost, hour by hour, for the Energy dashboard.

Each half hour of recorded energy is priced at the all-in price in force at its start, the same
price the Import and Export price sensors show. The standing charge is spread evenly over the
half hours of every recorded day, so the running total follows the bill. A tiered or demand
charge is not a price per kWh and is not in an hour's figure.

Energy with no price held is not free. A basis can say from when such an hour stops the run, so
the hours after it are written once the price arrives. Energy older than that is booked at zero
and counted, so the total is never shown as complete when it is not.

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
    # From this moment an hour with energy and no price stops the run. None never stops it.
    wait_from: datetime | None = None


@dataclass(frozen=True)
class Unpriced:
    """The energy of finished half hours that no price was held for."""

    kwh: float = 0.0
    half_hours: int = 0
    first: datetime | None = None  # the start of the first such half hour


@dataclass(frozen=True)
class Costed:
    """The hours to write, where the run stopped for a missing price, and what had none."""

    rows: list[HourCost]
    held_from: datetime | None
    unpriced: Unpriced


def hourly_costs(days: Iterable[SlotDay], flow: Flow, basis: CostBasis) -> list[HourCost]:
    """The cost of each full hour before the basis's end, oldest first, for the days given.

    See `costed`. This is its rows.
    """
    return costed(days, flow, basis).rows


def costed(days: Iterable[SlotDay], flow: Flow, basis: CostBasis) -> Costed:
    """The cost of each full hour before the basis's end, oldest first, for the days given.

    A half hour with energy but no price held costs nothing in its hour, and is counted in
    `unpriced`. When the basis has a `wait_from`, the run stops at the first hour from then on
    that has such energy, and `held_from` is that hour. For the import flow the standing charge
    is added to every hour of every day given.
    """
    starts = [slot.start for slot in basis.prices]
    totals: dict[datetime, float] = {}
    missing: dict[datetime, float] = {}
    count, first = 0, None
    for day in days:
        for moment, amount, lost in _half_hours(day, flow, basis, starts):
            hour = moment.replace(minute=0, second=0, microsecond=0)
            totals[hour] = totals.get(hour, 0.0) + amount
            if lost:
                missing[hour] = missing.get(hour, 0.0) + lost
                count += 1
                first = first or moment
    rows: list[HourCost] = []
    held_from = None
    for hour in sorted(totals):
        if hour + HOUR > basis.until:
            break
        if hour in missing and basis.wait_from is not None and hour >= basis.wait_from:
            held_from = hour
            break
        rows.append(HourCost(hour, totals[hour]))
    return Costed(rows, held_from, Unpriced(sum(missing.values()), count, first))


def export_credit(days: Iterable[SlotDay], basis: CostBasis) -> float:
    """What the exported energy of the days given earned, over every finished half hour.

    A half hour with no price held earns nothing here, as in the hourly statistic.
    """
    starts = [slot.start for slot in basis.prices]
    return sum(amount for day in days for _, amount, _ in _half_hours(day, "export", basis, starts))


def _half_hours(
    day: SlotDay, flow: Flow, basis: CostBasis, starts: list[datetime]
) -> Iterator[tuple[datetime, float, float]]:
    """Each finished half hour of *day* with its cost and the kWh that had no price."""
    series = day.flows[flow]
    share = float(basis.standing_per_day) / day.slot_count if flow == "import" else 0.0
    begin = day.start.astimezone(timezone.utc)
    for index in range(day.slot_count):
        moment = begin + _SLOT * index
        if moment + _SLOT > basis.until:
            return
        slot = _price_at(moment, basis.prices, starts)
        lost = series[index] if slot is None and series[index] else 0.0
        yield moment, share + _energy_cost(series[index], slot, flow), lost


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
