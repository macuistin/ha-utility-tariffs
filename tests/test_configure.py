"""Configure: pages that save when the menu opens again, the tariff change and the second fuel."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from types import MappingProxyType

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import DOMAIN
from tests.helpers import PKG, without_bands
from tests.options_support import (
    back_to_menu,
    configure,
    fill_windows,
    open_menu,
    open_page,
)
from tests.support.fuel import DATA, NOON, options_of, setup_fuel, subentry_of

FLAT = "P Energy – Flat"
FLAT_DATA = {**DATA, "tariff": "flat", "area": "all", "name": "P Energy Flat"}


async def _choose_plan(
    hass: HomeAssistant, flow_id: str, plan: str = FLAT, service: str = "electricity"
) -> dict:
    flow = hass.config_entries.options
    result = await open_page(hass, flow_id, "country", service)
    assert result["step_id"] == "country"
    result = await flow.async_configure(flow_id, {"country": "IE"})
    return await flow.async_configure(flow_id, {"tariff": plan})


async def test_the_menu_says_what_each_page_holds_now(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, options={"import_energy_entity": "sensor.grid_in"})

    menu = await open_menu(hass, entry.entry_id)

    assert menu["menu_options"] == [
        "tariff_electricity", "add_gas", "add_water", "add_heating", "store", "done",
    ]  # a row for the tariff followed, and one to add each of the others
    lines = menu["description_placeholders"]
    assert lines["electricity_summary"] == "P Energy Plan (Urban) (IE)"
    assert lines["gas_summary"] == "not followed yet, choose a gas plan"
    assert lines["saved"] == ""
    tariff = await open_page(hass, menu["flow_id"], "tariff_electricity")
    assert tariff["menu_options"] == ["plan_menu", "bills", "meters_menu", "energy", "init"]
    assert tariff["description_placeholders"]["meters_summary"] == "import sensor.grid_in"
    meters = await open_page(hass, menu["flow_id"], "meters_menu")
    assert meters["menu_options"] == ["meters", "battery", "payback", "tariff"]
    assert meters["description_placeholders"]["battery_summary"] == "no battery set"
    assert meters["description_placeholders"]["payback_summary"] == "no cost set"
    hass.config_entries.options.async_abort(menu["flow_id"])
    await hass.config_entries.async_unload(entry.entry_id)


async def test_changes_are_saved_when_the_menu_opens_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    menu = await open_menu(hass, entry.entry_id)

    menu = await fill_windows(hass, menu["flow_id"], "electricity", {"window_minutes": 240})

    assert options_of(entry) == {"window_minutes": 240}
    assert "done" in menu["menu_options"]
    assert menu["description_placeholders"]["saved"].startswith("Your changes are saved")
    result = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "done"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(entry) == {"window_minutes": 240}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_field_emptied_on_its_page_is_removed(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, options={"import_energy_entity": "sensor.grid_in"})

    await configure(hass, entry.entry_id, meters={})
    await hass.async_block_till_done()

    assert options_of(entry) == {}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_the_tariff_changes_in_configure_and_keeps_the_entities(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    registry = er.async_get(hass)
    before = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    menu = await open_menu(hass, entry.entry_id)

    page = await _choose_plan(hass, menu["flow_id"])
    assert page["step_id"] == "plan_bills"  # the bill dates are asked before the plan is saved
    assert "connected_load_kw" in {str(key) for key in page["data_schema"].schema}
    menu = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"bill_start_day": 16, "bill_months": "2"}
    )

    assert menu["step_id"] == "init"
    await hass.async_block_till_done()
    assert menu["description_placeholders"]["electricity_summary"] == (
        "P Energy Flat (IE), bill starts on day 16, 2 months a bill"
    )
    assert subentry_of(entry).data["tariff"] == "flat"  # saved on return to the menu
    result = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "done"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert subentry_of(entry).data["tariff"] == "flat"
    assert options_of(entry) == {"bill_start_day": 16, "bill_months": 2}
    assert subentry_of(entry).data["name"] == "P Energy Flat"
    assert subentry_of(entry).unique_id == "IE/p/flat/all"
    after = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert without_bands(after) == without_bands(before)
    await hass.config_entries.async_unload(entry.entry_id)


async def test_the_own_rates_pages_work_from_configure(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    menu = await open_menu(hass, entry.entry_id)
    flow, flow_id = hass.config_entries.options, menu["flow_id"]

    result = await _choose_plan(hass, flow_id, "Type in my own rates")
    assert result["step_id"] == "manual_template"
    result = await flow.async_configure(flow_id, {"template": "blank"})
    result = await flow.async_configure(
        flow_id,
        {
            "name": "Mine", "country": "IE", "base_rate_name": "Day",
            "base_rate": 0.3, "export_rate": 0.1, "standing_charge": 0.5, "levy": 0,
            "discount_rate": 0, "vat_rate": 9, "vat_included": False, "bill_start_day": 1,
        },
    )
    assert result["step_id"] == "manual_more"
    page = await flow.async_configure(flow_id, {"next_step_id": "manual_done"})
    assert page["step_id"] == "plan_bills"
    menu = await flow.async_configure(flow_id, {})
    assert menu["step_id"] == "init"
    result = await flow.async_configure(flow_id, {"next_step_id": "done"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert subentry_of(entry).data["manual"]["base_rate"] == 0.3
    assert subentry_of(entry).data["name"] == "Mine"
    assert subentry_of(entry).data["entity_key"] == "IE/p/plan/urban"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_plan_the_entry_already_follows_is_refused(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    entry_flat = hass.config_entries
    entry_flat.async_add_subentry(entry, ConfigSubentry(
        data=MappingProxyType({}), subentry_type="electricity", title="Other",
        unique_id="IE/p/flat/all",
    ))
    menu = await open_menu(hass, entry.entry_id)

    result = await _choose_plan(hass, menu["flow_id"])

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    await hass.async_block_till_done()  # the reload the added fuel started finishes first
    await hass.config_entries.async_unload(entry.entry_id)


async def test_gas_is_added_from_configure_and_made_when_saved(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]  # noqa: F811
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, FLAT_DATA)
    menu = await open_menu(hass, entry.entry_id)
    flow, flow_id = hass.config_entries.options, menu["flow_id"]

    result = await flow.async_configure(flow_id, {"next_step_id": "add_gas"})
    assert result["step_id"] == "country"
    result = await flow.async_configure(flow_id, {"country": "IE"})
    result = await flow.async_configure(flow_id, {"tariff": FLAT})
    assert result["step_id"] == "new_options_gas"
    menu = await flow.async_configure(flow_id, {"import_energy_entity": "sensor.gas_kwh"})

    assert menu["step_id"] == "init"
    await hass.async_block_till_done()
    assert menu["description_placeholders"]["gas_summary"] == "P Energy Flat (IE)"
    assert "gas" in {s.subentry_type for s in entry.subentries.values()}  # saved on return
    await flow.async_configure(flow_id, {"next_step_id": "done"})
    await hass.async_block_till_done()

    assert len(hass.config_entries.async_entries(DOMAIN)) == 1  # the same entry holds both
    assert options_of(entry, "gas") == {"import_energy_entity": "sensor.gas_kwh"}
    assert hass.states.get("sensor.gas_tariff_gas_price") is not None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_the_other_fuel_is_changed_from_the_same_menu_with_its_bill_dates(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]  # noqa: F811
) -> None:
    from tests.test_gas import GAS

    freezer.move_to(NOON)
    power = await setup_fuel(hass, FLAT_DATA)
    await setup_fuel(hass, GAS)
    old = subentry_of(power, "gas")  # a gas plan followed under the electricity-style id of its first release
    hass.config_entries.async_update_subentry(power, old, unique_id="gas-first-release")
    menu = await open_menu(hass, power.entry_id)
    assert menu["description_placeholders"]["gas_summary"] == "Gas Flat (IE)"

    page = await _choose_plan(hass, menu["flow_id"], FLAT, service="gas")
    assert page["step_id"] == "plan_bills"
    assert "connected_load_kw" not in {str(key) for key in page["data_schema"].schema}
    menu = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"bill_start_day": 5}
    )

    await hass.async_block_till_done()
    assert options_of(power) == {} and options_of(power, "gas") == {"bill_start_day": 5}
    await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "done"}
    )
    await hass.async_block_till_done()
    assert subentry_of(power, "gas").unique_id == "gas/IE/p/flat/all"  # the store's own gas plan id
    assert subentry_of(power, "gas").data["service"] == "gas"
    assert options_of(power, "gas") == {"bill_start_day": 5}
    assert options_of(power) == {}
    await hass.config_entries.async_unload(power.entry_id)


async def test_the_window_settings_are_on_the_tariff_page_of_each_fuel(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, stores: list[str]  # noqa: F811
) -> None:
    from tests.test_gas import GAS

    freezer.move_to(NOON)
    power = await setup_fuel(hass, FLAT_DATA)
    await setup_fuel(hass, GAS)
    menu = await open_menu(hass, power.entry_id)
    flow = hass.config_entries.options
    await flow.async_configure(menu["flow_id"], {"next_step_id": "tariff_gas"})
    page = await flow.async_configure(menu["flow_id"], {"next_step_id": "plan_menu"})
    assert "windows" in page["menu_options"]
    assert page["description_placeholders"]["windows_summary"].startswith("120 minute")
    await back_to_menu(hass, page)

    await fill_windows(hass, menu["flow_id"], "gas", {"window_minutes": 60})
    await flow.async_configure(menu["flow_id"], {"next_step_id": "done"})
    await hass.async_block_till_done()

    assert options_of(power, "gas") == {"window_minutes": 60}
    assert options_of(power) == {}
    await hass.config_entries.async_unload(power.entry_id)


def _placeholders(step: str) -> set[str]:
    """Every {name} the text of one options step asks Home Assistant to fill in."""
    node = json.loads((PKG / "strings.json").read_text(encoding="utf-8"))["options"]["step"][step]
    texts = [node.get("description", ""), *node.get("menu_option_descriptions", {}).values()]
    return {name for text in texts for name in re.findall(r"\{(\w+)\}", text)}


async def test_every_menu_supplies_every_placeholder_its_text_uses(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    """A missing one shows the raw string, with an error, in the Configure dialog."""
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, options={"import_energy_entity": "sensor.grid_in"})
    menu = await open_menu(hass, entry.entry_id)
    flow = hass.config_entries.options

    tariff = await flow.async_configure(menu["flow_id"], {"next_step_id": "tariff_electricity"})

    plan = await flow.async_configure(menu["flow_id"], {"next_step_id": "plan_menu"})
    await flow.async_configure(menu["flow_id"], {"next_step_id": "tariff"})
    meters = await flow.async_configure(menu["flow_id"], {"next_step_id": "meters_menu"})

    pages = (("init", menu), ("tariff", tariff), ("plan_menu", plan), ("meters_menu", meters))
    for step, result in pages:
        assert result["step_id"] == step
        assert _placeholders(step) <= set(result["description_placeholders"]), step
        labels = json.loads((PKG / "strings.json").read_text(encoding="utf-8"))
        shown = labels["options"]["step"][step]["menu_options"]
        assert set(result["menu_options"]) <= set(shown), f"{step} has an option with no label"
    flow.async_abort(menu["flow_id"])
    await hass.config_entries.async_unload(entry.entry_id)
