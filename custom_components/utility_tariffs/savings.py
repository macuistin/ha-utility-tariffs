"""The saving from solar and a battery in the current bill period, from the recorded history."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from utility_tariffs_lib.tariff import (
    Battery,
    DefinitionSavings,
    SavingsOptions,
    SlotDay,
    SlotHistory,
    bill_period_bounds,
    definition_savings,
    price_period,
)

from .bill_period import period_dates, period_rules
from .const import CONF_BATTERY_CAPACITY, CONF_BATTERY_WEAR
from .coordinator import TariffData

_CENT = Decimal("0.01")
LOOKBACK_DAYS = 7  # how far back to look for the charge the battery had when the period began


def opening_charge(history: SlotHistory, first_day: date, through: date) -> float | None:
    """The battery charge when the period began.

    The last reading before the period, else the first reading inside it, which counts the
    change in stored energy from when it was first seen.
    """
    start = first_day - timedelta(days=LOOKBACK_DAYS)
    earlier = [_readings(day) for day in history.between(start, first_day - timedelta(days=1))]
    if any(earlier):
        return next(r[-1] for r in reversed(earlier) if r)
    inside = [_readings(day) for day in history.between(first_day, through)]
    return next((r[0] for r in inside if r), None)


def _readings(day: SlotDay) -> list[float]:
    return [v for v in day.soc_pct if v is not None]


def battery_of(options: Mapping[str, Any], opening: float | None) -> Battery | None:
    capacity = options.get(CONF_BATTERY_CAPACITY)
    if not capacity:
        return None
    return Battery(float(capacity), opening, float(options.get(CONF_BATTERY_WEAR, 0.0)))


def saving_so_far(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> DefinitionSavings | None:
    """The saving this bill period so far, or None while no house load has been recorded."""
    definition = data.definition
    today = now.astimezone(definition.timezone).date()
    rules = period_rules(options, data.is_holiday)
    day, months, month = period_dates(definition, rules)
    first, _next = bill_period_bounds(day, today, months, month)
    battery = battery_of(options, opening_charge(history, first, today))
    try:
        return definition_savings(history, definition, today, SavingsOptions(battery, rules))
    except ValueError:
        return None


def battery_saving(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], saving: DefinitionSavings
) -> Decimal:
    """The part of the saving the battery made, so the rest is solar.

    Each half hour's discharge is added back to the import, and the bill that gives is compared
    with the bill paid. Then the change in stored energy is added and the wear taken off, as in
    the whole saving. The solar that charged the battery would otherwise have been exported,
    and that export is not taken off here, because no battery charge is recorded. With no
    battery discharge recorded the battery saved nothing.
    """
    actual = saving.actual
    first = actual.priced_from or actual.first_day
    days = history.between(first, actual.through)
    if not any(day.total("battery_discharge") for day in days):
        return Decimal(0)
    without = SlotHistory.from_days(history.tz, [_discharge_as_import(day) for day in days])
    rules = replace(period_rules(options, data.is_holiday), since=actual.priced_from)
    bill = price_period(without, data.definition, actual.through, rules)
    difference = (bill.priced.total - actual.priced.total).quantize(_CENT, ROUND_HALF_UP)
    return difference + saving.stored_energy_value - saving.battery_wear


def _discharge_as_import(day: SlotDay) -> SlotDay:
    flows = dict(day.flows)
    given, back = day.flows["import"], day.flows["battery_discharge"]
    flows["import"] = [i + d for i, d in zip(given, back, strict=True)]
    return replace(day, flows=flows)
