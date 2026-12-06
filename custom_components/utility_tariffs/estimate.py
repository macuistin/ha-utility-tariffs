"""The estimated bill of a tariff with no meter, from what the home says it typically uses.

The sums are the library's `estimate_period`. This reads the typical use from the settings.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

from utility_tariffs_lib.tariff import PeriodBill, TypicalUse, estimate_period

from .bill_period import period_rules
from .const import CONF_TYPICAL_AMOUNT, CONF_TYPICAL_PER, DEFAULT_TYPICAL_PER
from .coordinator import TariffData


def typical_use(options: Mapping[str, Any]) -> TypicalUse | None:
    """The typical use in the settings, or None when none is given."""
    amount = options.get(CONF_TYPICAL_AMOUNT)
    if amount is None:
        return None
    return TypicalUse(Decimal(str(amount)), options.get(CONF_TYPICAL_PER, DEFAULT_TYPICAL_PER))


def estimated_bill(
    data: TariffData, options: Mapping[str, Any], typical: TypicalUse, now: datetime
) -> PeriodBill:
    """The whole bill period holding today, under today's prices.

    Raises EstimateRefused when the tariff needs more than a typical use.
    """
    today = now.astimezone(data.definition.timezone).date()
    return estimate_period(data.definition, today, typical, period_rules(options, data.is_holiday))
