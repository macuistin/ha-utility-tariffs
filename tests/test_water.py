"""A water tariff: its own store and device, one meter in m³ or litres, and bills of two months."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.dashboard import build_dashboard
from tests.options_support import open_menu
from tests.support.fuel import NOON, WATER, options_of, setup_fuel, subentry_of
from tests.support.meters import pass_minute, set_meter


async def test_water_reads_the_water_store_and_names_its_entities_water(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, WATER)

    assert "water" in stores
    price = hass.states.get("sensor.water_tariff_water_price")
    assert price is not None
    assert (price.state, price.attributes["unit_of_measurement"]) == ("2.0", "EUR/m³")
    ids = [e.entity_id for e in er.async_get(hass).entities.values() if e.platform == DOMAIN]
    assert not [i for i in ids if "import" in i or "export" in i or "gas" in i]


async def test_a_water_meter_in_litres_is_booked_in_cubic_metres(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, "sensor.water_total", 1000, "L")
    await setup_fuel(hass, {**WATER, "import_energy_entity": "sensor.water_total"})
    await pass_minute(hass, freezer)
    set_meter(hass, "sensor.water_total", 1250, "L")
    await pass_minute(hass, freezer)

    used = hass.states.get("sensor.water_tariff_water_used_this_bill_period")
    assert used is not None
    assert (float(used.state), used.attributes["unit_of_measurement"]) == (0.25, "m³")
    assert hass.states.get("sensor.water_tariff_cheapest_plan_saving") is None


async def test_water_is_added_in_configure_with_two_month_bill_dates(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, {**WATER, "service": "gas", "entity_key": "gas/IE/p/flat/all"})

    menu = await open_menu(hass, entry.entry_id)
    assert "tariff_water" in menu["menu_options"]
    configure = hass.config_entries.options.async_configure
    page = await configure(menu["flow_id"], {"next_step_id": "tariff_water"})
    page = await configure(page["flow_id"], {"country": "IE"})
    page = await configure(page["flow_id"], {"tariff": "P Energy – Flat"})
    assert page["step_id"] == "new_options_water"
    fields = {str(key) for key in page["data_schema"].schema}
    assert {"import_energy_entity", "bill_months", "bill_start_month"} <= fields
    assert "connected_load_kw" not in fields
    page = await configure(page["flow_id"], {"bill_months": "2", "bill_start_month": 2})
    await configure(page["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done()

    saved = options_of(entry, "water")
    assert (saved["bill_months"], saved["bill_start_month"]) == (2, 2)
    assert subentry_of(entry, "water").title == "Water tariff"
    assert hass.states.get("sensor.water_tariff_water_price") is not None


async def test_the_dashboard_has_a_water_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, WATER)

    built = await build_dashboard(hass)

    assert built is not None
    tab: dict[str, Any] = built["views"][0]
    assert (tab["title"], tab["path"], tab["icon"]) == ("Water", "water", "mdi:water")
    assert "sensor.water_tariff_water_price" in str(tab)
