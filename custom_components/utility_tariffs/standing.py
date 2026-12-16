"""The standing charge in the period the plan bills it, beside the daily figure the sensor shows."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from utility_tariffs_lib.tariff import standing_charge_per_day

if TYPE_CHECKING:
    from utility_tariffs_lib.tariff import TariffDefinition

# The engine spreads a charge made for a month over 30 days, so multiplying back by 30 a month gives
# the amount the bill carries for one full period.
DAYS_PER_MONTH = 30


def standing_attributes(definition: TariffDefinition) -> dict[str, float | int]:
    """The months in a bill period and the standing charge a full period carries."""
    months = definition.period_value(definition.period.months)
    per_period = standing_charge_per_day(definition) * DAYS_PER_MONTH * months
    return {
        "billing_period_months": months,
        "per_billing_period": float(round(per_period, 2) if per_period else Decimal(0)),
    }
