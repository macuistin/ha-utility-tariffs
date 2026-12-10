"""A closed bill is priced under the set of own rates in force on each of its days."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.const import CONF_IMPORT_ENERGY, CONF_MANUAL, DOMAIN
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel
from tests.support.manual import BASE
from tests.support.meters import METER

LAST_BILL = "sensor.electricity_tariff_last_bill"
PLAIN = {
    **BASE, "timezone": "Europe/Dublin", "periods": [], "bill_start_day": 1,
    "standing_charge": 0.0, "levy": 0.0, "vat_rate": 0.0, "export_rate": 0.0,
    "base_rate": 0.30,
}


async def _last_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, changes: list[dict[str, object]]
) -> float:
    """The last bill of a utility of your own that used 4 kWh on 10 October and 4 on 20 October."""
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    data = {**DATA, CONF_MANUAL: PLAIN, "rate_changes": changes}
    entry = await setup_fuel(hass, data, options={CONF_IMPORT_ENERGY: METER})
    accountant = coordinator_of(entry).accountant
    assert accountant is not None
    for day in (10, 20):
        start = datetime(2026, 10, day, 10, tzinfo=timezone.utc)
        accountant.store.record(SlotEnergy(flows={"import": 4.0}), start, start.replace(minute=30))
    coordinator_of(entry).async_update_listeners()
    await hass.async_block_till_done()
    state = hass.states.get(LAST_BILL)
    assert state is not None
    assert hass.config_entries.async_entries(DOMAIN)
    return float(state.state)


async def test_a_change_inside_the_last_bill_prices_each_day_at_its_own_rate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    change = {"from": "2026-10-16", "rates": {**PLAIN, "base_rate": 0.60}}

    total = await _last_bill(hass, freezer, [change])

    assert total == 3.6  # 4 kWh at 0.30 and 4 kWh at 0.60, not 8 kWh at today's 0.60


async def test_a_change_before_the_last_bill_prices_all_of_it_at_the_new_rate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    change = {"from": "2026-09-20", "rates": {**PLAIN, "base_rate": 0.60}}

    assert await _last_bill(hass, freezer, [change]) == 4.8


async def test_without_a_change_the_last_bill_is_priced_as_before(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    assert await _last_bill(hass, freezer, []) == 2.4
