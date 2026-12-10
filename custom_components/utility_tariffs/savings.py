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

from .bill import add_bills, in_step, network_view, supply_view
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


def add_savings(network: DefinitionSavings, supply: DefinitionSavings) -> DefinitionSavings:
    """The savings of two plans billed over the same readings, as one.

    Each plan prices the same energy, so the two bills and the value of the stored energy add. The
    wear is the battery's, not a plan's, so it is counted once.
    """
    difference = network.bill_difference + supply.bill_difference
    stored = network.stored_energy_value + supply.stored_energy_value
    return replace(
        network,
        without_system=add_bills(network.without_system, supply.without_system),
        actual=add_bills(network.actual, supply.actual),
        bill_difference=difference,
        stored_energy_value=stored,
        total=difference + stored - network.battery_wear,
    )


def saving_so_far(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> DefinitionSavings | None:
    """The saving this bill period so far, or None while no house load has been recorded.

    For a network plan and a supply plan, the savings of each over the same bill dates, added.
    """
    if data.pair is not None:
        shared = in_step(data, options)
        network = saving_so_far(history, network_view(data), shared, now)
        supply = saving_so_far(history, supply_view(data), shared, now)
        return None if network is None or supply is None else add_savings(network, supply)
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

    Each half hour is priced again as if there were no battery. What the home took from the grid
    and gave to it would then change by what the battery gave back, less what it took in, so the
    grid exchange is the import less the export, plus the discharge, less the charge. A positive
    exchange is imported and a negative one exported. The bill that gives is compared with the
    bill paid. Then the change in stored energy is added and the wear taken off, as in the whole
    saving. It needs the charge meter, because without it grid energy that charged the battery
    would count as saved. With no battery discharge recorded the battery saved nothing.
    """
    actual = saving.actual
    if data.pair is not None:
        options = in_step(data, options)
    first = actual.priced_from or actual.first_day
    days = history.between(first, actual.through)
    if not any(day.total("battery_discharge") for day in days):
        return Decimal(0)
    without = SlotHistory.from_days(history.tz, [_without_battery(day) for day in days])
    rules = replace(period_rules(options, data.is_holiday), since=actual.priced_from)
    plans = [data.definition] + ([data.pair.definition] if data.pair is not None else [])
    total = sum(
        (price_period(without, plan, actual.through, rules).priced.total for plan in plans),
        Decimal(0),
    )
    difference = (total - actual.priced.total).quantize(_CENT, ROUND_HALF_UP)
    return difference + saving.stored_energy_value - saving.battery_wear


def _without_battery(day: SlotDay) -> SlotDay:
    """The day's grid flows if the battery had not charged or discharged."""
    flows = dict(day.flows)
    zeros = [0.0] * len(day.flows["import"])
    taken, given = day.flows["import"], day.flows.get("export", zeros)
    out, into = day.flows["battery_discharge"], day.flows.get("battery_charge", zeros)
    net = [i - e + d - c for i, e, d, c in zip(taken, given, out, into, strict=True)]
    flows["import"] = [max(n, 0.0) for n in net]
    flows["export"] = [max(-n, 0.0) for n in net]
    return replace(day, flows=flows)
