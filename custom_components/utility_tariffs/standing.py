"""The standing charge: a day of it, and the period the plan bills it over."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from utility_tariffs_lib.tariff import standing_charge_per_day

if TYPE_CHECKING:
    from .coordinator import TariffData

# The engine spreads a charge made for a month over 30 days, so multiplying back by 30 a month gives
# the amount the bill carries for one full period.
DAYS_PER_MONTH = 30


def standing_charge(data: TariffData) -> Decimal:
    """The fixed charge for a day: both plans' of a network plan and a supply plan."""
    charge = standing_charge_per_day(data.definition)
    return charge if data.pair is None else charge + standing_charge_per_day(data.pair.definition)


def standing_attributes(data: TariffData) -> dict[str, float | int]:
    """The months in a bill period and the standing charge a full period carries."""
    months = data.definition.period_value(data.definition.period.months)
    per_period = standing_charge(data) * DAYS_PER_MONTH * months
    return {
        "billing_period_months": months,
        "per_billing_period": float(round(per_period, 2) if per_period else Decimal(0)),
    }
