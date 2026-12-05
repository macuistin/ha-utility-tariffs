"""The cost and compensation statistics the Energy dashboard can read."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from utility_tariffs_lib.tariff import SlotEnergy, standing_charge_per_day
from utility_tariffs_lib.tariffstore import StoreError

from custom_components.utility_tariffs import cost_statistics
from custom_components.utility_tariffs.const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY
from custom_components.utility_tariffs.cost_statistics import statistic_id
from custom_components.utility_tariffs.diagnostics import async_get_config_entry_diagnostics
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel
from tests.support.meters import METER, at_hour, book_import, import_meter_setup


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


MIDNIGHT = datetime(2026, 11, 13, tzinfo=timezone.utc)  # Dublin is on UTC in November


async def _rows(hass: HomeAssistant, entry: object, flow: str) -> dict[int, float]:
    """The saved total after each hour of 13 November, by hour."""
    await async_wait_recording_done(hass)
    key = coordinator_of(entry).fuel.store_key
    wanted = statistic_id(key, flow)  # type: ignore[arg-type]
    found = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, MIDNIGHT, MIDNIGHT + timedelta(days=1), {wanted}, "hour",
        None, {"sum"},
    )
    return {
        datetime.fromtimestamp(row["start"], timezone.utc).hour: row["sum"]
        for row in found.get(wanted, [])
    }


async def test_the_cost_of_a_day_is_priced_under_the_plan_with_the_standing_charge(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 1.0, 2, day=13)  # night, 0.15
    book_import(accountant, 3.0, 10, day=13)  # day, 0.30
    coordinator = coordinator_of(entry)
    standing = float(standing_charge_per_day(coordinator.data.definition))

    written = await coordinator.cost_stats.async_rebuild()
    totals = await _rows(hass, entry, "import")

    assert written.hours >= 24
    energy = 0.15 + 0.90
    assert totals[23] == pytest.approx(energy + standing, abs=0.01)
    assert totals[2] == pytest.approx(0.15 + standing * 3 / 24, abs=0.01)
    assert totals[10] > totals[9]  # the running total only grows


async def test_days_before_the_plan_began_in_the_store_do_not_stop_the_later_days(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    """The store holds this plan from 1 November, so a day in October has no price."""
    entry, accountant = await import_meter_setup(hass, freezer)
    early = datetime(2026, 10, 5, 10, tzinfo=timezone.utc)
    accountant.store.record(SlotEnergy(flows={"import": 2.0}), early, early.replace(minute=30))
    book_import(accountant, 3.0, 10, day=13)

    written = await coordinator_of(entry).cost_stats.async_rebuild()
    totals = await _rows(hass, entry, "import")

    assert written.hours >= 24
    assert written.first_day == date(2026, 11, 1)
    assert totals[23] > 0


async def test_export_is_written_as_compensation(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    start = at_hour(12, 13)
    accountant.store.record(
        SlotEnergy(flows={"export": 2.0}), start, start + timedelta(minutes=30)
    )

    await coordinator_of(entry).cost_stats.async_rebuild()
    totals = await _rows(hass, entry, "export")

    assert totals[23] >= 0
    assert totals[12] == pytest.approx(totals[23])


async def test_export_credit_is_a_sensor_when_an_export_meter_is_set(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.meter_out", "20", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(
        hass, DATA, options={CONF_IMPORT_ENERGY: METER, CONF_EXPORT_ENERGY: "sensor.meter_out"}
    )
    coordinator = coordinator_of(entry)
    entity_id = "sensor.electricity_tariff_export_credit_this_bill_period"
    assert coordinator.accountant is not None
    start = at_hour(8, 14)
    coordinator.accountant.store.record(
        SlotEnergy(flows={"export": 2.0}), start, start + timedelta(minutes=30)
    )

    await coordinator.cost_stats.async_rebuild()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert float(state.state) >= 0  # this plan pays nothing for export; the pricing is in test_cost_hours
    assert state.attributes["unit_of_measurement"] == "EUR"


async def test_a_history_before_the_first_revision_still_gives_the_export_credit(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Days the store has no revision for stop the whole-history run, not the bill period."""
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.meter_out", "20", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(
        hass, DATA, options={CONF_IMPORT_ENERGY: METER, CONF_EXPORT_ENERGY: "sensor.meter_out"}
    )
    coordinator = coordinator_of(entry)
    assert coordinator.accountant is not None
    start = at_hour(8, 14)
    coordinator.accountant.store.record(
        SlotEnergy(flows={"export": 2.0}), start, start + timedelta(minutes=30)
    )
    real = cost_statistics.revisions_since
    calls: list[date] = []

    async def refuse_the_whole_history(coordinator: object, first: date, last: date) -> object:
        calls.append(first)
        if len(calls) == 1:  # the run over the whole history
            raise StoreError("no revision is in force on 2026-07-24")
        return await real(coordinator, first, last)  # type: ignore[arg-type]

    monkeypatch.setattr(cost_statistics, "revisions_since", refuse_the_whole_history)

    written = await coordinator.cost_stats.async_rebuild()
    await hass.async_block_till_done()

    assert written.hours == 0
    state = hass.states.get("sensor.electricity_tariff_export_credit_this_bill_period")
    assert state is not None
    assert state.state not in ("unknown", "unavailable")


async def test_a_second_run_does_not_double_the_totals(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 3.0, 10, day=13)
    stats = coordinator_of(entry).cost_stats
    await stats.async_rebuild()
    first = await _rows(hass, entry, "import")

    await stats.async_refresh()
    await stats.async_rebuild()
    second = await _rows(hass, entry, "import")

    assert second == pytest.approx(first)


async def test_no_statistics_are_written_without_any_history(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, _accountant = await import_meter_setup(hass, freezer)

    written = await coordinator_of(entry).cost_stats.async_rebuild()

    assert written.hours == 0
    last = await get_instance(hass).async_add_executor_job(
        get_last_statistics, hass, 1,
        statistic_id(coordinator_of(entry).fuel.store_key, "import"), True, {"sum"},
    )
    assert last == {}


async def test_reloading_the_entry_writes_the_history_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    """Following a different plan reloads the entry, and the whole history is priced again."""
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 3.0, 10, day=13)
    await coordinator_of(entry).cost_stats.async_rebuild()
    before = await _rows(hass, entry, "import")
    assert before
    get_instance(hass).async_clear_statistics(
        [statistic_id(coordinator_of(entry).fuel.store_key, "import")]
    )
    await async_wait_recording_done(hass)
    assert not await _rows(hass, entry, "import")

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    after = await _rows(hass, entry, "import")

    assert after == pytest.approx(before)


def _without_prices_on(coordinator: object, day: date, absent: list[bool]) -> None:
    """Make the price timeline lack *day* while `absent[0]` is true."""
    stats = coordinator.cost_stats  # type: ignore[attr-defined]
    real = stats._price_slots
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)

    async def timeline(first: date, today: date) -> object:
        prices = await real(first, today)
        if prices is None or not absent[0]:
            return prices
        return tuple(p for p in prices if p.end <= start or p.start >= start + timedelta(days=1))

    stats._price_slots = timeline


async def test_a_late_price_is_waited_for_and_the_total_then_matches_a_full_run(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 3.0, 10, day=12)
    book_import(accountant, 1.0, 10, day=13)
    coordinator = coordinator_of(entry)
    absent = [True]
    _without_prices_on(coordinator, date(2026, 11, 12), absent)
    stats = coordinator.cost_stats

    await stats.async_rebuild()

    assert not await _rows(hass, entry, "import")  # nothing past the 12th is written yet
    assert stats.unpriced["import"].kwh == pytest.approx(3.0)
    assert (await stats._store.async_load())["day"] == "2026-11-12"  # the checkpoint waits too

    absent[0] = False
    await stats.async_refresh()
    refreshed = await _rows(hass, entry, "import")
    await stats.async_rebuild()

    assert refreshed
    assert refreshed == pytest.approx(await _rows(hass, entry, "import"))
    assert refreshed[23] >= 3 * 0.30 + 1 * 0.30  # the 12th's energy is in it
    assert not stats.unpriced["import"].half_hours


async def test_a_day_that_never_gets_a_price_is_counted_and_later_days_still_run(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 3.0, 10, day=9)  # older than the wait, never priced
    book_import(accountant, 1.0, 10, day=13)
    coordinator = coordinator_of(entry)
    _without_prices_on(coordinator, date(2026, 11, 9), [True])

    await coordinator.cost_stats.async_rebuild()

    assert (await _rows(hass, entry, "import"))[23] >= 0.30
    report = await async_get_config_entry_diagnostics(hass, entry)
    unpriced = report["fuels"]["electricity"]["coordinator"]["energy_without_price"]
    assert unpriced["import"]["kwh"] == pytest.approx(3.0)
    assert unpriced["import"]["half_hours"] == 1
