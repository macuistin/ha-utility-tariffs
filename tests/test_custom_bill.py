"""A utility of your own billed from its meter, in the unit its price is for."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON, coordinator_of
from tests.support.meters import pass_minute, set_meter
from tests.support.utility import add_first

METER = "sensor.tank_used"


@pytest.fixture(autouse=True)
async def _home(hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Any) -> None:
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    hass.config.currency = "EUR"
    hass.config.country = "IE"


@pytest.mark.parametrize(
    ("unit", "measured", "rise", "used", "shown"),
    [
        ("l", "L", 5.0, 5.0, "L"),
        ("l", "m³", 0.005, 5.0, "L"),
        ("m3", "L", 5000.0, 5.0, "m³"),
        ("kg", "g", 5000.0, 5.0, "kg"),
        ("unit", "lifts", 5.0, 5.0, "unit"),
        ("kWh", "Wh", 1000.0, 1.0, "kWh"),
    ],
)
async def test_the_meter_is_read_in_the_unit_the_price_is_for(  # noqa: PLR0913
    hass: HomeAssistant, freezer: FrozenDateTimeFactory,
    unit: str, measured: str, rise: float, used: float, shown: str,
) -> None:
    set_meter(hass, METER, 100.0, measured)
    await add_first(hass, "Tank", unit, {"import_energy_entity": METER})

    set_meter(hass, METER, 100.0 + rise, measured)
    await pass_minute(hass, freezer)

    amount = hass.states.get("sensor.tank_used_this_bill_period")
    bill = hass.states.get("sensor.tank_bill_so_far")
    assert amount is not None
    assert bill is not None
    assert float(amount.state) == pytest.approx(used, abs=0.001)
    assert amount.attributes["unit_of_measurement"] == shown
    # the use at 1.0 a unit, and 14 days of standing charge at 0.1
    assert float(bill.state) == pytest.approx(used + 1.4, abs=0.01)
    assert hass.states.get("sensor.tank_estimated_bill") is None


async def test_a_metered_utility_compares_no_store_plans_and_reads_no_power(
    hass: HomeAssistant,
) -> None:
    set_meter(hass, METER, 100.0, "L")
    await add_first(hass, "Tank", "l", {"import_energy_entity": METER, "typical_amount": 60.0})

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    coordinator = coordinator_of(entry, "custom")
    ids = [e.unique_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)]
    assert coordinator.accountant is not None
    assert (coordinator.ranker, coordinator.cost_stats) == (None, None)
    assert not [i for i in ids if "plan_rank" in i or "cost_rate" in i or "cheap_share" in i]
    assert hass.states.get("sensor.tank_estimated_bill") is None  # the meter gives a real bill


async def test_the_bill_summary_counts_in_the_utility_unit(hass: HomeAssistant) -> None:
    set_meter(hass, METER, 100.0, "L")
    await add_first(hass, "Tank", "l", {"import_energy_entity": METER})
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    got = await hass.services.async_call(
        DOMAIN, "bill_summary", {"config_entry_id": entry.entry_id, "service": "custom"},
        blocking=True, return_response=True,
    )

    assert got is not None
    assert "Used</th>" in str(got["html"])
    assert "kWh" not in str(got["html"])


async def test_setup_refuses_a_sensor_that_measures_something_else(hass: HomeAssistant) -> None:
    set_meter(hass, METER, 100.0, "kWh")

    result = await add_first(hass, "Tank", "l", {"import_energy_entity": METER})

    assert result["errors"] == {"import_energy_entity": "wrong_unit"}
