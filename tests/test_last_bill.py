"""The last bill: the period before this one, to set the bill so far against."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.last_bill_sensor import per_day_of, with_days
from tests.support.fuel import coordinator_of
from tests.support.meters import book_import, import_meter_setup

LAST_BILL = "sensor.electricity_tariff_last_bill"


async def test_the_last_bill_is_unknown_until_the_history_holds_a_day_of_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await import_meter_setup(hass, freezer)

    state = hass.states.get(LAST_BILL)

    assert state is not None
    assert state.state == "unknown"


async def test_the_last_bill_prices_the_whole_period_before_this_one(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)  # 14 November
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    book_import(accountant, 9.0, 10, day=5)  # this period, so not in the last bill
    coordinator_of(entry).async_update_listeners()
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
    entry, accountant = await import_meter_setup(hass, freezer)
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(LAST_BILL)

    assert state is not None
    [row] = state.attributes["days"]
    assert row["date"] == "2026-10-20"
    assert row["total"] > 0
    assert set(row["lines"]) == {line["line"] for line in state.attributes["lines"]}


async def test_the_last_bill_lists_each_earlier_bill_the_oldest_first(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)  # 14 November
    for month, kwh in ((8, 2.0), (9, 3.0), (10, 4.0)):
        start = datetime(2026, month, 20, 10, tzinfo=timezone.utc)
        accountant.store.record(SlotEnergy(flows={"import": kwh}), start, start.replace(minute=30))
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(LAST_BILL)

    assert state is not None
    bills = state.attributes["bills"]
    assert [bill["period_start"] for bill in bills] == ["2026-08-01", "2026-09-01", "2026-10-01"]
    assert [bill["import_kwh"] for bill in bills] == [2.0, 3.0, 4.0]
    assert bills[-1]["total"] == round(float(state.state), 2)


async def test_the_earlier_bills_stop_at_a_period_the_history_does_not_hold(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    for month in (8, 10):
        start = datetime(2026, month, 20, 10, tzinfo=timezone.utc)
        accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(LAST_BILL)

    assert state is not None
    assert [bill["period_start"] for bill in state.attributes["bills"]] == ["2026-10-01"]


def _bill(total: float, coverage: float, plan: str = "Plan") -> dict[str, object]:
    return {"total": total, "days_priced": 30, "coverage": coverage, "plan": plan}


def test_a_whole_bill_has_its_cost_a_day_and_a_part_bill_has_none() -> None:
    bills = with_days([_bill(90.0, 1.0), _bill(60.0, 0.5), _bill(120.0, 0.96, "Other")])

    assert [bill["whole"] for bill in bills] == [True, False, True]
    assert [bill["per_day"] for bill in bills] == [3.0, None, 4.0]
    assert [bill["new_plan"] for bill in bills] == [False, False, True]
    assert per_day_of(bills) == {"cost": 3.5, "days": 60}


def test_no_cost_a_day_when_no_bill_is_whole() -> None:
    assert per_day_of(with_days([_bill(60.0, 0.5)])) is None


async def test_part_bills_say_so_on_the_sensor(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    start = datetime(2026, 10, 20, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(LAST_BILL)

    assert state is not None
    assert [bill["whole"] for bill in state.attributes["bills"]] == [False]
    assert state.attributes["bills_per_day"] is None
