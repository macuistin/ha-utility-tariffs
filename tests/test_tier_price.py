"""Import price follows the block of a tier table the bill period has reached."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.const import CONF_BILL_START_DAY, CONF_IMPORT_ENERGY
from custom_components.utility_tariffs.diagnostics import async_get_config_entry_diagnostics
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel, state_of
from tests.support.meters import METER, book_import, set_meter

FLAT = {**DATA, "tariff": "flat", "area": "all"}
# The first 1,000 kWh of a month at 0.10 and the rest at 0.15, with fuel at 0.04 on every kWh.
TIERS = {"total": {"kind": "sum", "of": {
    "energy": {"kind": "tiered_energy", "limits": "month", "blocks": {
        "first": {"from_kwh": "0", "upto_kwh": "1000", "price": "0.1"},
        "rest": {"from_kwh": "1000", "price": "0.15"}}},
    "fuel": {"kind": "per_kwh", "amount": "0.04"},
    "standing": {"kind": "per_day"},
}}}

Follow = Callable[..., Any]


@pytest.fixture
def follow(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Follow:
    """Follow the one plan of a store, which has a tier table unless *tiers* is false."""

    async def go(options: dict[str, Any] | None = None, *, tiers: bool = True) -> Any:
        doc = flat("0.1", **({"bill": TIERS} if tiers else {}))
        folder = write_store(tmp_path, {"p/flat/1.json": doc})
        build_store(folder)
        store = AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
        access = TariffStoreAccess(hass, store)
        for module in (plan_steps, coordinator):
            monkeypatch.setattr(module, "store_access", lambda _h, _s="electricity": access)
        set_meter(hass, METER, 100)
        entry = await setup_fuel(hass, FLAT, options)
        return coordinator_of(entry)

    freezer.move_to(NOON)
    return go


async def _refresh(hass: HomeAssistant, followed: Any) -> None:
    followed.async_update_listeners()
    await hass.async_block_till_done()


async def test_the_price_steps_up_once_the_bill_period_passes_the_limit(
    hass: HomeAssistant, follow: Follow
) -> None:
    followed = await follow({CONF_IMPORT_ENERGY: METER})
    assert float(state_of(hass, "import_price")) == pytest.approx(0.14)

    book_import(followed.accountant, 999, hour=9)
    await _refresh(hass, followed)
    assert float(state_of(hass, "import_price")) == pytest.approx(0.14)

    book_import(followed.accountant, 2, hour=10)
    await _refresh(hass, followed)
    assert float(state_of(hass, "import_price")) == pytest.approx(0.19)


async def test_energy_of_the_bill_period_before_does_not_count(
    hass: HomeAssistant, follow: Follow
) -> None:
    # The bill starts on the 14th, the day of the test, and the energy is booked on the 13th.
    followed = await follow({CONF_IMPORT_ENERGY: METER, CONF_BILL_START_DAY: 14})
    book_import(followed.accountant, 1500, hour=9, day=13)
    await _refresh(hass, followed)
    assert float(state_of(hass, "import_price")) == pytest.approx(0.14)


async def test_without_an_import_meter_the_price_is_the_one_heavy_use_pays(
    hass: HomeAssistant, follow: Follow
) -> None:
    await follow()
    # Nothing counts the period's kWh, so the price stays the tariff's own: the last block's.
    assert float(state_of(hass, "import_price")) == pytest.approx(0.19, abs=0.001)


async def test_a_plan_with_no_tier_table_keeps_the_price_of_its_band(
    hass: HomeAssistant, follow: Follow
) -> None:
    followed = await follow({CONF_IMPORT_ENERGY: METER}, tiers=False)
    book_import(followed.accountant, 1500, hour=9)
    await _refresh(hass, followed)
    assert state_of(hass, "import_price") == "0.1"



async def test_the_report_shows_what_the_tier_price_was_worked_out_from(
    hass: HomeAssistant, follow: Follow, caplog: pytest.LogCaptureFixture
) -> None:
    followed = await follow({CONF_IMPORT_ENERGY: METER})
    book_import(followed.accountant, 1200, hour=9)
    caplog.set_level("DEBUG", logger="custom_components.utility_tariffs.priced")
    await _refresh(hass, followed)
    state_of(hass, "import_price")

    report = await async_get_config_entry_diagnostics(hass, followed.config_entry)

    held = report["fuels"]["electricity"]["coordinator"]
    assert held["bill_period_start"] == "2026-11-01"
    assert held["bill_kwh_counted"] == pytest.approx(1200)
    assert held["price_of_next_kwh"] == pytest.approx(0.19)
    assert "1200" in caplog.text and "0.190000" in caplog.text


async def test_the_price_says_which_step_the_bill_has_reached_and_how_far_it_is_from_the_next(
    hass: HomeAssistant, follow: Follow
) -> None:
    followed = await follow({CONF_IMPORT_ENERGY: METER})
    book_import(followed.accountant, 400, hour=9)
    await _refresh(hass, followed)
    state = hass.states.get("sensor.electricity_tariff_import_price")

    assert state is not None
    assert state.attributes["tier"] == 1
    assert state.attributes["tier_count"] == 2
    assert state.attributes["tier_kwh_used"] == pytest.approx(400)
    assert state.attributes["tier_kwh_left"] == pytest.approx(600)
    assert state.attributes["tier_price"] == pytest.approx(0.14)
    assert state.attributes["next_tier_price"] == pytest.approx(0.19)


async def test_past_the_limit_the_last_step_has_nothing_left(
    hass: HomeAssistant, follow: Follow
) -> None:
    followed = await follow({CONF_IMPORT_ENERGY: METER})
    book_import(followed.accountant, 1200, hour=9)
    await _refresh(hass, followed)
    state = hass.states.get("sensor.electricity_tariff_import_price")

    assert state is not None
    assert state.attributes["tier"] == 2
    assert state.attributes["tier_kwh_left"] is None
    assert state.attributes["next_tier_price"] is None


async def test_a_plan_with_no_tiers_shows_no_step(hass: HomeAssistant, follow: Follow) -> None:
    followed = await follow({CONF_IMPORT_ENERGY: METER}, tiers=False)
    book_import(followed.accountant, 400, hour=9)
    await _refresh(hass, followed)
    state = hass.states.get("sensor.electricity_tariff_import_price")

    assert state is not None
    assert "tier" not in state.attributes
