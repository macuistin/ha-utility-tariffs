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
from custom_components.utility_tariffs.cost_statistics import (
    MAX_HOLD_DAYS,
    _checkpoint_day,
    statistic_id,
)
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
    assert float(state.state) >= 0  # this plan pays nothing for export; the pricing is tested in the library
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

    async def refuse_the_whole_history(
        coordinator: object, first: date, last: date, plan: object = None
    ) -> object:
        calls.append(first)
        if len(calls) == 1:  # the run over the whole history
            raise StoreError("no revision is in force on 2026-07-24")
        return await real(coordinator, first, last, plan)  # type: ignore[arg-type]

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


TODAY = date(2026, 11, 13)


def test_the_checkpoint_is_yesterday_when_no_price_is_missing() -> None:
    assert _checkpoint_day(TODAY, [], {date(2026, 11, 12)}) == date(2026, 11, 12)


def test_the_checkpoint_waits_at_the_first_recent_day_with_energy_and_no_price() -> None:
    missing = [date(2026, 11, 9), date(2026, 11, 11)]
    recorded = {date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 11)}

    assert _checkpoint_day(TODAY, missing, recorded) == date(2026, 11, 9)


def test_a_day_with_no_recorded_energy_does_not_hold_the_checkpoint() -> None:
    assert _checkpoint_day(TODAY, [date(2026, 11, 10)], {date(2026, 11, 11)}) == date(2026, 11, 12)


def test_a_day_that_never_gets_a_price_stops_holding_the_checkpoint() -> None:
    old = TODAY - timedelta(days=MAX_HOLD_DAYS + 1)

    assert _checkpoint_day(TODAY, [old], {old}) == date(2026, 11, 12)


def test_today_missing_its_prices_does_not_move_the_checkpoint() -> None:
    assert _checkpoint_day(TODAY, [TODAY], {TODAY}) == date(2026, 11, 12)


async def test_a_refresh_after_a_late_price_day_reprices_it(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 3.0, 10, day=13)
    stats = coordinator_of(entry).cost_stats
    freezer.move_to(datetime(2026, 11, 15, 12, tzinfo=timezone.utc))
    real = stats._price_slots
    late = [date(2026, 11, 13)]

    async def without_prices(
        first: date, today: date
    ) -> tuple[tuple[object, ...], list[date], list[object]]:
        _prices, _missing, revisions = await real(first, today)  # type: ignore[misc]
        return (), late, revisions

    monkeypatch.setattr(stats, "_price_slots", without_prices)
    written = await stats.async_rebuild()
    assert written.unpriced_kwh == pytest.approx(3.0)

    monkeypatch.undo()
    await stats.async_refresh()
    repriced = await _rows(hass, entry, "import")

    assert repriced[10] > 0
