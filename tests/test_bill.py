"""The bill so far, priced from the energy the user's own meters count."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from utility_tariffs_lib.tariff import PeriodRules, price_period

from custom_components.utility_tariffs.const import (
    CONF_EXPORT_ENERGY,
    CONF_IMPORT_ENERGY,
    CONF_MAX_METER_KW,
    DOMAIN,
)
from custom_components.utility_tariffs.diagnostics import async_get_config_entry_diagnostics
from custom_components.utility_tariffs.energy_store import storage_key
from tests.options_support import configure
from tests.support.fuel import NOON, coordinator_of, options_of, setup_fuel, state_of, subentry_id
from tests.support.meters import METER, book_import, import_meter_setup, pass_minute, set_meter

EXPORT_METER = "sensor.meter_out"


async def _setup_with_meters(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, EXPORT_METER, 20.0)
    entry = await setup_fuel(
        hass, options={CONF_IMPORT_ENERGY: METER, CONF_EXPORT_ENERGY: EXPORT_METER}
    )
    assert options_of(entry)[CONF_IMPORT_ENERGY] == METER


async def test_no_bill_sensors_without_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert hass.states.get("sensor.electricity_tariff_bill_so_far") is None


async def test_the_import_the_meter_counts_is_priced_into_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)
    before = float(state_of(hass, "bill_so_far"))

    set_meter(hass, METER, 101.0)
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "import_this_bill_period")) == 1.0
    assert float(state_of(hass, "bill_so_far")) > before


async def test_a_meter_in_watt_hours_is_converted(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100000.0, "Wh")
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    set_meter(hass, METER, 100500.0, "Wh")
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "import_this_bill_period")) == 0.5


async def test_export_is_credited(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)
    before = float(state_of(hass, "bill_so_far"))

    set_meter(hass, EXPORT_METER, 22.0)
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "bill_so_far")) <= before


async def test_the_cost_rate_is_the_power_at_the_price_in_force(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)
    assert state_of(hass, "cost_rate") == "unknown"  # one reading is not a power

    for step in range(1, 5):
        set_meter(hass, METER, 100.0 + 0.05 * step)  # 3 kW
        await pass_minute(hass, freezer)

    state = hass.states.get("sensor.electricity_tariff_cost_rate")
    assert state is not None
    assert state.attributes["import_power_kw"] == pytest.approx(3.0, abs=0.01)
    price = state.attributes["import_price"]
    assert float(state.state) == pytest.approx(3.0 * price, abs=0.01)
    assert state.attributes["unit_of_measurement"] == "EUR/h"


async def test_the_unit_and_period_are_on_the_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    assert state.attributes["unit_of_measurement"] == "EUR"
    assert state.attributes["period_start"] <= "2026-11-14" < state.attributes["next_period_start"]


async def test_the_options_flow_saves_and_clears_the_meters(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    await configure(
        hass, entry.entry_id, meters={CONF_IMPORT_ENERGY: METER, CONF_EXPORT_ENERGY: EXPORT_METER}
    )
    await hass.async_block_till_done()  # the reload the save schedules
    assert options_of(entry) == {CONF_IMPORT_ENERGY: METER, CONF_EXPORT_ENERGY: EXPORT_METER}

    await configure(hass, entry.entry_id, meters={})
    assert options_of(entry) == {}
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_the_history_survives_a_restart_and_goes_with_the_plan(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    hass_storage: dict[str, Any],
) -> None:
    await _setup_with_meters(hass, freezer)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    set_meter(hass, METER, 101.0)
    await pass_minute(hass, freezer)
    assert await hass.config_entries.async_unload(entry.entry_id)
    key = storage_key(subentry_id(entry))
    assert hass_storage[key]["data"]["days"]

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(state_of(hass, "import_this_bill_period")) == 1.0

    await hass.config_entries.async_remove(entry.entry_id)
    assert key not in hass_storage


@pytest.mark.parametrize("days", [["not a day", 7], 5])
async def test_an_unreadable_saved_history_starts_fresh(
    days: object,
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    hass_storage: dict[str, Any],
) -> None:
    freezer.move_to(NOON)
    hass_storage[storage_key("fixed")] = {
        "version": 1,
        "key": storage_key("fixed"),
        "data": {"days": days},
    }
    set_meter(hass, METER, 1.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER}, entry_id="fixed")

    assert float(state_of(hass, "import_this_bill_period")) == 0.0


async def test_the_bill_dates_the_user_sets_replace_the_tariffs(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)  # 14 November
    set_meter(hass, METER, 100.0)
    await setup_fuel(
        hass,
        options={
            CONF_IMPORT_ENERGY: METER,
            "bill_start_day": 10,
            "bill_months": 2,
            "bill_start_month": 1,
        },
    )

    attributes = hass.states.get("sensor.electricity_tariff_bill_so_far").attributes
    assert attributes["period_start"] == "2026-11-10"
    assert attributes["next_period_start"] == "2027-01-10"
    assert attributes["days_in_period"] == 61


async def test_without_set_dates_the_tariffs_own_apply(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    attributes = hass.states.get("sensor.electricity_tariff_bill_so_far").attributes
    assert attributes["period_start"] == "2026-11-01"
    assert attributes["next_period_start"] == "2026-12-01"


async def test_the_bill_splits_the_energy_and_its_cost_by_band(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 2.0, 10, day=13)
    book_import(accountant, 3.0, 3, day=13)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    attributes = hass.states.get("sensor.electricity_tariff_bill_so_far").attributes

    bands = attributes["bands"]
    assert [row["band"] for row in bands]
    assert all(set(row) == {"band", "kwh", "cost"} for row in bands)
    assert sum(row["kwh"] for row in bands) > 0
    assert all(row["cost"] is not None for row in bands)


async def test_a_jump_no_supply_could_deliver_is_not_billed_and_is_reported(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)
    before = float(state_of(hass, "bill_so_far"))

    set_meter(hass, METER, 5000.0)
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "import_this_bill_period")) == 0.0
    assert float(state_of(hass, "bill_so_far")) == before
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "meter_readings_left_out")
    assert issue is not None
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["meter"] == METER


async def test_the_repair_clears_a_day_after_the_last_bad_reading(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)
    set_meter(hass, METER, 5000.0)
    await pass_minute(hass, freezer)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "meter_readings_left_out") is not None

    freezer.tick(timedelta(hours=25))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert ir.async_get(hass).async_get_issue(DOMAIN, "meter_readings_left_out") is None


async def test_a_negative_reading_is_not_booked_as_use(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)

    set_meter(hass, METER, -3.0)
    await pass_minute(hass, freezer)
    set_meter(hass, METER, 100.4)
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "import_this_bill_period")) == 0.0


async def test_a_reset_is_not_booked_and_raises_no_repair(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)

    set_meter(hass, METER, 2.0)
    await pass_minute(hass, freezer)
    set_meter(hass, METER, 2.5)
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "import_this_bill_period")) == 0.5
    assert ir.async_get(hass).async_get_issue(DOMAIN, "meter_readings_left_out") is None


async def test_the_limit_in_the_options_decides_what_is_too_large(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_MAX_METER_KW: 6.0})

    set_meter(hass, METER, 100.2)  # 12 kW for the minute
    await pass_minute(hass, freezer)

    assert float(state_of(hass, "import_this_bill_period")) == 0.0


async def test_diagnostics_list_what_was_left_out(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _setup_with_meters(hass, freezer)
    set_meter(hass, METER, 5000.0)
    await pass_minute(hass, freezer)
    [entry] = hass.config_entries.async_entries(DOMAIN)

    report = await async_get_config_entry_diagnostics(hass, entry)

    [row] = report["fuels"]["electricity"]["coordinator"]["meter_readings_left_out"]
    assert (row["meter"], row["reason"], row["kwh"]) == (CONF_IMPORT_ENERGY, "too_large", 4900.0)
    assert METER not in str(report)


async def test_the_bill_lists_each_line_it_paid(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})
    set_meter(hass, METER, 112.0)
    await pass_minute(hass, freezer)

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    lines = state.attributes["lines"]
    assert lines
    assert sum(line["paid"] for line in lines if not line["included"]) == pytest.approx(float(state.state), abs=0.01)


async def test_the_projection_is_the_bill_so_far_plus_the_recent_pace_for_the_days_left(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    for day in (12, 13):
        book_import(accountant, 5.0, 10, day=day)  # two whole days at the same pace
    book_import(accountant, 2.0, 10, day=14)  # today, not yet whole
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    assert state.attributes["days_left"] == 16
    history = accountant.store.history
    definition = coordinator_of(entry).data.definition
    one_day = price_period(history, definition, date(2026, 11, 12), PeriodRules(since=date(2026, 11, 12)))
    expected = float(state.state) + 16 * float(one_day.priced.total)
    assert state.attributes["projected_bill"] == pytest.approx(expected, abs=0.01)


async def test_there_is_no_projection_before_a_whole_day_is_recorded(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 2.0, 10, day=14)  # only today
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    assert state.attributes["projected_bill"] is None


async def test_a_period_split_in_two_pieces_adds_up_to_the_same_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from dataclasses import replace

    from utility_tariffs_lib.tariff import Revision

    await _setup_with_meters(hass, freezer)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    coordinator = coordinator_of(entry)
    set_meter(hass, METER, 103.0)
    await pass_minute(hass, freezer)
    whole = hass.states.get("sensor.electricity_tariff_bill_so_far")
    assert whole is not None
    data = coordinator.data
    first = date.fromisoformat(whole.attributes["period_start"])
    coordinator.data = replace(
        data,
        period_revisions=(
            Revision(first, data.definition),
            Revision(first + timedelta(days=1), data.definition),
        ),
    )

    await pass_minute(hass, freezer)

    split = hass.states.get("sensor.electricity_tariff_bill_so_far")
    assert split is not None
    assert float(split.state) == pytest.approx(float(whole.state), abs=0.01)
    assert split.attributes["period_start"] == whole.attributes["period_start"]
    lines = [line for line in split.attributes["lines"] if not line["included"]]
    assert sum(line["paid"] for line in lines) == pytest.approx(float(split.state), abs=0.01)


async def test_each_line_is_heading_for_what_the_projected_bill_adds_up_to(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    for day in (12, 13):
        book_import(accountant, 5.0, 10, day=day)
    book_import(accountant, 2.0, 10, day=14)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    lines = [line for line in state.attributes["lines"] if not line["included"]]
    assert all(line["projected"] >= line["paid"] for line in lines if line["paid"] > 0)
    heading_for = sum(line["projected"] for line in lines)
    assert heading_for == pytest.approx(state.attributes["projected_bill"], abs=0.01)


async def test_no_line_is_projected_before_a_whole_day_is_recorded(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 2.0, 10, day=14)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    assert [line["projected"] for line in state.attributes["lines"]] == [None] * len(
        state.attributes["lines"]
    )


async def test_the_bill_lists_each_recorded_day_with_its_lines(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 5.0, 10, day=12)
    book_import(accountant, 2.0, 10, day=14)  # the 13th holds nothing
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")

    assert state is not None
    days = state.attributes["days"]
    assert [row["date"] for row in days] == ["2026-11-12", "2026-11-14"]
    assert days[0]["total"] > days[1]["total"] > 0
    assert set(days[0]["lines"]) == {line["line"] for line in state.attributes["lines"]}


async def test_a_day_is_priced_again_when_more_energy_is_booked_on_it(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 2.0, 10, day=14)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    state = hass.states.get("sensor.electricity_tariff_bill_so_far")
    assert state is not None
    before = state.attributes["days"][-1]["total"]

    book_import(accountant, 3.0, 11, day=14)
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_tariff_bill_so_far")
    assert state is not None
    assert state.attributes["days"][-1]["total"] > before
