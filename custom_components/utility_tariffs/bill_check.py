"""Sets a supplier's bill against what the meters recorded over exactly the same days.

The meters' history is priced under the plan followed now, for the bill's days, with a standing
charge shared by those days. A bill whose days the history does not cover is left unmatched: the
bill is never split or scaled by a guess, because a figure on part of a bill says nothing about
the whole.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from utility_tariffs_lib.tariff import DateRange, PeriodRules, SlotHistory, price_range

from .bill import network_view, supply_view
from .bill_period import period_rules
from .coordinator import TariffData

WHOLE_BILL = 0.95  # the share of the bill's time the history must hold to be a match
KWH_PLACES = 3
MONEY_PLACES = 2


@dataclass(frozen=True)
class BillCheck:
    """The bill against the meters. `matched` is False when the history does not cover the bill."""

    matched: bool
    coverage: float
    metered_total: Decimal | None = None
    metered_kwh: Decimal | None = None


def _range_total(
    history: SlotHistory, data: TariffData, span: DateRange, rules: PeriodRules
) -> tuple[Decimal, Decimal, float]:
    bill = price_range(history, data.definition, span, rules)
    kwh = sum((sum(p.import_kwh_by_band.values(), Decimal(0)) for p in bill.pieces), Decimal(0))
    return bill.total, kwh, bill.coverage


def check_period(
    history: SlotHistory,
    data: TariffData,
    options: Mapping[str, Any],
    span: DateRange,
) -> BillCheck:
    """What the meters recorded over *span*, priced under the plan followed now.

    A network plan and a supply plan are priced separately over the same days and added.
    """
    views = [network_view(data), supply_view(data)] if data.pair is not None else [data]
    rules = period_rules(options, data.is_holiday)
    parts = [_range_total(history, view, span, rules) for view in views]
    coverage = min(part[2] for part in parts)
    if coverage < WHOLE_BILL:
        return BillCheck(False, coverage)
    return BillCheck(
        True,
        coverage,
        round(sum((p[0] for p in parts), Decimal(0)), MONEY_PLACES),
        round(parts[0][1], KWH_PLACES),
    )


def difference(billed: Decimal, metered: Decimal) -> tuple[Decimal, Decimal | None]:
    """Billed less metered, and as a percentage of the metered figure (None when that is zero)."""
    gap = billed - metered
    return gap, (None if metered == 0 else round(gap / metered * 100, 1))
