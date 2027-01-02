"""The saving and the cost statistics of a network plan and a supply plan together."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariffstore import folder_reader

from custom_components.utility_tariffs.bill import network_view, supply_view
from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY
from custom_components.utility_tariffs.cost_statistics import standing_charge
from custom_components.utility_tariffs.savings import saving_so_far
from tests.support.building import build_store
from tests.support.fixtures import tariff, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel
from tests.support.meters import HOUSE, METER, pass_minute, set_meter

SAVING = "sensor.electricity_tariff_savings_this_bill_period"


async def _pair(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> object:
    folder = write_store(tmp_path / "pair", {
        "grid/net/1.json": tariff(name="Network", provider="Grid Co", component="network"),
        "sup/energy/1.json": tariff(
            name="Energy", provider="Supply Co", component="supply",
            bands=[{"name": "All day"}],
            areas={"all": {"standing": "0.2", "rates": {"All day": "0.1"}}},
        ),
    })
    build_store(folder)
    use_store(folder_reader(folder))
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    entry = await setup_fuel(hass, {
        **DATA, "provider": "grid", "tariff": "net",
        "supply_provider": "sup", "supply_tariff": "energy", "supply_area": "all",
    }, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    set_meter(hass, METER, 100.5)  # half a kWh from the grid of one used
    set_meter(hass, HOUSE, 51.0)
    await pass_minute(hass, freezer)
    return entry


async def test_the_saving_of_a_pair_is_the_saving_on_each_plan_added(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    entry = await _pair(hass, freezer, use_store, tmp_path)
    coordinator = coordinator_of(entry)
    history, now = coordinator.accountant.store.history, coordinator.hass.states.get(SAVING)
    assert now is not None
    network = saving_so_far(history, network_view(coordinator.data), {}, dt_util.now())
    supply = saving_so_far(history, supply_view(coordinator.data), {}, dt_util.now())

    assert network is not None and supply is not None
    assert supply.total > 0
    assert float(now.state) == pytest.approx(float(network.total + supply.total))
    assert float(now.state) > float(network.total)  # not the network plan alone


async def test_the_fixed_charge_of_the_cost_statistics_is_both_plans(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    entry = await _pair(hass, freezer, use_store, tmp_path)
    data = coordinator_of(entry).data

    own = standing_charge(network_view(data))

    assert standing_charge(data) == own + Decimal("0.2")


async def test_the_standing_charge_sensor_holds_both_plans(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    entry = await _pair(hass, freezer, use_store, tmp_path)
    data = coordinator_of(entry).data

    state = hass.states.get("sensor.electricity_tariff_standing_charge")

    assert state is not None
    assert float(state.state) == pytest.approx(float(standing_charge(data)))
