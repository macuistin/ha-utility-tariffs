"""The saving this bill period, from the whole home's energy use and the battery."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from utility_tariffs_lib.tariff import SlotHistory

from custom_components.utility_tariffs.const import (
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_SOC,
    CONF_BATTERY_WEAR,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
)
from custom_components.utility_tariffs.savings import battery_of, opening_charge
from tests.options_support import configure
from tests.support.fuel import NOON, coordinator_of, options_of, setup_fuel, state_of
from tests.support.meters import HOUSE, METER, pass_minute, set_meter

SOC = "sensor.battery_charge"
DISCHARGE = "sensor.battery_out"
CHARGE = "sensor.battery_in"
SAVING = "sensor.electricity_tariff_savings_this_bill_period"
SHARE = "sensor.electricity_tariff_savings_share_this_bill_period"
DUBLIN = ZoneInfo("Europe/Dublin")


async def test_no_savings_sensor_without_a_house_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    assert hass.states.get(SAVING) is None


async def test_the_saving_is_the_grid_energy_the_system_avoided(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    assert hass.states.get(SAVING).state == "unknown"  # nothing recorded yet

    set_meter(hass, METER, 100.5)  # half a kWh from the grid ...
    set_meter(hass, HOUSE, 51.0)  # ... of one used, so half came from solar or the battery
    await pass_minute(hass, freezer)

    state = hass.states.get(SAVING)
    assert state is not None
    assert float(state.state) == pytest.approx(0.15)  # half a kWh at the day price
    assert state.attributes["bill_difference"] == pytest.approx(0.15)
    assert state.attributes["unit_of_measurement"] == "EUR"


async def test_the_share_is_the_saving_over_the_bill_without_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)

    saving = hass.states.get(SAVING)
    share = hass.states.get(SHARE)

    assert saving is not None
    assert share is not None
    expected = 100 * float(saving.state) / saving.attributes["bill_without_system"]
    assert float(share.state) == pytest.approx(expected, abs=0.05)
    assert share.attributes["unit_of_measurement"] == "%"
    assert share.attributes["days_covered"] == 1
    assert share.attributes["days_in_period"] >= 1


async def test_the_share_is_unknown_before_anything_is_recorded(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})

    assert hass.states.get(SHARE).state == "unknown"  # type: ignore[union-attr]


async def test_a_battery_that_lost_charge_takes_its_value_off(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:29:30+00:00")
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    hass.states.async_set(SOC, "60", {"unit_of_measurement": "%"})
    options = {
        CONF_IMPORT_ENERGY: METER,
        CONF_HOUSE_ENERGY: HOUSE,
        CONF_BATTERY_SOC: SOC,
        CONF_BATTERY_CAPACITY: 10.0,
        CONF_BATTERY_WEAR: 0.0,
    }
    await setup_fuel(hass, options=options)

    set_meter(hass, METER, 100.1)
    set_meter(hass, HOUSE, 50.1)
    hass.states.async_set(SOC, "50", {"unit_of_measurement": "%"})
    await pass_minute(hass, freezer)
    await pass_minute(hass, freezer)

    attributes = hass.states.get(SAVING).attributes
    # Ten percent of 10 kWh is gone, valued at the night price, the cheapest band.
    assert attributes["stored_energy_value"] == pytest.approx(-0.15)
    held = [row for row in attributes["rows"] if row["line"] == "Energy held in the battery"]
    assert [(row["paid"], row["saved"]) for row in held] == [(None, pytest.approx(-0.15))]
    assert float(state_of(hass, "savings_this_bill_period")) == pytest.approx(-0.15)


async def test_the_saving_is_split_between_solar_and_the_battery(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    set_meter(hass, DISCHARGE, 10.0)
    set_meter(hass, CHARGE, 20.0)
    options = {
        CONF_IMPORT_ENERGY: METER,
        CONF_HOUSE_ENERGY: HOUSE,
        CONF_BATTERY_DISCHARGE_ENERGY: DISCHARGE,
        CONF_BATTERY_CHARGE_ENERGY: CHARGE,
    }
    await setup_fuel(hass, options=options)

    set_meter(hass, METER, 100.5)  # half a kWh from the grid
    set_meter(hass, HOUSE, 51.0)  # of one used
    set_meter(hass, DISCHARGE, 10.2)  # and the battery gave 0.2 kWh of the rest
    await pass_minute(hass, freezer)

    total = float(hass.states.get(SAVING).state)  # type: ignore[union-attr]
    battery = float(state_of(hass, "battery_savings_this_bill_period"))
    solar = float(state_of(hass, "solar_savings_this_bill_period"))
    assert battery == pytest.approx(0.06)  # 0.2 kWh at the day price
    assert solar == pytest.approx(0.09)
    assert solar + battery == pytest.approx(total)


async def test_grid_energy_that_charged_the_battery_is_taken_off_its_saving(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    set_meter(hass, DISCHARGE, 10.0)
    set_meter(hass, CHARGE, 20.0)
    options = {
        CONF_IMPORT_ENERGY: METER,
        CONF_HOUSE_ENERGY: HOUSE,
        CONF_BATTERY_DISCHARGE_ENERGY: DISCHARGE,
        CONF_BATTERY_CHARGE_ENERGY: CHARGE,
    }
    await setup_fuel(hass, options=options)

    set_meter(hass, METER, 101.5)  # 1.5 kWh from the grid
    set_meter(hass, HOUSE, 50.5)  # half a kWh used
    set_meter(hass, DISCHARGE, 10.2)  # 0.2 kWh given back
    set_meter(hass, CHARGE, 21.0)  # and 1 kWh put in
    await pass_minute(hass, freezer)

    battery = float(state_of(hass, "battery_savings_this_bill_period"))
    # Without the battery 0.3 kWh would be imported, not 1.5, so it cost the home money.
    assert battery < 0


async def test_no_split_without_a_battery_charge_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    set_meter(hass, DISCHARGE, 10.0)
    options = {
        CONF_IMPORT_ENERGY: METER,
        CONF_HOUSE_ENERGY: HOUSE,
        CONF_BATTERY_DISCHARGE_ENERGY: DISCHARGE,
    }
    await setup_fuel(hass, options=options)

    assert hass.states.get("sensor.electricity_tariff_battery_savings_this_bill_period") is None
    assert hass.states.get("sensor.electricity_tariff_solar_savings_this_bill_period") is None


def test_the_opening_charge_is_the_last_reading_before_the_period() -> None:
    history = SlotHistory(DUBLIN)
    for day, percent in ((date(2026, 10, 28), 30.0), (date(2026, 10, 29), 45.0)):
        history.record_soc(datetime(day.year, day.month, day.day, 12, tzinfo=DUBLIN), percent)
    history.record_soc(datetime(2026, 11, 2, 12, tzinfo=DUBLIN), 80.0)

    assert opening_charge(history, date(2026, 11, 1), date(2026, 11, 3)) == 45.0


def test_with_no_reading_before_the_period_the_first_one_inside_it_is_used() -> None:
    history = SlotHistory(DUBLIN)
    history.record_soc(datetime(2026, 11, 2, 9, tzinfo=DUBLIN), 80.0)
    history.record_soc(datetime(2026, 11, 2, 15, tzinfo=DUBLIN), 60.0)

    assert opening_charge(history, date(2026, 11, 1), date(2026, 11, 3)) == 80.0
    assert opening_charge(SlotHistory(DUBLIN), date(2026, 11, 1), date(2026, 11, 3)) is None


def test_a_battery_needs_a_size() -> None:
    assert battery_of({}, 50.0) is None
    assert battery_of({CONF_BATTERY_CAPACITY: 10.0}, None) is not None
    battery = battery_of({CONF_BATTERY_CAPACITY: 10.0, CONF_BATTERY_WEAR: 0.02}, 50.0)
    assert battery is not None
    assert (battery.capacity_kwh, battery.soc_before_pct, battery.wear_per_kwh) == (
        10.0,
        50.0,
        0.02,
    )


async def test_the_options_flow_keeps_the_battery_settings(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    await configure(
        hass,
        entry.entry_id,
        meters={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE},
        battery={CONF_BATTERY_SOC: SOC, CONF_BATTERY_CAPACITY: 9.5, CONF_BATTERY_WEAR: 0.0},
    )

    await hass.async_block_till_done()  # the reload the save schedules
    assert options_of(entry) == {
        CONF_IMPORT_ENERGY: METER,
        CONF_HOUSE_ENERGY: HOUSE,
        CONF_BATTERY_SOC: SOC,
        CONF_BATTERY_CAPACITY: 9.5,
        CONF_BATTERY_WEAR: 0.0,
    }
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_the_lines_compare_what_was_paid_with_what_the_grid_would_have_charged(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)

    attributes = hass.states.get(SAVING).attributes  # type: ignore[union-attr]
    lines = attributes["lines"]

    assert lines
    for line in lines:
        assert line["saved"] == pytest.approx(line["would_have_paid"] - line["paid"])
    added = [line for line in lines if not line["included"]]
    assert any(line["included"] for line in lines)  # the plan's prices include VAT
    assert sum(line["paid"] for line in added) == pytest.approx(attributes["bill_so_far"])
    assert sum(line["would_have_paid"] for line in added) == pytest.approx(
        attributes["bill_without_system"]
    )


async def test_the_rows_add_up_to_the_saving(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)

    state = hass.states.get(SAVING)
    assert state is not None
    *rows, total = state.attributes["rows"]

    assert total["line"] == "Total"
    assert total["total"] is True
    assert total["saved"] == pytest.approx(float(state.state))
    assert total["paid"] == pytest.approx(state.attributes["bill_so_far"])
    assert sum(row["saved"] for row in rows) == pytest.approx(total["saved"])
    assert sum(row["paid"] for row in rows) == pytest.approx(total["paid"])


async def test_the_daily_series_prices_each_day_on_its_own(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)

    attributes = hass.states.get(SAVING).attributes  # type: ignore[union-attr]
    (today,) = attributes["daily"]

    assert today["date"] == "2026-11-14"
    assert today["saved"] == pytest.approx(attributes["bill_difference"])
    assert today["would_have_paid"] - today["paid"] == pytest.approx(today["saved"])


async def test_the_lines_and_days_are_not_kept_in_the_history(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from custom_components.utility_tariffs.savings_sensor import SavingsSensor

    assert {"lines", "rows", "daily"} <= SavingsSensor._unrecorded_attributes


async def test_savings_split_entities_left_over_without_the_meters_are_removed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    options = {CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE}
    entry = await setup_fuel(hass, options=options)
    registry = er.async_get(hass)
    key = coordinator_of(entry).fuel.key
    for name in ("solar_savings_this_period", "battery_savings_this_period"):
        registry.async_get_or_create("sensor", "utility_tariffs", f"{key}_{name}", config_entry=entry)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    for name in ("solar_savings_this_period", "battery_savings_this_period"):
        assert registry.async_get_entity_id("sensor", "utility_tariffs", f"{key}_{name}") is None
