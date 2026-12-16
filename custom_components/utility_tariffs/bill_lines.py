"""The bill line by line, with and without the system, and day by day."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from utility_tariffs_lib.tariff import (
    DefinitionSavings,
    PeriodBill,
    RevisedBill,
    SavingsOptions,
    SlotHistory,
    definition_savings,
    price_period,
)

from .bill import add_bills, in_step, network_view, supply_view
from .bill_period import period_rules
from .bill_summary import statement
from .coordinator import TariffData
from .labels import Labels
from .plan_memory import definition_on
from .savings import add_savings

PROJECTION_DAYS = 7  # the recent whole days whose average sets the pace of the projection
DAILY_DAYS = 62  # the most recent days listed, so a long bill period keeps the attribute small


def line_amounts(bill: PeriodBill) -> dict[str, Decimal]:
    """The lines of a bill by name. Lines with one name are added together."""
    amounts: dict[str, Decimal] = {}
    for label, amount, _included in statement("bill", bill.priced.root):
        amounts[label] = amounts.get(label, Decimal(0)) + amount
    return amounts


def _included(bill: PeriodBill) -> set[str]:
    """The names of the lines that are already part of the others, such as VAT in the price."""
    return {label for label, _amount, included in statement("bill", bill.priced.root) if included}


def paid_lines(bill: PeriodBill) -> list[dict[str, Any]]:
    """Each line of the bill so far, in the order the bill works them out."""
    included = _included(bill)
    return [
        {"line": label, "paid": float(amount), "included": label in included}
        for label, amount in line_amounts(bill).items()
    ]


def revised_lines(bills: Sequence[PeriodBill]) -> list[dict[str, Any]]:
    """The lines of every piece of a bill added by name, so they sum to the whole bill."""
    merged: dict[str, dict[str, Any]] = {}
    for bill in bills:
        for line in paid_lines(bill):
            kept = merged.setdefault(line["line"], {**line, "paid": 0.0})
            kept["paid"] += line["paid"]
            kept["included"] = kept["included"] or line["included"]
    return list(merged.values())


def _band_costs(line: Any) -> dict[str, Decimal]:
    """The cost of each band, from the first energy-by-band line found in the bill tree."""
    if line.kind == "energy_by_band":
        return {name: child.amount for name, child in line.children.items()}
    for child in line.children.values():
        if found := _band_costs(child):
            return found
    return {}


def band_split(bills: Sequence[PeriodBill]) -> list[dict[str, Any]]:
    """The energy imported and what it cost in each band, over every piece of a bill.

    Cost is the energy line of the band, before any tax or saving the bill adds elsewhere. A band
    that was used but has no energy line (a tier table) shows its energy and no cost."""
    kwh: dict[str, Decimal] = {}
    cost: dict[str, Decimal] = {}
    for bill in bills:
        for band, used in bill.import_kwh_by_band.items():
            kwh[band] = kwh.get(band, Decimal(0)) + used
        for band, amount in _band_costs(bill.priced.root).items():
            cost[band] = cost.get(band, Decimal(0)) + amount
    return [
        {"band": band, "kwh": float(used), "cost": float(cost[band]) if band in cost else None}
        for band, used in kwh.items()
    ]


def compared_lines(saving: DefinitionSavings) -> list[dict[str, Any]]:
    """Each line paid and the same line had the whole house load come from the grid.

    A line marked `included` is part of the other lines, so leave it out of a sum. A line one
    bill has and the other lacks counts as zero in the other, so a band the system emptied
    still shows what it would have cost.
    """
    paid, without = line_amounts(saving.actual), line_amounts(saving.without_system)
    zero = Decimal(0)
    included = _included(saving.actual) | _included(saving.without_system)
    return [
        {
            "line": label,
            "paid": float(paid.get(label, zero)),
            "would_have_paid": float(without.get(label, zero)),
            "saved": float(without.get(label, zero) - paid.get(label, zero)),
            "included": label in included,
        }
        for label in [*paid, *(k for k in without if k not in paid)]
    ]


def saving_rows(saving: DefinitionSavings, labels: Labels) -> list[dict[str, Any]]:
    """The saving as a table that adds up: each line, the battery's rows, then the total.

    A line that is part of other lines is left out. `paid` and `would_have_paid` are None on a
    row that is no bill line. The last row has `total` true and its `saved` is the whole saving.
    """
    rows: list[dict[str, Any]] = [
        {**{key: line[key] for key in ("line", "paid", "would_have_paid", "saved")}, "total": False}
        for line in compared_lines(saving)
        if not line["included"]
    ]
    extras = (
        (labels.text("energy_held"), saving.stored_energy_value),
        (labels.text("battery_wear"), -saving.battery_wear),
    )
    rows += [
        {
            "line": label, "paid": None, "would_have_paid": None,
            "saved": float(value), "total": False,
        }
        for label, value in extras
        if value
    ]
    rows.append({
        "line": labels.text("total"),
        "paid": float(saving.actual.priced.total),
        "would_have_paid": float(saving.without_system.priced.total),
        "saved": float(saving.total),
        "total": True,
    })
    return rows


@dataclass(frozen=True)
class LastBill:
    """The bill before this one, as the bill so far is compared with it."""

    lines: Sequence[Mapping[str, Any]] = ()
    total: float | None = None


def _bill_row(line: Mapping[str, Any], was: float | None) -> dict[str, Any]:
    return {
        "line": line["line"], "paid": line["paid"], "projected": line.get("projected"),
        "last": was, "change": None, "total": False,
    }


def _with_changes(rows: list[dict[str, Any]], last: LastBill) -> list[dict[str, Any]]:
    """The rows with their change on the last bill, and the total row after them.

    A change is given only when every line has a projection and there is a last bill, so a
    column never mixes lines that are compared with lines that are not.
    """
    known = all(row["projected"] is not None for row in rows)
    compared = known and last.total is not None
    if compared:
        for row in rows:
            row["change"] = row["projected"] - (row["last"] or 0.0)
    heading = sum(row["projected"] for row in rows) if known else None
    change = heading - (last.total or 0.0) if compared and heading is not None else None
    return [*rows, {
        "paid": sum(row["paid"] for row in rows),
        "projected": heading,
        "last": last.total,
        "change": change,
        "total": True,
    }]


def bill_rows(
    lines: Sequence[Mapping[str, Any]], last: LastBill, labels: Labels
) -> list[dict[str, Any]]:
    """The bill so far as a table that adds up, beside the last bill.

    Each row has `paid`, `projected` (None while no whole day is recorded), `last` (the same
    line on the last bill, None without one) and `change` (projected less last). A line that
    is part of other lines is left out. A line only the last bill had follows with nothing
    paid. The last row has `total` true.
    """
    before = {line["line"]: line["paid"] for line in last.lines if not line["included"]}
    mine = [line for line in lines if not line["included"]]
    seen = last.total is not None
    rows = [_bill_row(line, before.get(line["line"], 0.0) if seen else None) for line in mine]
    names = {line["line"] for line in mine}
    rows += [
        _bill_row({"line": label, "paid": 0.0, "projected": 0.0}, paid)
        for label, paid in before.items()
        if label not in names
    ]
    table = _with_changes(rows, last)
    table[-1] = {"line": labels.text("total"), **table[-1]}
    return table


def _day_saving(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], day: date
) -> DefinitionSavings | None:
    """One day priced on its own: a period charge is shared by the days priced."""
    if data.pair is not None:
        shared = in_step(data, options)
        network = _day_saving(history, network_view(data), shared, day)
        supply = _day_saving(history, supply_view(data), shared, day)
        return None if network is None or supply is None else add_savings(network, supply)
    rules = replace(period_rules(options, data.is_holiday), since=day)
    try:
        return definition_savings(history, data.definition, day, SavingsOptions(None, rules))
    except ValueError:
        return None  # no house load was recorded that day


def daily_series(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], saving: DefinitionSavings
) -> list[dict[str, Any]]:
    """What each day of the bill period so far cost, and would have cost without the system.

    The battery's stored energy and wear are not split by day, so `saved` is the bill difference.
    Days without a recorded house load are left out, not shown as zero.
    """
    first = saving.actual.priced_from or saving.actual.first_day
    last = saving.actual.through
    start = max(first, last - timedelta(days=DAILY_DAYS - 1))
    series: list[dict[str, Any]] = []
    for offset in range((last - start).days + 1):
        day = start + timedelta(days=offset)
        priced = _day_saving(history, data, options, day)
        if priced is not None:
            series.append(
                {
                    "date": day.isoformat(),
                    "paid": float(priced.actual.priced.total),
                    "would_have_paid": float(priced.without_system.priced.total),
                    "saved": float(priced.bill_difference),
                }
            )
    return series


def day_bill(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], day: date
) -> PeriodBill:
    """One day priced on its own, with a period charge shared by the days priced."""
    if data.pair is not None:
        shared = in_step(data, options)
        return add_bills(
            day_bill(history, network_view(data), shared, day),
            day_bill(history, supply_view(data), shared, day),
        )
    rules = replace(period_rules(options, data.is_holiday), since=day)
    plan = definition_on(data.past_plans, data.definition, day)
    return price_period(history, plan, day, rules)


def projected_total(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], bill: RevisedBill
) -> float | None:
    """The bill for the whole period if the rest of it costs what the recent days did.

    It adds the days left, each at the average of the last whole days the history holds, to the
    bill so far. It is a pace, not a forecast: it knows nothing of the weather, a holiday or a
    price change still to come. None while no whole day before today is recorded.
    """
    first_piece, latest = bill.pieces[0][1], bill.latest
    days_left = latest.period_days - sum(piece.days for _, piece in bill.pieces)
    if days_left <= 0:
        return float(bill.total)
    first = first_piece.priced_from or first_piece.first_day
    if data.past_plans:  # days on the plan before set no pace for the days to come
        first = max(first, data.past_plans[-1].until)
    recent = [
        day.day
        for day in history.between(first, latest.through - timedelta(days=1))
        if day.coverage > 0
    ][-PROJECTION_DAYS:]
    if not recent:
        return None
    total = sum((day_bill(history, data, options, d).priced.total for d in recent), Decimal(0))
    average = total / len(recent)
    return float(bill.total + average * days_left)
