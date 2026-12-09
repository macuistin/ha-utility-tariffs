"""A utility the household describes itself: its unit, its prices and what it uses."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.diagnostics import async_get_config_entry_diagnostics
from tests.support.fuel import NOON
from tests.support.utility import NIGHT, RATES, add_another, add_first

TYPICAL = {"typical_amount": 60.0, "typical_per": "month"}


@pytest.fixture(autouse=True)
async def _home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Any
) -> None:
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    hass.config.currency = "SEK"
    hass.config.country = "IE"


def _state(hass: HomeAssistant, entity_id: str) -> Any:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state


def _entry(hass: HomeAssistant) -> Any:
    return hass.config_entries.async_entries(DOMAIN)[0]


async def test_a_first_utility_is_priced_per_unit_in_the_home_currency(
    hass: HomeAssistant,
) -> None:
    result = await add_first(hass, "LPG tank", "l", TYPICAL)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    price = _state(hass, "sensor.lpg_tank_price")
    assert (price.state, price.attributes["unit_of_measurement"]) == ("1.0", "SEK/L")
    assert price.attributes["icon"] == "mdi:barrel"


async def test_a_typical_use_gives_a_bill_that_says_it_is_an_estimate(hass: HomeAssistant) -> None:
    await add_first(hass, "LPG tank", "l", TYPICAL)

    bill = _state(hass, "sensor.lpg_tank_estimated_bill")
    # November: 60 litres at 1.0 and 30 days at 0.1
    assert float(bill.state) == 63.0
    assert bill.attributes["unit_of_measurement"] == "SEK"
    assert bill.attributes["estimate"] is True
    assert (bill.attributes["typical_amount"], bill.attributes["typical_per"]) == (60.0, "month")
    assert bill.attributes["usage"] == pytest.approx(60.0, abs=0.001)
    assert (bill.attributes["period_start"], bill.attributes["days_in_period"]) == ("2026-11-01", 30)


async def test_the_month_the_clocks_go_forward_uses_as_much_each_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-03-15 12:00:00+00:00")
    await add_first(hass, "Water", "m3", {"typical_amount": 48.0, "typical_per": "day"}, NIGHT)

    bill = _state(hass, "sensor.water_estimated_bill")

    assert bill.attributes["usage"] == pytest.approx(31 * 48, abs=0.001)
    # Thirty days give 18 of 48 units to the night, and 29 March gives 16 of its 46 half hours
    night = 30 * 18 + 48 * 16 / 46
    assert float(bill.state) == pytest.approx(31 * 48 - night / 2 + 3.1, abs=0.01)


async def test_setup_refuses_a_utility_with_neither_a_sensor_nor_a_typical_use(
    hass: HomeAssistant,
) -> None:
    result = await add_first(hass, "LPG tank", "l", {"typical_per": "month"})

    assert result["step_id"] == "utility_usage"
    assert result["errors"] == {"base": "usage_needed"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_a_usage_sensor_alone_is_kept_and_makes_no_estimate(hass: HomeAssistant) -> None:
    await add_first(hass, "Water", "m3", {"import_energy_entity": "sensor.water_total"})

    (subentry,) = _entry(hass).subentries.values()
    assert subentry.data["import_energy_entity"] == "sensor.water_total"
    assert hass.states.get("sensor.water_estimated_bill") is None


async def test_a_home_can_have_several_utilities_each_under_its_own_name(
    hass: HomeAssistant,
) -> None:
    await add_first(hass, "LPG tank", "l", TYPICAL)
    await add_another(hass, "Water", "m3", TYPICAL)
    await add_another(hass, "Bin lifts", "unit", TYPICAL)

    units = {
        name: _state(hass, f"sensor.{name}_price").attributes["unit_of_measurement"]
        for name in ("lpg_tank", "water", "bin_lifts")
    }
    assert units == {"lpg_tank": "SEK/L", "water": "SEK/m³", "bin_lifts": "SEK/unit"}
    ids = [
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), _entry(hass).entry_id)
    ]
    assert not [i for i in ids if "import" in i or "export" in i or "electricity" in i]
    found = await async_get_config_entry_diagnostics(hass, _entry(hass))
    assert len(found["fuels"]) == 3


async def test_a_second_utility_cannot_take_a_name_already_used(hass: HomeAssistant) -> None:
    await add_first(hass, "Water", "m3", TYPICAL)

    result = await add_another(hass, "water", "m3", TYPICAL)

    assert result["errors"] == {"name": "name_used"}


async def test_an_action_picks_a_utility_by_its_name(hass: HomeAssistant) -> None:
    await add_first(hass, "LPG tank", "l", TYPICAL)
    await add_another(hass, "Water", "m3", TYPICAL)
    call = {"config_entry_id": _entry(hass).entry_id, "service": "custom"}

    with pytest.raises(ServiceValidationError) as refused:
        await hass.services.async_call(
            DOMAIN, "get_prices", call, blocking=True, return_response=True
        )
    got = await hass.services.async_call(
        DOMAIN, "get_prices", {**call, "utility": "Water"}, blocking=True, return_response=True
    )

    assert refused.value.translation_key == "utility_not_named"
    assert got is not None
    assert got["unit"] == "SEK/m³"


async def test_changing_a_utility_keeps_its_entities_and_takes_the_new_price_and_icon(
    hass: HomeAssistant,
) -> None:
    await add_first(hass, "LPG tank", "l", TYPICAL)
    entry = _entry(hass)
    (subentry,) = entry.subentries.values()
    flows = hass.config_entries.subentries

    result = await flows.async_init(
        (entry.entry_id, "custom"),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": subentry.subentry_id},
    )
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "utility"})
    result = await flows.async_configure(
        result["flow_id"], {"name": "LPG tank", "icon": "mdi:fire-circle"}
    )
    result = await flows.async_configure(result["flow_id"], {**RATES, "base_rate": 2.0})
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "utility_usage"})
    result = await flows.async_configure(result["flow_id"], TYPICAL)
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    price = _state(hass, "sensor.lpg_tank_price")
    assert (price.state, price.attributes["icon"]) == ("2.0", "mdi:fire-circle")


async def test_reconfigure_of_the_integration_leaves_utilities_to_their_own_rows(
    hass: HomeAssistant,
) -> None:
    await add_first(hass, "LPG tank", "l", TYPICAL)
    entry = _entry(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )

    assert result["reason"] == "no_tariff"
