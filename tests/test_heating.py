"""District heating: its own store and device, one heat meter, and no plans to rank."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.dashboard import build_dashboard
from tests.options_support import back_to_menu, fill_page, open_menu
from tests.support.fuel import HEATING, NOON, options_of, setup_fuel, subentry_of
from tests.support.meters import pass_minute, set_meter


async def test_heating_reads_the_heating_store_and_names_its_entities_heating(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, HEATING)

    assert "heating" in stores
    price = hass.states.get("sensor.heating_tariff_heat_price")
    assert price is not None
    assert (price.state, price.attributes["unit_of_measurement"]) == ("0.09", "EUR/kWh")


async def test_a_heat_meter_in_megawatt_hours_is_booked_in_kwh(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, "sensor.heat_total", 10.0, "MWh")
    await setup_fuel(hass, {**HEATING, "import_energy_entity": "sensor.heat_total"})
    await pass_minute(hass, freezer)
    set_meter(hass, "sensor.heat_total", 10.002, "MWh")
    await pass_minute(hass, freezer)

    used = hass.states.get("sensor.heating_tariff_heat_used_this_bill_period")
    assert used is not None
    assert (float(used.state), used.attributes["unit_of_measurement"]) == (2.0, "kWh")
    assert hass.states.get("sensor.heating_tariff_cheapest_plan_saving") is None


async def test_heating_is_added_in_configure(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    hass.config.country = "IE"
    entry = await setup_fuel(hass, {**HEATING, "service": "gas", "entity_key": "gas/IE/p/flat/all"})

    menu = await open_menu(hass, entry.entry_id)
    assert "add_heating" in menu["menu_options"]
    configure = hass.config_entries.options.async_configure
    page = await configure(menu["flow_id"], {"next_step_id": "add_heating"})
    page = await configure(page["flow_id"], {"country": "IE"})
    page = await configure(page["flow_id"], {"tariff": "P Energy – Flat"})
    assert page["step_id"] == "new_options_heating"
    fields = {str(key) for key in page["data_schema"].schema}
    assert "import_energy_entity" in fields
    assert "kwh_per_m3" not in fields
    page = await configure(page["flow_id"], {"bill_months": "2"})
    menu = await configure(page["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done()

    assert options_of(entry, "heating")["bill_months"] == 2
    assert subentry_of(entry, "heating").title == "Heating tariff"
    assert hass.states.get("sensor.heating_tariff_heat_price") is not None


async def test_a_heating_tariff_opens_like_the_others_in_configure(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, HEATING)
    configure = hass.config_entries.options.async_configure

    menu = await open_menu(hass, entry.entry_id)
    assert "tariff_heating" in menu["menu_options"]
    assert "add_heating" not in menu["menu_options"]
    tariff = await configure(menu["flow_id"], {"next_step_id": "tariff_heating"})
    assert tariff["menu_options"] == ["plan_menu", "bills", "meters_heating", "init"]
    await back_to_menu(hass, tariff)
    menu = await fill_page(
        hass, menu["flow_id"], "meters_heating", {"import_energy_entity": "sensor.heat_total"}
    )
    await configure(menu["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done()

    assert options_of(entry, "heating")["import_energy_entity"] == "sensor.heat_total"


async def test_the_dashboard_has_a_heating_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, HEATING)

    built = await build_dashboard(hass)

    assert built is not None
    tab: dict[str, Any] = built["views"][0]
    assert (tab["title"], tab["path"], tab["icon"]) == ("Heating", "heating", "mdi:radiator")
    assert "sensor.heating_tariff_heat_price" in str(tab)


@pytest.mark.parametrize("country", ["IE", "GB"])
async def test_heating_is_offered_in_every_home(
    hass: HomeAssistant, stores: list[str], country: str
) -> None:
    hass.config.country = country

    page = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})

    (selector,) = page["data_schema"].schema.values()
    assert "heating" in selector.config["options"]
    configure = hass.config_entries.flow.async_configure
    page = await configure(page["flow_id"], {"service": "heating"})
    (selector,) = page["data_schema"].schema.values()
    assert selector.config["countries"] == ["IE"]  # only a country the heating store has plans for


async def test_the_bills_page_of_heating_asks_for_the_connected_load(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, HEATING)
    configure = hass.config_entries.options.async_configure

    menu = await open_menu(hass, entry.entry_id)
    tariff = await configure(menu["flow_id"], {"next_step_id": "tariff_heating"})
    page = await configure(tariff["flow_id"], {"next_step_id": "bills"})
    assert "connected_load_kw" in {str(key) for key in page["data_schema"].schema}
    menu = await configure(page["flow_id"], {"connected_load_kw": 7.5})
    await back_to_menu(hass, menu)
    await configure(menu["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done()

    assert options_of(entry, "heating")["connected_load_kw"] == 7.5
