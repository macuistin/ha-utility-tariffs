"""What the half-hourly history says about how the home uses electricity, and where it could
pay less.

Every figure is read from recorded half hours. A half hour's price is the price of one more kWh
in the band in force then (`band_at` and `marginal_prices` from the engine), as the Import price
sensor shows it. Nothing is estimated: with fewer than `MIN_DAYS` recorded days there is no
answer, and a meter that is not set leaves its part out.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import fmean, median
from typing import Any

from utility_tariffs_lib.tariff import SlotDay
from utility_tariffs_lib.tariff.defaults import SLOT_SECONDS

MIN_DAYS = 7  # fewer recorded days than this say too little about a home
MONTH_DAYS = 30  # every saving is given for a month of this length
LOW_SHARE = 0.1  # the always-on load is the use the home stays above nine tenths of the time
TRIM_KW = 0.05  # the always-on saving is given for each 50 W less
MIN_ALWAYS_ON_KW = 0.1  # below this there is little left to trim
MOVED_SHARE = 0.1  # the share of dear-rate use the load-shifting saving moves
EMPTY_KWH = 0.5  # a battery that left less than this to buy dear did not run out
ACTIVE_KWH = 0.02  # a half hour with less discharge than this is the battery at rest
FULL_PCT = 95.0  # a battery that reached this charge was filled
_SLOT = timedelta(seconds=SLOT_SECONDS)
_PER_HOUR = 3600 / SLOT_SECONDS


@dataclass(frozen=True)
class Rates:
    """The price of each import band and the band in force at a moment."""

    prices: Mapping[str, float]
    band_of: Callable[[datetime], str]

    @property
    def lowest(self) -> float:
        return min(self.prices.values())

    @property
    def dear_above(self) -> float:
        """A band is dear when it costs more than the middle of the prices. One price: none is."""
        return fmean(set(self.prices.values()))


@dataclass(frozen=True)
class Slot:
    """One recorded half hour."""

    start: datetime  # local time
    price: float  # the import price in force
    dear: bool
    imported: float  # kWh
    house: float  # kWh, 0 when no house meter is set
    discharged: float  # kWh, 0 when no battery meter is set
    charge: float | None = None  # the battery's charge at the end, in percent, None unseen


def recorded_days(days: Iterable[SlotDay]) -> list[SlotDay]:
    """The days that hold any imported or house energy."""
    return [day for day in days if day.total("import") > 0 or _house(day) is not None]


def _house(day: SlotDay) -> list[float] | None:
    series = day.loads.get("house")
    return series if series and any(series) else None


def slots_of(day: SlotDay, rates: Rates) -> list[Slot]:
    """Each half hour of *day* with its price."""
    begin = day.start.astimezone(timezone.utc)
    house = _house(day) or [0.0] * day.slot_count
    out = day.flows["battery_discharge"]
    limit = rates.dear_above
    found = []
    for index in range(day.slot_count):
        moment = begin + _SLOT * index
        price = rates.prices.get(rates.band_of(moment), 0.0)
        found.append(Slot(
            moment.astimezone(day.tz), price, price > limit,
            day.flows["import"][index], house[index], out[index], day.soc_pct[index],
        ))
    return found


def always_on_kw(slots: Sequence[Slot]) -> float | None:
    """The power the home stays above nine tenths of the time, or None without a house meter."""
    used = sorted(slot.house for slot in slots if slot.house > 0)
    if not used:
        return None
    return used[int(len(used) * LOW_SHARE)] * _PER_HOUR


def always_on_by_hour(slots: Sequence[Slot]) -> list[int] | None:
    """The power the home stays above nine tenths of the time in each hour of the day, in watts.

    None without a house meter. An hour with no reading is 0.
    """
    if always_on_kw(slots) is None:
        return None
    found = []
    for hour in range(24):
        base = always_on_kw([slot for slot in slots if slot.start.hour == hour])
        found.append(round((base or 0.0) * 1000))
    return found


def average_price(slots: Sequence[Slot]) -> float:
    """The import price averaged over time, which is what a load that never stops pays."""
    return fmean(slot.price for slot in slots) if slots else 0.0


@dataclass(frozen=True)
class Sources:
    """Where the energy the house used came from, in kWh."""

    grid_cheap: float = 0.0
    grid_dear: float = 0.0
    battery: float = 0.0
    solar: float = 0.0  # what neither the grid nor the battery gave

    @property
    def total(self) -> float:
        return self.grid_cheap + self.grid_dear + self.battery + self.solar

    def shares(self) -> dict[str, float]:
        """Each source as a percentage of the whole, all 0 when nothing was used."""
        total = self.total
        parts = {
            "grid_cheap": self.grid_cheap, "grid_dear": self.grid_dear,
            "battery": self.battery, "solar": self.solar,
        }
        return {name: round(100 * kwh / total, 1) if total > 0 else 0.0
                for name, kwh in parts.items()}


def solar_limit(day: SlotDay) -> float | None:
    """The most solar the home can have used on *day*, in kWh, or None when it cannot be told.

    What the house used and what left the home, less what the grid and the battery gave. A
    battery that gave energy on a day with no charge recorded has no charge meter, or took in
    energy this history does not hold, so there is no limit.
    """
    flows = day.flows
    charged = sum(flows.get("battery_charge", ()))
    if day.total("battery_discharge") > 0 and charged <= 0:
        return None
    left = sum(flows.get("export", ())) + charged
    given = day.total("import") + day.total("battery_discharge")
    return max(sum(day.loads.get("house", ())) + left - given, 0.0)


def _day_sources(slots: Iterable[Slot], limit: float | None) -> Sources:
    """One day's split. Solar over the day's limit is meter rounding, so the others share it."""
    cheap = dear = battery = solar = 0.0
    for slot in slots:
        from_battery = min(slot.discharged, slot.house)
        from_grid = min(slot.imported, slot.house - from_battery)
        battery += from_battery
        solar += slot.house - from_battery - from_grid
        if slot.dear:
            dear += from_grid
        else:
            cheap += from_grid
    other = cheap + dear + battery
    if limit is None or solar <= limit or other <= 0:
        return Sources(cheap, dear, battery, solar)
    grow = 1 + (solar - limit) / other
    return Sources(cheap * grow, dear * grow, battery * grow, limit)


def sources_of(days: Iterable[Sequence[Slot]], limits: Iterable[float | None]) -> Sources:
    """Split the house use of each day between the battery, the grid and solar.

    Each half hour's use that neither the grid nor the battery gave counts as solar. Meters that
    count in steps put a step of use in one half hour and its supply in the next, which would
    count as solar every time, so a day's solar is held to *limits*, its `solar_limit`.
    """
    found = [_day_sources(day, limit) for day, limit in zip(days, limits, strict=True)]
    return Sources(
        sum(day.grid_cheap for day in found), sum(day.grid_dear for day in found),
        sum(day.battery for day in found), sum(day.solar for day in found),
    )


def is_dear(slot: Slot) -> bool:
    return slot.dear


def week_costs(
    days: Sequence[Sequence[Slot]], counted: Callable[[Slot], bool] | None = None
) -> list[list[float]]:
    """What the imported energy cost in each hour of each weekday, averaged over the days given.

    Seven rows, Monday first, of 24 hours each. With *counted*, only the half hours it accepts
    are added: `is_dear` gives what was spent at dear rates, which is the spend worth moving.
    """
    sums = [[0.0] * 24 for _ in range(7)]
    seen = [0] * 7
    for day in days:
        if not day:
            continue
        weekday = day[0].start.weekday()
        seen[weekday] += 1
        for slot in day:
            if counted is None or counted(slot):
                sums[weekday][slot.start.hour] += slot.imported * slot.price
    return [
        [round(value / seen[row], 4) if seen[row] else 0.0 for value in sums[row]]
        for row in range(7)
    ]


def dearest_hour(week: Sequence[Sequence[float]]) -> int | None:
    """The hour of the day that cost the most over the week, or None when nothing was bought."""
    by_hour = [sum(row[hour] for row in week) for hour in range(24)]
    return by_hour.index(max(by_hour)) if any(by_hour) else None


def spend_summary(
    week: Sequence[Sequence[float]], dear: Sequence[Sequence[float]]
) -> dict[str, Any] | None:
    """What the grid spend by day and hour adds up to, and its worst hour of the week.

    The spend at the dear rate is summed when there was any, and all of the grid spend
    otherwise: `by_rate` says which. `day` counts from Monday as 0. None when nothing was bought.
    """
    by_rate = any(value > 0 for row in dear for value in row)
    grid = dear if by_rate else week
    cells = [(value, day, hour) for day, row in enumerate(grid) for hour, value in enumerate(row)]
    top, day, hour = max(cells, key=lambda cell: cell[0], default=(0.0, 0, 0))
    if top <= 0:
        return None
    total = round(sum(value for value, _day, _hour in cells), 2)
    return {"by_rate": by_rate, "total": total, "day": day, "hour": hour, "top": round(top, 4)}


def _after_battery_stopped(day: Sequence[Slot]) -> Iterator[Slot]:
    """The dear half hours after the battery last gave energy, on a day it gave any after noon."""
    last = max(
        (i for i, slot in enumerate(day) if slot.discharged >= ACTIVE_KWH), default=None
    )
    if last is None or day[last].start.hour < 12:  # noqa: PLR2004 - noon
        return
    yield from (slot for slot in day[last + 1:] if slot.dear and slot.imported > 0)


@dataclass(frozen=True)
class Saving:
    """One way to pay less, with what it is worth over a month."""

    kind: str  # battery_empty, always_on or move_load
    amount: float  # per month, in the tariff's currency
    detail: Mapping[str, float]


def _stop_minute(day: Sequence[Slot]) -> int:
    """The minute of the day the battery last gave energy."""
    last = max(i for i, slot in enumerate(day) if slot.discharged >= ACTIVE_KWH)
    end = day[last].start + _SLOT
    return (end.hour * 60 + end.minute) or 24 * 60


def _filled(day: Sequence[Slot]) -> bool | None:
    """Whether the battery was full at some point in the day, None when its charge is unseen."""
    seen = [slot.charge for slot in day if slot.charge is not None]
    return max(seen) >= FULL_PCT if seen else None


def _short_days(days: Sequence[Sequence[Slot]]) -> list[tuple[Sequence[Slot], list[Slot]]]:
    """Each day the battery ran out, with the dear half hours bought after it did."""
    found = []
    for day in days:
        bought = list(_after_battery_stopped(day))
        if sum(slot.imported for slot in bought) >= EMPTY_KWH:
            found.append((day, bought))
    return found


def _battery_empty(days: Sequence[Sequence[Slot]], lowest: float) -> Saving | None:
    """What was bought at dear rates after the battery ran out, against buying it at the lowest.

    The detail says when it usually stops, how much a day that leaves to buy, and on how many of
    those days it had been full, which tells a battery not filled from one too small.
    """
    used = [day for day in days if any(slot.discharged >= ACTIVE_KWH for slot in day)]
    short = _short_days(used)
    if not short:
        return None
    bought = [slot for _day, slots in short for slot in slots]
    kwh = sum(slot.imported for slot in bought)
    extra = sum(slot.imported * (slot.price - lowest) for slot in bought)
    stop = round(median(_stop_minute(day) for day, _slots in short))
    detail: dict[str, float] = {
        "days": len(short), "of_days": len(used), "kwh": round(kwh, 1),
        "stops_at": stop, "short_kwh": round(kwh / len(short), 1),
    }
    filled = [_filled(day) for day, _slots in short]
    if None not in filled:
        detail["filled_days"] = sum(1 for full in filled if full)
    return Saving("battery_empty", extra * MONTH_DAYS / len(days), detail)


def _always_on(slots: Sequence[Slot]) -> Saving | None:
    """What 50 W less of the load that never stops is worth."""
    base = always_on_kw(slots)
    if base is None or base < MIN_ALWAYS_ON_KW:
        return None
    return Saving("always_on", TRIM_KW * 24 * MONTH_DAYS * average_price(slots), {
        "watts": round(base * 1000), "per_watts": round(TRIM_KW * 1000),
    })


def _move_load(days: Sequence[Sequence[Slot]], lowest: float) -> Saving | None:
    """What a tenth of the energy bought at dear rates would save at the lowest rate.

    The half hours bought after the battery ran out are left out: keeping the battery for them is
    its own way to pay less, and one kWh is not saved twice.
    """
    used = [day for day in days if any(slot.discharged >= ACTIVE_KWH for slot in day)]
    counted = {slot.start for _day, slots in _short_days(used) for slot in slots}
    dear = [
        slot for day in days for slot in day
        if slot.dear and slot.imported > 0 and slot.start not in counted
    ]
    kwh = sum(slot.imported for slot in dear)
    extra = sum(slot.imported * (slot.price - lowest) for slot in dear)
    if extra <= 0:
        return None
    scale = MOVED_SHARE * MONTH_DAYS / len(days)
    return Saving("move_load", extra * scale, {
        "dear_kwh": round(kwh * MONTH_DAYS / len(days), 1),
        "moved_kwh": round(kwh * scale, 1),
    })


def savings_of(days: Sequence[Sequence[Slot]], rates: Rates) -> list[Saving] | None:
    """The ways to pay less the days show, the biggest first, or None with too few days."""
    if len(days) < MIN_DAYS:
        return None
    every = [slot for day in days for slot in day]
    found = [
        _battery_empty(days, rates.lowest),
        _always_on(every),
        _move_load(days, rates.lowest),
    ]
    kept = [saving for saving in found if saving is not None and saving.amount >= 0.005]  # noqa: PLR2004
    return sorted(kept, key=lambda saving: -saving.amount)
