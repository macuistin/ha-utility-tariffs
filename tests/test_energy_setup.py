"""Configure can point the Energy dashboard at a tariff's prices and costs."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.energy.data import async_get_manager
from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs.const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY
from custom_components.utility_tariffs.cost_statistics import statistic_id
from tests.options_support import open_menu
from tests.support.devices import grid_source, list_devices
from tests.support.fuel import GAS, NOON, coordinator_of, setup_fuel
from tests.support.meters import METER, set_meter

SOLD = "sensor.meter_out"
IMPORT_PRICE = "sensor.electricity_tariff_import_price"
EXPORT_PRICE = "sensor.electricity_tariff_export_price"
STANDING = "sensor.electricity_tariff_standing_charge"


@pytest.fixture(autouse=True)
def _enable_custom_integrations(recorder_mock: object, enable_custom_integrations: None) -> None:
    """Start the recorder before `hass`."""


async def _follow(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, options: dict[str, str],
) -> Any:
    freezer.move_to(NOON)
    hass.config.currency = "EUR"
    for entity_id in options.values():
        set_meter(hass, entity_id, 100.0)
    return await setup_fuel(hass, options=options)


async def _open(hass: HomeAssistant, entry_id: str, service: str = "electricity") -> dict[str, Any]:
    result = await open_menu(hass, entry_id)
    flow = hass.config_entries.options
    for step in (f"tariff_{service}", "energy"):
        result = await flow.async_configure(result["flow_id"], {"next_step_id": step})
    assert result["step_id"] == "energy"
    return result


async def _apply(hass: HomeAssistant, result: dict[str, Any]) -> dict[str, Any]:
    assert result["menu_options"] == ["energy_apply", "tariff"]
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "energy_apply"}
    )


def _changes(result: dict[str, Any]) -> str:
    return str(result["description_placeholders"]["changes"])


async def _saved_source(hass: HomeAssistant) -> dict[str, Any]:
    data = (await async_get_manager(hass)).data
    assert data is not None
    [source] = data["energy_sources"]
    return dict(source)


async def test_the_meter_set_here_takes_the_cost_statistics(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry = await _follow(hass, freezer, {CONF_IMPORT_ENERGY: METER, CONF_EXPORT_ENERGY: SOLD})
    await list_devices(hass, energy_sources=[grid_source(METER, SOLD, number_energy_price=0.3)])
    key = coordinator_of(entry).fuel.store_key

    shown = await _open(hass, entry.entry_id)
    assert "in place of 0.3" in _changes(shown)
    assert (await _saved_source(hass))["stat_cost"] is None  # nothing is saved by looking

    done = await _apply(hass, shown)

    source = await _saved_source(hass)
    assert source["stat_cost"] == statistic_id(key, "import")
    assert source["stat_compensation"] == statistic_id(key, "export")
    assert source["number_energy_price"] is None
    assert done["menu_options"] == ["tariff"]
    assert "updated" in _changes(done)


async def test_without_a_meter_here_the_only_connection_takes_the_prices(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry = await _follow(hass, freezer, {})
    await list_devices(hass, energy_sources=[grid_source(METER, SOLD)])

    done = await _apply(hass, await _open(hass, entry.entry_id))

    source = await _saved_source(hass)
    assert source["entity_energy_price"] == IMPORT_PRICE
    assert source["entity_energy_price_export"] == EXPORT_PRICE
    assert source["stat_cost"] is None
    assert "standing charge is not counted" in _changes(done)  # no fixed costs before 2027.1


@pytest.mark.parametrize(
    ("sources", "expected"),
    [
        ([], "no connection"),
        ([grid_source("sensor.other")], "no connection"),
        ([grid_source("opower:meter")], "no connection"),
    ],
)
async def test_nothing_is_offered_where_no_connection_fits(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    sources: list[dict[str, Any]], expected: str,
) -> None:
    entry = await _follow(hass, freezer, {CONF_IMPORT_ENERGY: METER})
    await list_devices(hass, energy_sources=sources)

    shown = await _open(hass, entry.entry_id)

    assert shown["menu_options"] == ["tariff"]
    assert expected in _changes(shown)


async def test_a_plan_in_another_currency_is_not_offered(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry = await _follow(hass, freezer, {})
    hass.config.currency = "GBP"
    await list_devices(hass, energy_sources=[grid_source(METER)])

    shown = await _open(hass, entry.entry_id)

    assert shown["menu_options"] == ["tariff"]
    assert "GBP" in _changes(shown)


async def test_a_gas_meter_that_counts_energy_takes_the_price_of_a_kwh(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.config.currency = "EUR"
    entry = await setup_fuel(hass, GAS)
    set_meter(hass, "sensor.gas", 5.0)
    connection = {
        "type": "gas", "stat_energy_from": "sensor.gas", "stat_cost": None,
        "entity_energy_price": None, "number_energy_price": None,
    }
    await list_devices(hass, energy_sources=[connection])

    await _apply(hass, await _open(hass, entry.entry_id, "gas"))

    assert (await _saved_source(hass))["entity_energy_price"] == "sensor.gas_tariff_gas_price"


class Manager:
    """The part of the manager this uses, with the settings of Home Assistant 2027.1."""

    def __init__(self, sources: list[dict[str, Any]], fixed: list[dict[str, Any]]) -> None:
        self.data = {"sources": sources, "devices": [], "fixed_costs": fixed}

    def async_listen_updates(self, listener: Callable[[], Awaitable[None]]) -> None:
        """Nothing listens here."""

    @staticmethod
    def default_preferences() -> dict[str, Any]:
        return {"sources": [], "devices": [], "fixed_costs": []}

    async def async_update(self, update: dict[str, Any]) -> None:
        self.data.update(update)


def _newer(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, cost: str | None,
    fixed: list[dict[str, Any]],
) -> Manager:
    connection = {
        "resource": "electricity", "type": "meter", "stat_energy_from": METER, "stat_cost": cost,
    }
    manager = Manager([connection], fixed)

    async def found(_hass: HomeAssistant) -> Manager:
        return manager

    monkeypatch.setattr("homeassistant.components.energy.data.async_get_manager", found)
    hass.config.components.add("energy")
    return manager


def _fixed(amount: str | None, resource: str = "electricity") -> dict[str, Any]:
    return {
        "id": "one", "resource": resource, "name": "Daily", "number_amount": None,
        "entity_amount": amount, "period": "day",
    }


async def test_the_standing_charge_becomes_a_fixed_cost_beside_the_price(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = await _follow(hass, freezer, {})
    manager = _newer(hass, monkeypatch, None, [_fixed("sensor.gas", "gas")])

    await _apply(hass, await _open(hass, entry.entry_id))

    gas, ours = manager.data["fixed_costs"]
    assert gas["resource"] == "gas"
    assert (ours["resource"], ours["entity_amount"], ours["period"]) == (
        "electricity", STANDING, "day"
    )
    assert manager.data["sources"][0]["entity_energy_price"] == IMPORT_PRICE


async def test_a_fixed_cost_already_there_is_kept_and_not_doubled(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = await _follow(hass, freezer, {})
    manager = _newer(hass, monkeypatch, None, [_fixed("input_number.daily")])

    done = await _apply(hass, await _open(hass, entry.entry_id))

    assert manager.data["fixed_costs"] == [_fixed("input_number.daily")]
    assert "already a fixed cost" in _changes(done)


async def test_our_fixed_cost_goes_when_the_import_cost_takes_over(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = await _follow(hass, freezer, {CONF_IMPORT_ENERGY: METER})
    manager = _newer(hass, monkeypatch, None, [_fixed(STANDING)])

    await _apply(hass, await _open(hass, entry.entry_id))

    assert manager.data["fixed_costs"] == []
    key = coordinator_of(entry).fuel.store_key
    assert manager.data["sources"][0]["stat_cost"] == statistic_id(key, "import")
