"""The bill so far for the current bill period, priced from the energy the meters counted."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from utility_tariffs_lib.tariff import (
    Line,
    MissingLoad,
    PeriodBill,
    PricedBill,
    RevisedBill,
    Revision,
    SlotHistory,
    months_of,
    next_kwh_price,
    price_period,
    price_period_revised,
    start_day_of,
    start_month_of,
)

from .bill_period import period_rules
from .const import CONF_BILL_MONTHS, CONF_BILL_START_DAY, CONF_BILL_START_MONTH
from .coordinator import TariffData
from .plan_memory import plans_between

# A price is a difference of two bills, so it is exact only to about a millionth.
PRICE_PLACES = 6
# Enough for a year of monthly bills. The history holds a little over a year.
MAX_EARLIER_BILLS = 12


def supply_view(data: TariffData) -> TariffData:
    """The data with the supply plan of a pair as the plan followed, to price it by itself."""
    assert data.pair is not None  # noqa: S101  only called for a pair
    pair = data.pair
    return replace(
        data, definition=pair.definition, revisions=pair.revisions,
        period_revisions=pair.period_revisions, past_plans=(), pair=None, own_revisions=(),
    )


def network_view(data: TariffData) -> TariffData:
    return replace(data, pair=None)


def in_step(data: TariffData, options: Mapping[str, Any]) -> dict[str, Any]:
    """The bill dates the household set, else the supply plan's, so both plans bill the same
    days, as the bill is one document."""
    assert data.pair is not None  # noqa: S101  only called for a pair
    definition = data.pair.definition
    own = {
        CONF_BILL_START_DAY: start_day_of(definition),
        CONF_BILL_MONTHS: months_of(definition),
        CONF_BILL_START_MONTH: start_month_of(definition),
    }
    return {**options, **{key: value for key, value in own.items() if not options.get(key)}}


def add_bills(network: PeriodBill, supply: PeriodBill) -> PeriodBill:
    """Two bills of one period, as one. The lines are both plans' lines, and the kWh the network
    plan's."""
    total = network.priced.total + supply.priced.total
    parts = {"network": network.priced.root, "supply": supply.priced.root}
    return replace(network, priced=PricedBill(total, Line("sum", total, children=parts)))


def _joined(network: RevisedBill | None, supply: RevisedBill | None) -> RevisedBill | None:
    """The two plans' bills for the same days as one, in a single piece.

    Its lines are the lines of every piece of both plans, so they add up to the total. The
    piece is under the network plan's newest revision and holds the network plan's kWh.
    """
    if network is None or supply is None:
        return None
    parts = {
        **{f"network {i}": bill.priced.root for i, (_, bill) in enumerate(network.pieces)},
        **{f"supply {i}": bill.priced.root for i, (_, bill) in enumerate(supply.pieces)},
    }
    total = network.total + supply.total
    revision, first = network.pieces[0][0], network.pieces[0][1]
    latest = network.latest
    piece = replace(
        latest, first_day=first.first_day, priced_from=first.priced_from,
        days=sum(bill.days for _, bill in network.pieces),
        data_from=first.data_from, days_recorded=sum(b.days_recorded for _, b in network.pieces),
        priced=PricedBill(total, Line("sum", total, children=parts)),
    )
    return RevisedBill(((revision, piece),))


def bill_so_far(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> PeriodBill | None:
    """The period holding today, priced under the tariff in force, up to and including today.

    The bill dates in *options* replace the tariff's own when the user has set them. A tariff
    with a connected load charge has no bill until the load is set, so this returns None.
    """
    if data.pair is not None:
        shared = in_step(data, options)
        network = bill_so_far(history, network_view(data), shared, now)
        supply = bill_so_far(history, supply_view(data), shared, now)
        return None if network is None or supply is None else add_bills(network, supply)
    today = now.astimezone(data.definition.timezone).date()
    rules = period_rules(options, data.is_holiday)
    try:
        return price_period(history, data.definition, today, rules)
    except MissingLoad:
        return None


def next_kwh_price_now(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> Decimal | None:
    """What a kWh imported now adds to the bill so far, at the block the bill period has reached.

    None for a tariff with a connected load charge until the load is set, as for the bill.
    """
    rules = period_rules(options, data.is_holiday)
    try:
        return round(next_kwh_price(history, data.definition, now, rules), PRICE_PLACES)
    except MissingLoad:
        return None


def revised_bill_so_far(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> RevisedBill | None:
    """The same bill, each day priced under the plan and the revision in force on it.

    A period with one plan and one revision is one piece, the bill `bill_so_far` gives. When the
    household changed plan, the store corrected a revision or a price changed inside the period,
    each piece has its own prices.
    """
    if data.paired:
        shared = in_step(data, options)
        return _joined(
            revised_bill_so_far(history, network_view(data), shared, now),
            revised_bill_so_far(history, supply_view(data), shared, now),
        )
    today = now.astimezone(data.definition.timezone).date()
    if data.past_plans:
        return _across_plans(history, data, options, (today, data.period_revisions))
    if not data.period_revisions:
        bill = bill_so_far(history, data, options, now)
        if bill is None:
            return None
        return RevisedBill(((Revision(bill.first_day, data.definition), bill),))
    rules = period_rules(options, data.is_holiday)
    try:
        return price_period_revised(history, data.period_revisions, today, rules)
    except MissingLoad:
        return None


def _across_plans(
    history: SlotHistory,
    data: TariffData,
    options: Mapping[str, Any],
    priced: tuple[date, tuple[Revision, ...]],
) -> RevisedBill | None:
    """The period holding a day, through that day, each day under the plan in force on it.

    *priced* is the day and the revisions of the plan followed now that the period holds, or
    none when it had one.
    """
    through, current = priced
    if data.pair is not None:
        shared = in_step(data, options)
        return _joined(
            _across_plans(history, network_view(data), shared, priced),
            _across_plans(
                history, supply_view(data), shared,
                (through, data.pair.period_revisions if current else ()),
            ),
        )
    rules = period_rules(options, data.is_holiday)
    try:
        first = price_period(history, data.definition, through, rules).first_day
        plans = plans_between(
            data.past_plans,
            current or data.own_revisions or (Revision(first, data.definition),),
            (first, through),
        )
        return price_period_revised(history, plans, through, rules)
    except MissingLoad:
        return None


def switch_saving(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], bill: RevisedBill
) -> float | None:
    """What the days since the last change of plan would have cost more on the plan before it.

    None unless the plan changed inside the bill period. Negative when the new plan costs more.
    """
    if not data.past_plans:
        return None
    before = data.past_plans[-1]
    since = before.until
    first, latest = bill.pieces[0][1], bill.latest
    if not (first.priced_from or first.first_day) < since <= latest.through:
        return None
    rules = replace(period_rules(options, data.is_holiday), since=since)
    try:
        old = price_period(history, before.definition, latest.through, rules).priced.total
    except MissingLoad:
        return None
    new = sum((b.priced.total for r, b in bill.pieces if r.first_day >= since), Decimal(0))
    return float(old - new)


def last_bill(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> RevisedBill | None:
    """The whole bill period before the current one, each day under the plan in force on it.

    The plan followed now is priced as it stands today. None until the history holds a day of
    the period. A period that began before the history did is priced from the days held, so its
    `coverage` says how much of it the figure rests on.
    """
    current = bill_so_far(history, data, options, now)
    if current is None:
        return None
    last_day = current.first_day - timedelta(days=1)
    previous = _across_plans(history, data, options, (last_day, ()))
    return previous if previous is not None and previous.coverage > 0 else None


def earlier_bills(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> list[RevisedBill]:
    """The whole bill periods before the current one, the newest first, while the history lasts.

    Each is priced as `last_bill` prices the first: under the plan in force then, at that plan's
    prices as they stood on its last day. So two bills differ by what was used, and by a change
    of plan, but not by a price the same plan changed since.
    """
    current = bill_so_far(history, data, options, now)
    found: list[RevisedBill] = []
    if current is None:
        return found
    last_day = current.first_day - timedelta(days=1)
    for _ in range(MAX_EARLIER_BILLS):
        bill = _across_plans(history, data, options, (last_day, ()))
        if bill is None or bill.coverage <= 0:
            break
        found.append(bill)
        last_day = bill.pieces[0][1].first_day - timedelta(days=1)
    return found
