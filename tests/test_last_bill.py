"""The last bill: the period before this one, to set the bill so far against."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotEnergy

from tests.test_cheap_share import _book, _meter_setup
from tests.test_sensor import _coordinator

LAST_BILL = "sensor.electricity_tariff_last_bill"


async def test_the_last_bill_is_unknown_until_the_history_holds_a_day_of_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _meter_setup(hass, freezer)

    state = hass.states.get(LAST_BILL)

    assert state is not None
    assert state.state == "unknown"


async def test_the_last_bill_prices_the_whole_period_before_this_one(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _meter_setup(hass, freezer)  # 14 November
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    _book(accountant, 9.0, 10, day=5)  # this period, so not in the last bill
    _coordinator(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(LAST_BILL)

    assert state is not None
    assert float(state.state) > 0
    assert state.attributes["period_start"] == "2026-10-01"
    assert state.attributes["period_end"] == "2026-10-31"
    assert state.attributes["import_kwh"] == 4.0
    assert state.attributes["days_in_period"] == 31
    assert state.attributes["lines"]


async def test_the_last_bill_lists_each_recorded_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await _meter_setup(hass, freezer)
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    _coordinator(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(LAST_BILL)

    assert state is not None
    [row] = state.attributes["days"]
    assert row["date"] == "2026-10-20"
    assert row["total"] > 0
    assert set(row["lines"]) == {line["line"] for line in state.attributes["lines"]}
