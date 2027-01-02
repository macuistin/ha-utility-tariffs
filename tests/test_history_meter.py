"""A meter that exists only as a statistic, as Opower and integrations like it write one."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from utility_tariffs_lib.tariff import PeriodRules, price_period

from custom_components.utility_tariffs.const import (
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
)
from custom_components.utility_tariffs.energy_suggest import one_meter_dashboard_meter
from custom_components.utility_tariffs.history_meter import is_history
from custom_components.utility_tariffs.tile import tile_of
from tests.options_support import back_to_menu, configure, open_menu, open_page
from tests.support.fuel import DATA, GAS, NOON, coordinator_of, options_of, setup_fuel
from tests.support.meters import HOUSE, set_meter

OPOWER = "opower:pge_elec_123_energy_consumption"
OPOWER_GAS = "opower:pge_gas_123_energy_consumption"
BILL = "sensor.electricity_tariff_bill_so_far"
HOUR, DAY = timedelta(hours=1), timedelta(days=1)
FLAT = {**DATA, "tariff": "flat", "area": "all"}


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


async def _write(
    hass: HomeAssistant, first: datetime, step: timedelta, rises: list[float],
    statistic: str = OPOWER, unit: str = "kWh", unit_class: str = "energy",
) -> None:
    """Statistics of a meter with no sensor: a rise at each step from *first*."""
    total, rows = 0.0, []
    for number, rise in enumerate(rises):
        total += rise
        rows.append(StatisticData(start=first + number * step, sum=total, state=rise))
    async_add_external_statistics(hass, StatisticMetaData(
        source="opower", statistic_id=statistic, name="Opower", unit_of_measurement=unit,
        unit_class=unit_class, has_sum=True, mean_type=StatisticMeanType.NONE,
    ), rows)
    await async_wait_recording_done(hass)


def _utc(day: int, hour: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, tzinfo=timezone.utc)


async def _pass_an_hour(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(hours=1, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def test_a_statistic_with_no_sensor_is_told_from_a_sensor_by_its_id() -> None:
    assert is_history(OPOWER)
    assert not is_history("sensor.meter")
    assert not is_history(None)


async def test_a_history_gives_a_bill_with_no_sensor(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), HOUR, [1.0] * 48)

    entry = await setup_fuel(hass, FLAT, options={CONF_IMPORT_ENERGY: OPOWER})
    await hass.async_block_till_done(wait_background_tasks=True)

    held = coordinator_of(entry).accountant.store.history.get(date(2026, 11, 11))
    assert held.total("import") == pytest.approx(24.0)
    imported = hass.states.get("sensor.electricity_tariff_import_this_bill_period")
    assert float(imported.state) == pytest.approx(48)
    assert hass.states.get(BILL).attributes["meter_read_to"] == "2026-11-12T00:00:00+00:00"
    assert hass.states.get("sensor.electricity_tariff_cost_rate") is None
    tile = tile_of(hass, coordinator_of(entry))
    assert (tile["late"], tile["powers"], tile["cost_today"]) == (True, {}, None)


async def test_a_day_that_comes_later_is_added_within_the_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), DAY, [24.0, 24.0])
    entry = await setup_fuel(hass, FLAT, options={CONF_IMPORT_ENERGY: OPOWER})
    await hass.async_block_till_done(wait_background_tasks=True)
    history = coordinator_of(entry).accountant.store.history
    assert history.get(date(2026, 11, 12)) is None

    await _write(hass, _utc(10), DAY, [24.0, 12.0, 36.0])  # and the 11th is corrected
    await _pass_an_hour(hass, freezer)

    assert history.get(date(2026, 11, 11)).total("import") == pytest.approx(12.0)
    assert history.get(date(2026, 11, 12)).total("import") == pytest.approx(36.0)


async def test_nothing_is_filled_again_while_the_statistics_stay_the_same(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), HOUR, [1.0] * 24)
    entry = await setup_fuel(hass, FLAT, options={CONF_IMPORT_ENERGY: OPOWER})
    accountant = coordinator_of(entry).accountant

    assert await accountant.async_has_news()
    assert not await accountant.async_has_news()


async def test_the_days_not_given_yet_are_still_to_come_on_the_projected_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(1), DAY, [24.0] * 11)  # nothing yet for the 12th to the 14th

    entry = await setup_fuel(hass, FLAT, options={CONF_IMPORT_ENERGY: OPOWER})
    await hass.async_block_till_done(wait_background_tasks=True)

    coordinator = coordinator_of(entry)
    one_day = price_period(
        coordinator.accountant.store.history, coordinator.data.definition, date(2026, 11, 2),
        PeriodRules(since=date(2026, 11, 2)),
    )
    projected = hass.states.get(BILL).attributes["projected_bill"]
    assert projected == pytest.approx(30 * float(one_day.priced.total), abs=0.05)


async def test_a_sensor_beside_a_history_is_read_from_its_statistics_too(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    """A half hour booked live would stop the late import from being filled."""
    freezer.move_to(NOON)
    await _write(hass, _utc(10), HOUR, [1.0] * 24)
    set_meter(hass, HOUSE, 10.0)
    entry = await setup_fuel(
        hass, FLAT, options={CONF_IMPORT_ENERGY: OPOWER, CONF_HOUSE_ENERGY: HOUSE}
    )

    set_meter(hass, HOUSE, 12.0)
    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    accountant = coordinator_of(entry).accountant
    assert accountant.power_kw(CONF_HOUSE_ENERGY) is None
    assert accountant.store.history.get(date(2026, 11, 14)) is None


async def test_a_history_is_chosen_in_its_own_box_and_kept_as_the_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), HOUR, [1.0] * 24)
    entry = await setup_fuel(hass, FLAT)

    await configure(hass, entry.entry_id, meters={"import_history": OPOWER})
    await hass.async_block_till_done(wait_background_tasks=True)

    assert options_of(entry)[CONF_IMPORT_ENERGY] == OPOWER
    assert "import_history" not in options_of(entry)
    page = await _open(hass, entry.entry_id, "meters")
    assert _suggested(page)["import_history"] == OPOWER
    assert _suggested(page)[CONF_IMPORT_ENERGY] is None


@pytest.mark.parametrize(("typed", "errors"), [
    pytest.param({CONF_IMPORT_ENERGY: "sensor.meter_in", "import_history": OPOWER},
                 {"import_history": "meter_and_history"}, id="both"),
    pytest.param({"import_history": "opower:unknown"},
                 {"import_history": "history_unreadable"}, id="no such statistic"),
    pytest.param({"import_history": OPOWER_GAS},
                 {"import_history": "history_unreadable"}, id="gas by volume for electricity"),
])
async def test_a_history_that_cannot_be_the_meter_is_refused(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    typed: dict[str, str], errors: dict[str, str],
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), HOUR, [1.0] * 24)
    await _write(hass, _utc(10), DAY, [1.0], OPOWER_GAS, "CCF", "volume")
    entry = await setup_fuel(hass, FLAT)

    page = await _open(hass, entry.entry_id, "meters")
    page = await hass.config_entries.options.async_configure(page["flow_id"], typed)

    assert page["errors"] == errors
    assert _suggested(page)["import_history"] == typed["import_history"]


async def test_a_gas_history_by_volume_asks_what_a_cubic_metre_holds(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), DAY, [1.0, 1.0], OPOWER_GAS, "CCF", "volume")
    entry = await setup_fuel(hass, GAS)

    page = await _open(hass, entry.entry_id, "meters_gas")
    page = await hass.config_entries.options.async_configure(
        page["flow_id"], {"import_history": OPOWER_GAS}
    )
    assert page["errors"] == {"base": "gas_needs_factor"}
    page = await hass.config_entries.options.async_configure(
        page["flow_id"], {"import_history": OPOWER_GAS, "kwh_per_m3": 11.0}
    )
    page = await back_to_menu(hass, page)
    await hass.config_entries.options.async_configure(page["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done(wait_background_tasks=True)

    held = coordinator_of(entry, "gas").accountant.store.history.get(date(2026, 11, 10))
    assert held.total("import") == pytest.approx(2.8317 * 11.0, abs=0.01)


async def test_a_gas_history_by_volume_takes_the_heating_value_of_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    await _write(hass, _utc(10), DAY, [1.0, 1.0], OPOWER_GAS, "m³", "volume")
    entry = await setup_fuel(hass, GAS)

    page = await _open(hass, entry.entry_id, "meters_gas")
    page = await hass.config_entries.options.async_configure(
        page["flow_id"], {"import_history": OPOWER_GAS, "heating_value": 36.0}
    )
    assert not page.get("errors")
    page = await back_to_menu(hass, page)
    await hass.config_entries.options.async_configure(page["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done(wait_background_tasks=True)

    held = coordinator_of(entry, "gas").accountant.store.history.get(date(2026, 11, 10))
    assert held.total("import") == pytest.approx(10.0, abs=0.01)


@pytest.mark.parametrize(("unit", "unit_class", "expected"), [
    ("CCF", "volume", {CONF_IMPORT_ENERGY: OPOWER_GAS}),
    ("L", "volume", {}),
])
async def test_the_gas_history_of_the_energy_dashboard_is_suggested(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, unit: str, unit_class: str,
    expected: dict[str, str],
) -> None:
    await _write(hass, _utc(10), DAY, [1.0], OPOWER_GAS, unit, unit_class)

    async def manager(_hass: HomeAssistant) -> Any:
        sources = [{"type": "gas", "stat_energy_from": OPOWER_GAS}]
        return SimpleNamespace(data={"energy_sources": sources})

    monkeypatch.setattr("homeassistant.components.energy.data.async_get_manager", manager)

    assert await one_meter_dashboard_meter(hass, "gas") == expected


async def _open(hass: HomeAssistant, entry_id: str, page: str) -> dict[str, Any]:
    menu = await open_menu(hass, entry_id)
    return await open_page(hass, menu["flow_id"], page)


def _suggested(page: dict[str, Any]) -> dict[str, Any]:
    fields = page["data_schema"].schema
    return {str(key): key.description["suggested_value"] for key in fields if key.description}
