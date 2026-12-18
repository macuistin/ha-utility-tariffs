"""The bills and the saving every sensor reads, priced once for each refresh.

Pricing a bill period walks every half hour in it. Each sensor asked for its own, once for its
value and once for its attributes, so one refresh priced the same period many times. The
coordinator keeps what is asked for here until its listeners are next told to update, which is
whenever energy is booked, the plan is read again or a minute passes.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import price_steps, priced_by_usage

from .bill import bill_so_far, last_bill, next_kwh_price_now, revised_bill_so_far
from .bill_period import period_rules
from .rolling import WindowFigure, cost_over, saving_over, window_span
from .savings import battery_saving, saving_so_far
from .tier import TierPosition, tier_position

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from utility_tariffs_lib.tariff import DateRange, DefinitionSavings, PeriodBill, RevisedBill

    from .coordinator import TariffCoordinator


def bill_now(coordinator: TariffCoordinator) -> PeriodBill | None:
    """The bill so far under the plan followed now, or None with no meter or nothing to price."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        "bill", lambda: bill_so_far(history, coordinator.data, options, dt_util.now())
    )


def import_price_now(coordinator: TariffCoordinator) -> Decimal | None:
    """The price of the next kWh where it depends on the kWh the bill period already holds.

    None when the price of the band is the answer: a tariff with no tier table, one on a price
    feed, or no import meter to count the period's kWh with.
    """
    accountant, data = coordinator.accountant, coordinator.data
    if accountant is None or data.on_a_feed or not priced_by_usage(data.definition.total):
        return None
    history, options = accountant.store.history, coordinator.fuel.options

    def work() -> Decimal | None:
        price = next_kwh_price_now(history, data, options, dt_util.now())
        bill = bill_now(coordinator)
        _LOGGER.debug(
            "Price of the next kWh on %s is %s: %s kWh counted in the bill period from %s",
            data.definition.id, price,
            None if bill is None else sum(bill.import_kwh_by_band.values()),
            None if bill is None else bill.first_day,
        )
        return price

    return coordinator.once("import_price", work)


def tier_now(coordinator: TariffCoordinator) -> TierPosition | None:
    """Where the bill period stands on a tier table, or None when the price has no steps.

    None as well with no import meter, on a price feed, or for a table the steps cannot describe.
    """
    bill = bill_now(coordinator)
    data = coordinator.data
    if bill is None or data.on_a_feed or not priced_by_usage(data.definition.total):
        return None
    now, options = dt_util.now(), coordinator.fuel.options

    def work() -> TierPosition | None:
        steps = price_steps(data.definition, now, period_rules(options, data.is_holiday))
        if steps is None:
            return None
        return tier_position(steps, sum(bill.import_kwh_by_band.values(), Decimal(0)))

    return coordinator.once("tier", work)


def revised_bill_now(coordinator: TariffCoordinator) -> RevisedBill | None:
    """The bill so far in the pieces it was billed in, or None."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        "revised_bill",
        lambda: revised_bill_so_far(history, coordinator.data, options, dt_util.now()),
    )


def last_bill_now(coordinator: TariffCoordinator) -> RevisedBill | None:
    """The bill of the period before this one, or None."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        "last_bill", lambda: last_bill(history, coordinator.data, options, dt_util.now())
    )


def saving_now(coordinator: TariffCoordinator) -> DefinitionSavings | None:
    """The saving this bill period, or None without a house meter."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        "saving", lambda: saving_so_far(history, coordinator.data, options, dt_util.now())
    )


def battery_saving_now(coordinator: TariffCoordinator) -> Decimal | None:
    """The battery's part of the saving this bill period, or None with no saving."""
    accountant, saving = coordinator.accountant, saving_now(coordinator)
    if accountant is None or saving is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        "battery_saving", lambda: battery_saving(history, coordinator.data, options, saving)
    )


def cost_window_now(coordinator: TariffCoordinator, days: int) -> WindowFigure | None:
    """The cost of the last *days* days, or None with no meter."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        f"cost_{days}",
        lambda: cost_over(history, coordinator.data, options, _window(coordinator, days)),
    )


def saving_window_now(coordinator: TariffCoordinator, days: int) -> WindowFigure | None:
    """The saving over the last *days* days, or None with no house meter or no house load."""
    accountant = coordinator.accountant
    if accountant is None:
        return None
    history, options = accountant.store.history, coordinator.fuel.options
    return coordinator.once(
        f"saving_{days}",
        lambda: saving_over(history, coordinator.data, options, _window(coordinator, days)),
    )


def _window(coordinator: TariffCoordinator, days: int) -> DateRange:
    return window_span(coordinator.data, dt_util.now(), days)
