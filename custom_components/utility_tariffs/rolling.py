"""Cost and saving over the last day, 30 days and 365 days, priced by the tariff library.

`price_range` and `range_savings` price a span of days one bill period at a time, so a window
that crosses a bill date shares the standing charge by the days priced. Nothing here multiplies a
price by a kWh. A window is whole local days that end today, so the shortest is today so far.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from utility_tariffs_lib.tariff import (
    DateRange,
    MissingLoad,
    SavingsOptions,
    SlotHistory,
    price_range,
    range_savings,
)

from .bill import in_step, network_view, supply_view
from .bill_period import period_rules
from .coordinator import TariffData
from .savings import battery_of, opening_charge

WINDOW_DAYS = (1, 30, 365)
ON_BY_DEFAULT = 30


@dataclass(frozen=True)
class WindowFigure:
    """One figure over a window, with how much of the window the history holds."""

    total: Decimal
    without: Decimal | None  # the bill without the system, for a saving
    days_in_window: int
    days_covered: int
    coverage: float

    @property
    def share(self) -> float | None:
        """The saving as a percentage of the bill without the system, or None when that is zero."""
        if self.without is None or self.without <= 0:
            return None
        return round(float(100 * self.total / self.without), 1)


def window_span(data: TariffData, now: datetime, days: int) -> DateRange:
    return DateRange.last(days, now.astimezone(data.definition.timezone).date())


def _views(data: TariffData) -> list[TariffData]:
    return [network_view(data), supply_view(data)] if data.pair is not None else [data]


def cost_over(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], span: DateRange
) -> WindowFigure | None:
    """What the recorded use over *span* costs under the plan followed now, or None for a
    connected load charge with no load set, as for the bill."""
    shared = in_step(data, options) if data.pair is not None else options
    try:
        bills = [
            price_range(history, view.definition, span, period_rules(shared, data.is_holiday))
            for view in _views(data)
        ]
    except MissingLoad:
        return None
    return WindowFigure(
        sum((b.total for b in bills), Decimal(0)), None, span.days,
        bills[0].days_recorded, min(b.coverage for b in bills),
    )


def saving_over(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], span: DateRange
) -> WindowFigure | None:
    """What solar and a battery saved over *span*, or None with no house load."""
    shared = in_step(data, options) if data.pair is not None else options
    battery = battery_of(shared, opening_charge(history, span.first, span.through))
    rules = period_rules(shared, data.is_holiday)
    try:
        savings = [
            range_savings(history, view.definition, span, SavingsOptions(battery, rules))
            for view in _views(data)
        ]
    except ValueError:
        return None
    # Each plan prices the same energy, so the differences and the stored energy add. The wear is
    # the battery's, not a plan's, so a pair counts it once.
    total = sum((s.bill_difference + s.stored_energy_value for s in savings), Decimal(0))
    total -= savings[0].battery_wear
    return WindowFigure(
        total, sum((s.without_system.total for s in savings), Decimal(0)), span.days,
        savings[0].actual.days_recorded, min(s.coverage for s in savings),
    )
