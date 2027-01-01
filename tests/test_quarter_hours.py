"""A plan on prices that change every quarter hour, billed on the use of each quarter hour."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import (
    CostBasis,
    HourCost,
    Revision,
    SlotEnergy,
    hourly_costs,
    price_timeline,
)

from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY, DOMAIN
from custom_components.utility_tariffs.device_prices import DayPricer
from custom_components.utility_tariffs.slot_length import half_hours_of
from tests.support.feed import FEED, Feed
from tests.support.fuel import NOON, coordinator_of, setup_fuel
from tests.support.meters import HOUSE, METER, import_meter_setup, set_meter

BILL = "sensor.electricity_tariff_bill_so_far"
FIRST = datetime(2026, 11, 13, 9, tzinfo=timezone.utc)
QUARTERS = ["0.10", "0.30"] * 48
MINUTES = timedelta(minutes=15)


async def _home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Any:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 100.0)
    options = {CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE}
    return coordinator_of(await setup_fuel(hass, FEED, options=options))


def _use(coordinator: Any) -> Any:
    """1 kWh in a quarter hour at 0.10, then 3 kWh in one at 0.30. Half hours would say 0.80."""
    for index, kwh in enumerate((1.0, 3.0)):
        energy = SlotEnergy(flows={"import": kwh, "export": kwh}, loads={"house": kwh})
        start = FIRST + MINUTES * index
        coordinator.accountant.store.record(energy, start, start + MINUTES)
    return coordinator.accountant.store.history.get(FIRST.date())


async def test_the_bill_prices_each_quarter_hour_by_itself(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(date(2026, 11, 1), date(2026, 11, 15), 15, QUARTERS)
    coordinator = await _home(hass, freezer)
    await coordinator.async_read_bill_prices()
    coordinator.async_update_listeners()
    before = float(hass.states.get(BILL).state)

    day = _use(coordinator)
    coordinator.async_update_listeners()
    await hass.async_block_till_done()

    assert day.slot_seconds == 900
    added = float(hass.states.get(BILL).state) - before
    assert added == pytest.approx((1 * 0.10 + 3 * 0.30), abs=0.011)


async def test_the_cost_of_the_hour_and_of_the_devices_agree_with_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(date(2026, 11, 1), date(2026, 11, 15), 15, QUARTERS)
    coordinator = await _home(hass, freezer)
    await coordinator.async_read_bill_prices()
    day = _use(coordinator)
    data, history = coordinator.data, coordinator.accountant.store.history

    pricer = DayPricer(history, data, coordinator.fuel.options, date(2026, 11, 14))
    paid = pricer.prices(day).paid

    assert len(paid) == len(pricer.sold(day)) == 96
    cost = sum(kwh * (price or 0) for kwh, price in zip(day.flows["import"], paid, strict=True))
    assert cost == pytest.approx(1 * 0.10 + 3 * 0.30)

    prices = price_timeline([Revision(date(2026, 11, 1), data.definition)], day.start, day.end,
                            data.series, data.is_holiday)
    hours = hourly_costs([day], "import", CostBasis(prices, Decimal(0), FIRST + timedelta(hours=1)))
    assert hours[-1] == HourCost(FIRST, pytest.approx(cost))


async def test_a_free_half_hour_takes_both_its_quarter_hours_off_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(date(2026, 11, 1), date(2026, 11, 15), 15, QUARTERS)
    coordinator = await _home(hass, freezer)
    await coordinator.async_read_bill_prices()
    before = float(hass.states.get(BILL).state)
    day = _use(coordinator)

    await hass.services.async_call(DOMAIN, "set_price_window", {
        "config_entry_id": coordinator.config_entry.entry_id,
        "start": FIRST.isoformat(), "end": (FIRST + 2 * MINUTES).isoformat(),
    }, blocking=True, return_response=True)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert float(hass.states.get(BILL).state) - before == pytest.approx(0, abs=0.011)
    pricer = DayPricer(
        coordinator.accountant.store.history, coordinator.data, coordinator.fuel.options,
        date(2026, 11, 14),
    )
    paid = pricer.prices(day).paid
    assert paid[35:39] == pytest.approx([0.30, 0.0, 0.0, 0.10])


async def test_the_use_already_kept_by_the_half_hour_is_split_when_prices_change_faster(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, feed: Feed
) -> None:
    feed.publish(date(2026, 11, 1), date(2026, 11, 15))
    coordinator = await _home(hass, freezer)
    assert _use(coordinator).slot_seconds == 1800

    coordinator.accountant.store.history.slot_seconds = 900
    assert _use(coordinator).total("import") == pytest.approx(8.0)


async def test_a_plan_with_fixed_prices_stays_at_half_hours(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    _entry, accountant = await import_meter_setup(hass, freezer)
    assert accountant.store.history.slot_seconds == 1800


def test_quarter_hours_that_wait_are_counted_as_half_hours() -> None:
    assert half_hours_of([FIRST, FIRST + MINUTES, FIRST + 2 * MINUTES]) == 2
    assert half_hours_of([]) == 0
