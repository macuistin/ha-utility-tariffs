"""The import price in force in each half hour of the recorded days, for the cost of each device.

Each day is priced under the plan and the prices its bill is priced with (`in_force`). A home on a
network plan and a supply plan pays both prices added. On a plan with price steps a half hour costs
what the steps it crossed cost, counted from where its bill starts to count.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from utility_tariffs_lib.tariff import (
    PeriodRules,
    PriceSlot,
    PriceStep,
    Revision,
    SlotDay,
    SlotHistory,
    TariffDefinition,
    band_at,
    one_off_at,
    paid_steps,
    priced_by_usage,
    series_names,
    step_cost,
)

from .bill_period import bill_bounds
from .coordinator import TariffData
from .device_costs import DayPrices
from .in_force import in_force
from .price_windows import timeline_over, windowed

_MONTH = timedelta(days=31)


@dataclass
class _Counted:
    """The kWh of one bill so far, by the name of the series counted."""

    since: date
    kwh: float


@dataclass
class DayPricer:
    """Prices days one after another. Give it the days in order, so price steps count on."""

    history: SlotHistory
    data: TariffData
    options: Mapping[str, Any]
    today: date
    _curves: dict[tuple[int, date], tuple[list[datetime], Sequence[PriceSlot]]] = field(
        default_factory=dict
    )
    _steps: dict[tuple[int, str, datetime | None], tuple[PriceStep, ...] | None] = field(
        default_factory=dict
    )
    _counts: dict[tuple[int, str], _Counted] = field(default_factory=dict)
    _held: dict[int, TariffDefinition] = field(default_factory=dict)  # so no id is used again

    def _id(self, definition: TariffDefinition) -> int:
        self._held.setdefault(id(definition), definition)
        return id(definition)

    def prices(self, day: SlotDay) -> DayPrices:
        """The price of each half hour, at the energy bought and at what the home used."""
        plans = [plan.on(day.day) for plan in in_force(
            self.data, self.options, day.day, self.today
        )]
        paid = _added([
            self._plan(definition, rules, day, (index, "import"))
            for index, (definition, rules) in enumerate(plans)
        ])
        if not any(_stepped(definition) for definition, _rules in plans):
            return DayPrices(paid, paid)
        return DayPrices(paid, _added([
            self._plan(definition, rules, day, (index, "house"))
            for index, (definition, rules) in enumerate(plans)
        ]))

    def sold(self, day: SlotDay) -> list[float]:
        """What one more kWh sold in each half hour paid. 0 where the plan pays nothing."""
        moments = _moments(day)
        paid = [0.0] * day.slot_count
        for plan in in_force(self.data, self.options, day.day, self.today):
            starts, slots = self._curve(*plan.on(day.day), day)
            for index, moment in enumerate(moments):
                slot = _slot_at(moment, starts, slots)
                paid[index] += 0.0 if slot is None else float(slot.export_price)
        return paid

    def _plan(
        self, definition: TariffDefinition, rules: PeriodRules, day: SlotDay, count: tuple[int, str]
    ) -> list[float | None]:
        starts, slots = self._curve(definition, rules, day)
        moments = _moments(day)
        flat = [_price_at(moment, starts, slots) for moment in moments]
        if not _stepped(definition):
            return flat
        return self._by_steps(definition, rules, (day, moments, flat), count)

    def _curve(
        self, definition: TariffDefinition, rules: PeriodRules, day: SlotDay
    ) -> tuple[list[datetime], Sequence[PriceSlot]]:
        """The prices of the month that holds *day*, worked out once."""
        first = day.day.replace(day=1)
        key = (self._id(definition), first)
        if key not in self._curves:
            zone = definition.timezone
            after = (first + _MONTH).replace(day=1)
            start, end = (
                datetime(edge.year, edge.month, edge.day, tzinfo=zone) for edge in (first, after)
            )
            slots = windowed(
                timeline_over((start, end), rules.series, rules.is_holiday),
                [Revision(first, definition)], rules.one_offs,
            )
            self._curves[key] = ([slot.start for slot in slots], slots)
        return self._curves[key]

    def _by_steps(
        self, definition: TariffDefinition, rules: PeriodRules,
        found: tuple[SlotDay, list[datetime], list[float | None]], count: tuple[int, str],
    ) -> list[float | None]:
        day, moments, flat = found
        counted = self._count(definition, rules, day.day, count)
        used = _series(day, count[1])
        prices: list[float | None] = []
        for moment, kwh, price in zip(moments, used, flat, strict=True):
            steps = self._steps_at(definition, rules, moment)
            if steps is not None:
                size = kwh if kwh > 0 else 0.001  # the next Wh, where none was used
                price = step_cost(steps, counted.kwh, size) / size
            prices.append(price)
            counted.kwh += kwh
        return prices

    def _count(
        self, definition: TariffDefinition, rules: PeriodRules, day: date, count: tuple[int, str]
    ) -> _Counted:
        """Where the kWh of the bill stand at the start of *day*."""
        first = bill_bounds(definition, rules, day)[0]
        since = max(first, rules.since) if rules.since else first
        held = self._counts.get(count)
        if held is None or held.since != since:
            before = self.history.between(since, day - timedelta(days=1)) if since < day else []
            held = _Counted(since, sum(sum(_series(d, count[1])) for d in before))
            self._counts[count] = held
        return held

    def _steps_at(
        self, definition: TariffDefinition, rules: PeriodRules, moment: datetime
    ) -> tuple[PriceStep, ...] | None:
        window = one_off_at(rules.one_offs, moment)
        band = band_at(definition, moment, rules.is_holiday)
        key = (self._id(definition), band, None if window is None else window.start)
        if key not in self._steps:
            self._steps[key] = paid_steps(definition, moment, rules)
        return self._steps[key]


def _stepped(definition: TariffDefinition) -> bool:
    return priced_by_usage(definition.total) and not series_names(definition)


def _moments(day: SlotDay) -> list[datetime]:
    """The start of each slot of *day*."""
    begin, length = day.start.astimezone(timezone.utc), timedelta(seconds=day.slot_seconds)
    return [begin + length * index for index in range(day.slot_count)]


def _series(day: SlotDay, name: str) -> Sequence[float]:
    return day.flows["import"] if name == "import" else day.loads["house"]


def _price_at(
    moment: datetime, starts: list[datetime], slots: Sequence[PriceSlot]
) -> float | None:
    slot = _slot_at(moment, starts, slots)
    return None if slot is None else float(slot.import_price)


def _slot_at(
    moment: datetime, starts: list[datetime], slots: Sequence[PriceSlot]
) -> PriceSlot | None:
    at = bisect_right(starts, moment) - 1
    return None if at < 0 or moment >= slots[at].end else slots[at]


def _added(plans: Sequence[Sequence[float | None]]) -> list[float | None]:
    """The prices of every plan added, or None where one of them has none."""
    if len(plans) == 1:
        return list(plans[0])
    return [
        None if any(price is None for price in prices) else sum(p for p in prices if p is not None)
        for prices in zip(*plans, strict=True)
    ]
