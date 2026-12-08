"""One sensor cannot be two meters. Configure says so and keeps what was typed."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.utility_tariffs.const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
)
from custom_components.utility_tariffs.meter_check import reused_meter
from tests.options_support import open_menu
from tests.support.fuel import NOON, options_of, setup_fuel, subentry_id
from tests.support.meters import book_energy, house_meter_setup, pass_minute

IMPORT = "sensor.grid_import_today"
HOUSE = "sensor.house_load_today"


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the custom integration before `hass`."""


def test_every_meter_with_its_own_sensor_is_fine() -> None:
    chosen = {CONF_IMPORT_ENERGY: IMPORT, CONF_EXPORT_ENERGY: "sensor.out", CONF_HOUSE_ENERGY: HOUSE}
    assert reused_meter(chosen) is None


def test_meters_left_empty_do_not_clash() -> None:
    assert reused_meter({CONF_IMPORT_ENERGY: None, CONF_HOUSE_ENERGY: ""}) is None


def test_the_whole_home_on_the_import_sensor_is_named() -> None:
    chosen = {CONF_IMPORT_ENERGY: IMPORT, CONF_HOUSE_ENERGY: IMPORT}
    assert reused_meter(chosen) == IMPORT


def test_a_battery_meter_may_not_repeat_another() -> None:
    chosen = {CONF_IMPORT_ENERGY: IMPORT, CONF_BATTERY_CHARGE_ENERGY: IMPORT}
    assert reused_meter(chosen) == IMPORT
    both = {CONF_BATTERY_CHARGE_ENERGY: "sensor.b", CONF_BATTERY_DISCHARGE_ENERGY: "sensor.b"}
    assert reused_meter(both) == "sensor.b"


async def test_configure_refuses_the_import_sensor_as_the_whole_home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    flow = hass.config_entries.options
    menu = await open_menu(hass, entry.entry_id)
    await flow.async_configure(menu["flow_id"], {"next_step_id": "meters"})

    page = await flow.async_configure(
        menu["flow_id"], {CONF_IMPORT_ENERGY: IMPORT, CONF_HOUSE_ENERGY: IMPORT}
    )

    assert page["step_id"] == "meters"
    assert page["errors"] == {"base": "meter_reused"}
    assert page["description_placeholders"] == {"entity": IMPORT}
    assert CONF_IMPORT_ENERGY not in options_of(entry)
    kept = {str(k): k.description["suggested_value"] for k in page["data_schema"].schema if k.description}
    assert kept[CONF_HOUSE_ENERGY] == IMPORT  # what was typed stays on the page
    page = await flow.async_configure(
        menu["flow_id"], {CONF_IMPORT_ENERGY: IMPORT, CONF_HOUSE_ENERGY: HOUSE}
    )
    assert page["step_id"] == "init"
    flow.async_abort(menu["flow_id"])
    # Saving the meter reloads the entry and starts the accountant's timer. Stop it here,
    # or it can outlive the test.
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_configure_refuses_a_battery_sensor_that_is_the_import_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: IMPORT})
    flow = hass.config_entries.options
    menu = await open_menu(hass, entry.entry_id)
    await flow.async_configure(menu["flow_id"], {"next_step_id": "battery"})

    page = await flow.async_configure(menu["flow_id"], {CONF_BATTERY_CHARGE_ENERGY: IMPORT})

    assert page["step_id"] == "battery"
    assert page["errors"] == {"base": "meter_reused"}
    flow.async_abort(menu["flow_id"])


async def test_a_home_meter_that_counts_less_than_the_import_raises_a_warning_that_clears(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    issues = ir.async_get(hass)
    issue_id = f"home_meter_lags_{subentry_id(entry)}"
    for day in (10, 11, 12):
        book_energy(accountant, day, 10, flows={"import": 10.0}, loads={"house": 4.0})
    await pass_minute(hass, freezer)

    issue = issues.async_get_issue("utility_tariffs", issue_id)
    assert issue is not None
    assert issue.translation_placeholders == {"entity": "sensor.house_energy"}

    for day in (10, 11, 12):
        book_energy(accountant, day, 12, loads={"house": 8.0})
    await pass_minute(hass, freezer)

    assert issues.async_get_issue("utility_tariffs", issue_id) is None


async def test_a_home_meter_that_counts_what_the_home_used_raises_no_warning(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    for day in (10, 11, 12):
        book_energy(accountant, day, 10, flows={"import": 10.0}, loads={"house": 14.0})
    await pass_minute(hass, freezer)

    assert ir.async_get(hass).async_get_issue(
        "utility_tariffs", f"home_meter_lags_{subentry_id(entry)}"
    ) is None


async def test_too_few_days_say_nothing_about_the_home_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await house_meter_setup(hass, freezer)
    book_energy(accountant, 12, 10, flows={"import": 30.0}, loads={"house": 4.0})
    await pass_minute(hass, freezer)

    assert ir.async_get(hass).async_get_issue(
        "utility_tariffs", f"home_meter_lags_{subentry_id(entry)}"
    ) is None
