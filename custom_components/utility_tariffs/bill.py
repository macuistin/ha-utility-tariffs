"""The bill so far for the current bill period, priced from the energy the meters counted."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time, timedelta
from typing import Any

from utility_tariffs_lib.tariff import (
    MissingLoad,
    PeriodBill,
    RevisedBill,
    Revision,
    SlotHistory,
    price_period,
    price_period_revised,
)

from .bill_period import period_rules
from .coordinator import TariffData


def bill_so_far(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> PeriodBill | None:
    """The period holding today, priced under the tariff in force, up to and including today.

    The bill dates in *options* replace the tariff's own when the user has set them. A tariff
    with a connected load charge has no bill until the load is set, so this returns None.
    """
    today = now.astimezone(data.definition.timezone).date()
    rules = period_rules(options, data.is_holiday)
    try:
        return price_period(history, data.definition, today, rules)
    except MissingLoad:
        return None


def revised_bill_so_far(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> RevisedBill | None:
    """The same bill, each day priced under the revision in force on it.

    A period with one revision is one piece, the bill `bill_so_far` gives. When the store
    corrected a revision or a price changed inside the period, each piece has its own prices.
    """
    if not data.period_revisions:
        bill = bill_so_far(history, data, options, now)
        if bill is None:
            return None
        return RevisedBill(((Revision(bill.first_day, data.definition), bill),))
    today = now.astimezone(data.definition.timezone).date()
    rules = period_rules(options, data.is_holiday)
    try:
        return price_period_revised(history, data.period_revisions, today, rules)
    except MissingLoad:
        return None


def last_bill(
    history: SlotHistory, data: TariffData, options: Mapping[str, Any], now: datetime
) -> PeriodBill | None:
    """The whole bill period before the current one, priced under the tariff in force now.

    None until the history holds a day of it. A period that began before the history did is
    priced from the days held, so its `coverage` says how much of it the figure rests on.
    """
    current = bill_so_far(history, data, options, now)
    if current is None:
        return None
    zone = data.definition.timezone
    last_day = datetime.combine(current.first_day - timedelta(days=1), time(12), tzinfo=zone)
    previous = bill_so_far(history, data, options, last_day)
    return previous if previous is not None and previous.coverage > 0 else None
