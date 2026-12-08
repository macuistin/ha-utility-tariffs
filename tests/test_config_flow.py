"""Choosing a tariff from the store, against a real flow manager."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from utility_tariffs_lib.tariffstore import folder_reader

from custom_components.utility_tariffs.const import DOMAIN
from tests.helpers import without_bands
from tests.options_support import configure
from tests.support.building import build_store
from tests.support.fixtures import country, flat, tariff, write_store
from tests.support.fuel import options_of, subentry_of


async def _start(hass: HomeAssistant):
    """Open the flow at its first page, the country, choosing electricity on the service page."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"service": "electricity"}
    )


async def test_a_plan_with_areas_is_chosen_in_three_pages(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _start(hass)
    assert result["step_id"] == "country"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    assert result["step_id"] == "plan"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "P Energy \u2013 Plan"}
    )
    assert result["step_id"] == "area"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"area": "urban"})
    assert result["step_id"] == "options"
    result = await _skip_options(hass, result)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Utility Tariffs"
    assert result["data"] == {}
    assert subentry_of(result["result"]).data["name"] == "P Energy Plan (Urban)"
    assert subentry_of(result["result"]).title == "Electricity tariff"
    assert dict(subentry_of(result["result"]).data) == {
        "country": "IE",
        "provider": "p",
        "tariff": "plan",
        "area": "urban",
        "name": "P Energy Plan (Urban)",
        "entity_key": "IE/p/plan/urban",
    }
    assert subentry_of(result["result"]).unique_id == "IE/p/plan/urban"


async def test_the_pages_say_where_the_person_is_and_what_comes_next(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _start(hass)
    assert result["description_placeholders"] == {"step": "2"}
    assert result["last_step"] is False
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    assert result["step_id"] == "plan"
    assert result["description_placeholders"]["step"] == "3"
    assert result["description_placeholders"]["country_note"] == ""
    options = result["data_schema"].schema["tariff"].config["options"]
    assert options[1:] == [
        "P Energy \u2013 Flat",
        "P Energy \u2013 Plan",
    ]


async def test_a_partial_country_shows_its_reason_as_text_on_the_plan_page(
    hass: HomeAssistant, use_store: Callable[..., Path], tmp_path: Path
) -> None:
    from tests.support.fixtures import country

    block = {**country(), "availability": "partial", "reason": "Only the energy price is held."}
    folder = write_store(
        tmp_path / "partial", {"p/plan/1.json": tariff(), "p/flat/1.json": flat()}, block
    )
    build_store(folder)
    use_store(folder_reader(folder))
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})

    assert "Only the energy price is held." in result["description_placeholders"]["country_note"]


async def test_a_partial_country_shows_its_reason_in_the_home_language_when_the_store_has_it(
    hass: HomeAssistant, use_store: Callable[..., Path], tmp_path: Path
) -> None:
    from tests.support.fixtures import country

    block = {**country(), "availability": "partial", "reason": "Only the energy price is held."}
    folder = write_store(
        tmp_path / "local", {"p/plan/1.json": tariff(), "p/flat/1.json": flat()}, block
    )
    build_store(folder)
    # The pinned library does not know the field yet, so it is added to the built countries index.
    root = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    root["countries"]["IE"]["reason_local"] = {
        "language": "fr",
        "text": "Seul le prix de l'énergie est inclus.",
    }
    (folder / "index.json").write_text(json.dumps(root), encoding="utf-8")
    use_store(folder_reader(folder))
    await hass.config.async_update(language="fr")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})

    assert "Seul le prix" in result["description_placeholders"]["country_note"]

    await hass.config.async_update(language="de")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})

    assert "Only the energy price" in result["description_placeholders"]["country_note"]


async def test_the_country_starts_at_the_home_country_when_the_store_holds_it(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    await hass.config.async_update(country="IE")
    result = await _start(hass)
    key = next(k for k in result["data_schema"].schema if k == "country")

    assert key.description == {"suggested_value": "IE"}


async def test_own_rates_are_the_first_choice_on_the_plan_page(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    options = result["data_schema"].schema["tariff"].config["options"]
    assert options[0] == "Type in my own rates"
    assert result["data_schema"].schema["tariff"].config["custom_value"] is True  # gives a search box

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "Type in my own rates"}
    )
    assert result["step_id"] == "manual_template"


async def test_the_own_rates_choice_is_in_the_language_of_the_home(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    await hass.config.async_update(language="fr")
    result = await _to(hass, ("country", "IE"))
    options = result["data_schema"].schema["tariff"].config["options"]

    assert options[0] == "Saisir mes propres tarifs"


async def test_a_typed_value_that_is_not_a_listed_plan_is_refused(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _to(hass, ("country", "IE"), ("tariff", "Not a plan"))

    assert result["step_id"] == "plan"
    assert result["errors"] == {"base": "unknown_plan"}


async def test_the_area_page_names_the_plan(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _to(hass, ("country", "IE"), ("tariff", "P Energy \u2013 Plan"))

    assert result["step_id"] == "area"
    assert result["description_placeholders"] == {"step": "4", "plan": "P Energy Plan"}


async def test_a_plan_with_one_price_skips_the_area_step(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tariff": "P Energy \u2013 Flat"})
    result = await _skip_options(hass, result)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert subentry_of(result["result"]).data["name"] == "P Energy Flat"
    assert subentry_of(result["result"]).data["area"] == "all"


async def test_the_integration_is_set_up_once_and_the_other_fuel_is_added_in_configure(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={}, version=2).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_only_countries_the_store_holds_are_offered(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _start(hass)
    selector = result["data_schema"].schema["country"]
    assert selector.config["countries"] == ["IE"]  # the store also lists one it has no tariffs for


async def test_an_unreadable_store_says_why_in_the_log(
    hass: HomeAssistant, use_store: Callable[..., Path], caplog: pytest.LogCaptureFixture
) -> None:
    def unreachable(path: str) -> bytes:
        raise OSError("no network")

    use_store(unreachable)
    await _start(hass)

    assert "The tariff store could not be read" in caplog.text
    assert "no network" in caplog.text


async def test_an_unreachable_store_with_nothing_cached_aborts(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    def unreachable(path: str) -> bytes:
        raise OSError("no network")

    use_store(unreachable)
    result = await _start(hass)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def _reconfigure(hass: HomeAssistant, entry):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )


async def _skip_options(hass: HomeAssistant, result):
    """Leave the meters and bill dates page empty, which is allowed."""
    assert result["step_id"] in ("options", "options_gas")
    return await hass.config_entries.flow.async_configure(result["flow_id"], {})


async def _to(hass: HomeAssistant, *steps: tuple[str, str]):
    result = await _start(hass)
    for key, value in steps:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {key: value})
    return result


async def test_a_store_that_fails_after_the_country_aborts_at_the_supplier(
    hass: HomeAssistant, use_store: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from utility_tariffs_lib.tariffstore import StoreError

    from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess

    async def fail(self, *args, **kwargs):
        raise StoreError("down")

    monkeypatch.setattr(TariffStoreAccess, "async_providers", fail)
    result = await _to(hass, ("country", "IE"))

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_a_store_that_fails_when_listing_plans_aborts(
    hass: HomeAssistant, use_store: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from utility_tariffs_lib.tariffstore import StoreError

    from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess

    async def fail(self, *args, **kwargs):
        raise StoreError("down")

    monkeypatch.setattr(TariffStoreAccess, "async_tariffs", fail)
    result = await _to(hass, ("country", "IE"))

    assert result["reason"] == "cannot_connect"


async def test_a_supplier_with_no_plan_in_force_aborts(
    hass: HomeAssistant, use_store: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess

    async def none(self, *args, **kwargs):
        return {}

    monkeypatch.setattr(TariffStoreAccess, "async_tariffs", none)
    result = await _to(hass, ("country", "IE"))

    assert result["reason"] == "no_tariffs"


async def test_a_plan_whose_file_cannot_be_read_aborts_at_the_area(
    hass: HomeAssistant, use_store: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from utility_tariffs_lib.tariffstore import StoreError

    from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess

    async def fail(self, *args, **kwargs):
        raise StoreError("down")

    monkeypatch.setattr(TariffStoreAccess, "async_areas", fail)
    result = await _to(hass, ("country", "IE"), ("tariff", "P Energy \u2013 Plan"))

    assert result["reason"] == "cannot_connect"


async def test_changing_plan_keeps_the_entities_and_their_ids(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    from homeassistant.helpers import entity_registry as er

    first = await _skip_options(
        hass,
        await _to(hass, ("country", "IE"), ("tariff", "P Energy \u2013 Plan"), ("area", "urban")),
    )
    entry = first["result"]
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    before = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert before

    result = await _reconfigure(hass, entry)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tariff": "P Energy \u2013 Flat"})
    assert result["step_id"] == "switch_day"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert subentry_of(entry).unique_id == "IE/p/flat/all"
    assert subentry_of(entry).data["tariff"] == "flat"
    assert subentry_of(entry).data["name"] == "P Energy Flat"
    after = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert without_bands(after) == without_bands(before)


async def test_reconfigure_asks_which_fuel_when_both_are_followed(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    other = MockConfigEntry(
        domain=DOMAIN, unique_id=DOMAIN, data={}, version=2,
        subentries_data=[
            ConfigSubentryData(
                data={"entity_key": "IE/p/flat/all"}, subentry_type="electricity",
                title="Flat", unique_id="IE/p/flat/all",
            ),
            ConfigSubentryData(
                data={"entity_key": "x", "service": "gas"}, subentry_type="gas",
                title="Gas", unique_id="gas/IE/p/other",
            ),
        ],
    )
    other.add_to_hass(hass)
    result = await _reconfigure(hass, other)
    assert result["step_id"] == "reconfigure"  # two fuels: which one?
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"service": "electricity"}
    )
    assert result["step_id"] == "country"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "P Energy \u2013 Plan"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"area": "urban"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert subentry_of(other).data["tariff"] == "plan"
    assert subentry_of(other, "gas").data["entity_key"] == "x"  # the other fuel is untouched

    await hass.async_block_till_done()
    await hass.config_entries.async_unload(other.entry_id)


async def test_the_bill_dates_are_saved_as_options(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _skip_options(
        hass, await _to(hass, ("country", "IE"), ("tariff", "P Energy \u2013 Flat"))
    )
    entry = result["result"]
    flow = await configure(
        hass,
        entry.entry_id,
        bills={"bill_start_day": 16, "bill_months": "2", "bill_start_month": 2},
    )

    assert flow["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(entry)["bill_start_day"] == 16
    assert options_of(entry)["bill_months"] == 2
    assert options_of(entry)["bill_start_month"] == 2
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)


async def test_setup_asks_for_the_meters_and_bill_dates_and_keeps_them_as_options(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _to(hass, ("country", "IE"), ("tariff", "P Energy \u2013 Flat"))
    assert result["step_id"] == "options"
    fields = {str(key) for key in result["data_schema"].schema}
    assert {"import_energy_entity", "bill_start_day", "bill_months"} <= fields

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"import_energy_entity": "sensor.grid_in", "bill_start_day": 16, "bill_months": "2"},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(result["result"]) == {
        "import_energy_entity": "sensor.grid_in",
        "bill_start_day": 16,
        "bill_months": 2,
    }
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(result["result"].entry_id)


async def test_the_meters_are_suggested_from_the_energy_dashboard(
    hass: HomeAssistant, use_store: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    saved = {
        "energy_sources": [
            {
                "type": "grid",
                "flow_from": [{"stat_energy_from": "sensor.grid_in"}],
                "flow_to": [{"stat_energy_to": "sensor.grid_out"}],
            },
            {"type": "battery", "stat_energy_from": "sensor.battery_out"},
            {"type": "solar", "stat_energy_from": "sensor.solar"},
        ]
    }

    async def manager(_hass):
        return SimpleNamespace(data=saved)

    monkeypatch.setattr("homeassistant.components.energy.data.async_get_manager", manager)
    result = await _to(hass, ("country", "IE"), ("tariff", "P Energy \u2013 Flat"))

    suggested = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description
    }
    assert suggested["import_energy_entity"] == "sensor.grid_in"
    assert suggested["export_energy_entity"] == "sensor.grid_out"
    assert suggested["battery_discharge_energy_entity"] == "sensor.battery_out"
    assert suggested["house_energy_entity"] is None


async def test_a_country_with_regions_asks_for_one_and_lists_only_plans_sold_there(
    hass: HomeAssistant, use_store: Callable[..., Path], tmp_path: Path
) -> None:
    files = {
        "p/plan/1.json": tariff(regions=["IE-D"]),
        "p/flat/1.json": flat(regions=["IE-L"]),
    }
    block = {**country(), "regions": {"IE-D": {"name": "Dublin"}, "IE-L": {"name": "Leinster"}}}
    folder = write_store(tmp_path / "regional", files, block=block)
    build_store(folder)
    use_store(folder_reader(folder))

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    assert result["step_id"] == "region"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"region": "IE-D"})
    assert result["step_id"] == "plan"
    options = result["data_schema"].schema["tariff"].config["options"]
    assert options[1:] == ["P Energy – Plan"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "P Energy – Plan"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"area": "urban"})
    result = await _skip_options(hass, result)

    assert subentry_of(result["result"]).data["region"] == "IE-D"


async def test_a_country_without_regions_does_not_ask_for_one(
    hass: HomeAssistant, use_store: Callable[..., Path]
) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})

    assert result["step_id"] == "plan"


def _split_store(root: Path) -> Path:
    """A country that sells the network and the supply apart, and one plan that is a whole bill."""
    folder = write_store(root, {
        "w/whole/1.json": tariff(name="Whole", provider="W Energy"),
        "grid/net/1.json": tariff(name="Network", provider="Grid Co", component="network"),
        "sup/energy/1.json": tariff(name="Energy", provider="Supply Co", component="supply"),
    })
    build_store(folder)
    return folder


async def test_a_country_that_splits_the_bill_asks_for_the_network_then_the_supply_plan(
    hass: HomeAssistant, use_store: Callable[..., Path], tmp_path: Path
) -> None:
    use_store(folder_reader(_split_store(tmp_path / "split")))
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    assert result["step_id"] == "plan_network"
    choices = result["data_schema"].schema["tariff"].config["options"]
    assert "Grid Co \u2013 Network" in choices and "W Energy \u2013 Whole" in choices
    assert "Supply Co \u2013 Energy" not in choices

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "Grid Co \u2013 Network"}
    )
    assert result["step_id"] == "area"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"area": "urban"})
    assert result["step_id"] == "plan_supply"
    assert result["data_schema"].schema["tariff"].config["options"] == ["Supply Co \u2013 Energy"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "Supply Co \u2013 Energy"}
    )
    assert result["step_id"] == "area"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"area": "rural"})
    assert result["step_id"] == "options"
    result = await _skip_options(hass, result)

    data = dict(subentry_of(result["result"]).data)
    assert data["provider"] == "grid" and data["tariff"] == "net" and data["area"] == "urban"
    assert data["supply_provider"] == "sup" and data["supply_tariff"] == "energy"
    assert data["supply_area"] == "rural"
    assert subentry_of(result["result"]).unique_id == "IE/grid/net/urban+sup/energy/rural"


async def test_a_whole_bill_plan_in_a_split_country_needs_no_supply_plan(
    hass: HomeAssistant, use_store: Callable[..., Path], tmp_path: Path
) -> None:
    use_store(folder_reader(_split_store(tmp_path / "split")))
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "IE"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"tariff": "W Energy \u2013 Whole"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"area": "urban"})

    assert result["step_id"] == "options"
