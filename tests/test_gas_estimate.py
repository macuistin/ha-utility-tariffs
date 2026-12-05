"""A gas plan from the store with no meter: an estimated bill from a typical use."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.options_support import configure
from tests.support.building import build_store
from tests.support.fixtures import flat, write_store
from tests.support.fuel import GAS, NOON, options_of, setup_fuel

TYPICAL = {"typical_amount": 300, "typical_per": "month"}
BILL = "sensor.gas_tariff_estimated_bill"
TIERS = {"total": {"kind": "sum", "of": {
    "standing": {"kind": "per_day"},
    "energy": {"kind": "tiered_energy", "limits": "period", "blocks": {
        "first": {"from_kwh": "0", "upto_kwh": "100", "price": "0.1"},
        "rest": {"from_kwh": "100", "price": "0.05"}}},
}}}
LOAD = {"total": {"kind": "sum", "of": {"fixed": {
    "kind": "connected_load", "load": "sanctioned", "bands": {"all": {"price": "10"}}}}}}

Follow = Callable[..., Any]


@pytest.fixture
def follow(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Follow:
    """Follow a gas plan of a store holding one plan, built from the given changes."""

    async def go(options: dict[str, Any], **changes: Any) -> Any:
        folder = write_store(tmp_path, {"p/flat/1.json": flat("0.07", service="gas", **changes)})
        build_store(folder)
        store = AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
        access = TariffStoreAccess(hass, store)
        for module in (plan_steps, coordinator):
            monkeypatch.setattr(module, "store_access", lambda _h, _s="electricity": access)
        return await setup_fuel(hass, GAS, options)

    freezer.move_to(NOON)
    return go


async def test_a_stored_gas_plan_with_no_meter_is_estimated(
    hass: HomeAssistant, follow: Follow
) -> None:
    await follow(TYPICAL)

    bill = hass.states.get(BILL)

    assert bill is not None
    # November: 300 kWh at 0.07 and 30 days at 0.5
    assert float(bill.state) == pytest.approx(36.0, abs=0.01)
    assert bill.attributes["estimate"] is True
    assert bill.attributes["unit"] == "kWh"


async def test_a_tiered_plan_is_estimated_block_by_block(
    hass: HomeAssistant, follow: Follow
) -> None:
    await follow(TYPICAL, bill=TIERS)

    bill = hass.states.get(BILL)

    assert bill is not None
    # 100 at 0.1, 200 at 0.05 and 30 days at 0.5, with the tax in the prices
    assert float(bill.state) == pytest.approx(35.0, abs=0.01)


async def test_the_clock_change_month_gives_a_whole_months_bill(
    hass: HomeAssistant, follow: Follow, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-03-29 12:00:00+00:00")
    await follow(TYPICAL)

    bill = hass.states.get(BILL)

    assert bill is not None
    assert float(bill.state) == pytest.approx(300 * 0.07 + 31 * 0.5, abs=0.01)
    assert bill.attributes["days_in_period"] == 31


async def test_a_plan_the_library_refuses_says_why_and_gives_no_figure(
    hass: HomeAssistant, follow: Follow
) -> None:
    await follow(TYPICAL, bill=LOAD)

    bill = hass.states.get(BILL)

    assert bill is not None
    assert bill.state == "unknown"
    assert bill.attributes["cannot_estimate"]
    assert "usage" not in bill.attributes


async def test_a_stated_connected_load_lets_the_plan_be_estimated(
    hass: HomeAssistant, follow: Follow
) -> None:
    await follow({**TYPICAL, "connected_load_kw": 5}, bill=LOAD)

    bill = hass.states.get(BILL)

    assert bill is not None
    # 10 for each of the 5 kW
    assert float(bill.state) == pytest.approx(50.0, abs=0.01)
    assert "cannot_estimate" not in bill.attributes


async def test_with_no_typical_use_there_is_no_estimate(
    hass: HomeAssistant, follow: Follow
) -> None:
    await follow({})

    assert hass.states.get(BILL) is None


async def test_the_gas_meters_page_sets_and_clears_the_typical_use(
    hass: HomeAssistant, follow: Follow
) -> None:
    entry = await follow({})

    await configure(hass, entry.entry_id, meters_gas=TYPICAL)
    await hass.async_block_till_done()
    assert options_of(entry, "gas") == {"typical_amount": 300.0, "typical_per": "month"}
    assert hass.states.get(BILL) is not None

    await configure(hass, entry.entry_id, meters_gas={})
    await hass.async_block_till_done()
    assert options_of(entry, "gas") == {}
