"""A discount that lasts a set number of months ends on its day and the standard rate follows."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, write_store
from tests.support.fuel import DATA, setup_fuel
from tests.support.manual import BASE, flow_step, to_base_form

# 0.30 a kWh, 9% VAT: 0.327 at the standard rate and 0.2943 with 10% off the energy.
STANDARD, DISCOUNTED = "0.327", "0.2943"


async def _make(hass: HomeAssistant, *, months: int, signed_up: str | None) -> None:
    await hass.config.async_set_time_zone("Europe/Dublin")
    result = await to_base_form(hass)
    rates = {**BASE, "discount_rate": 10.0, "discount_months": months}
    result = await flow_step(hass, result, rates)
    result = await flow_step(hass, result, {"next_step_id": "manual_done"})
    result = await flow_step(hass, result, {"signed_up_on": signed_up} if signed_up else {})
    await hass.async_block_till_done()


def _state(hass: HomeAssistant, name: str) -> str:
    state = hass.states.get(f"sensor.electricity_tariff_{name}")
    assert state is not None
    return state.state


async def test_a_running_discount_prices_now_and_the_end_day_is_the_next_change(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await _make(hass, months=6, signed_up="2026-09-01")

    assert _state(hass, "import_price") == DISCOUNTED
    change = hass.states.get("sensor.electricity_tariff_next_tariff_change")
    assert change is not None
    assert change.state == "2027-03-01T00:00:00+00:00"
    assert change.attributes["import_prices_after"] == {"Day": 0.327}


async def test_an_ended_discount_is_priced_at_the_standard_rate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await _make(hass, months=6, signed_up="2026-01-01")

    assert _state(hass, "import_price") == STANDARD
    assert _state(hass, "next_tariff_change") == "unknown"


async def test_the_price_switches_when_the_end_day_arrives(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await _make(hass, months=6, signed_up="2026-09-01")
    assert _state(hass, "import_price") == DISCOUNTED

    freezer.move_to("2027-03-01 12:00:00+00:00")
    await hass.config_entries.async_reload(hass.config_entries.async_entries("utility_tariffs")[0].entry_id)
    await hass.async_block_till_done()

    assert _state(hass, "import_price") == STANDARD


async def test_without_a_sign_up_day_the_discount_never_ends(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await _make(hass, months=6, signed_up=None)

    assert _state(hass, "import_price") == DISCOUNTED
    assert _state(hass, "next_tariff_change") == "unknown"


async def test_a_discount_with_no_length_never_ends(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await _make(hass, months=0, signed_up="2026-01-01")

    assert _state(hass, "import_price") == DISCOUNTED


# A store plan whose 10% discount lasts six months and needs a direct debit.
PLAN_BILL = {"total": {
    "kind": "tax", "name": "VAT", "mode": "included", "percent": "$country.vat_percent",
    "of": {"kind": "sum", "of": {
        "energy": {"kind": "adjust", "name": "New customer", "percent": "-10", "term_months": 6,
                   "requires": ["direct_debit"], "of": {"kind": "energy_by_band", "round_bands": True}},
        "standing": {"kind": "per_day"}}}}}
PLAN = {**DATA, "tariff": "promo", "area": "all", "name": "P Promo"}


@pytest.fixture
def promo(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    folder = write_store(tmp_path, {"p/promo/1.json": flat("0.25", bill=PLAN_BILL)})
    build_store(folder)
    access = TariffStoreAccess(hass, AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache()))
    monkeypatch.setattr(coordinator, "store_access", lambda _hass, _service="electricity": access)
    monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)


async def test_a_store_discount_ends_on_its_day_when_the_conditions_are_met(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, promo: None
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await setup_fuel(hass, PLAN, {"signed_up_on": "2026-09-01", "conditions": ["direct_debit"]})

    assert _price(hass) == "0.225"
    change = hass.states.get("sensor.electricity_tariff_next_tariff_change")
    assert change is not None and change.state == "2027-03-01T00:00:00+00:00"
    assert change.attributes["import_prices_after"] == {"All day": 0.25}


async def test_a_store_discount_is_left_out_when_the_condition_is_not_met(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, promo: None
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await setup_fuel(hass, PLAN, {"signed_up_on": "2026-09-01"})

    assert _price(hass) == "0.25"
    assert _state(hass, "next_tariff_change") == "unknown"


async def test_without_a_sign_up_day_only_the_conditions_apply(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, promo: None
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await setup_fuel(hass, PLAN, {"conditions": ["direct_debit"]})

    assert _price(hass) == "0.225"
    assert _state(hass, "next_tariff_change") == "unknown"


def _price(hass: HomeAssistant) -> str:
    return _state(hass, "import_price")


async def test_the_end_of_a_discount_is_an_attribute_and_a_repair_two_weeks_before(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2027-02-10 12:00:00+00:00")  # 19 days before the discount ends
    await _make(hass, months=6, signed_up="2026-09-01")

    price = hass.states.get("sensor.electricity_tariff_import_price")
    assert price is not None
    assert price.attributes["discount_ends"] == "2027-03-01"
    assert price.attributes["standard_price"] == {"Day": 0.327}
    assert _issue(hass) is None

    freezer.move_to("2027-02-20 12:00:00+00:00")  # 9 days before
    await hass.config_entries.async_reload(_entry(hass).entry_id)
    await hass.async_block_till_done()

    issue = _issue(hass)
    assert issue is not None
    assert issue.translation_placeholders == {
        "tariff": "My plan", "date": "2027-03-01", "price": "0.327 EUR/kWh",
    }


async def test_nothing_is_added_and_no_repair_is_raised_without_a_discount_end(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to("2026-11-14 12:00:00+00:00")
    await _make(hass, months=0, signed_up="2026-09-01")

    price = hass.states.get("sensor.electricity_tariff_import_price")
    assert price is not None
    assert "discount_ends" not in price.attributes
    assert "standard_price" not in price.attributes
    assert _issue(hass) is None


def _entry(hass: HomeAssistant):
    return hass.config_entries.async_entries(DOMAIN)[0]


def _issue(hass: HomeAssistant):
    sub = next(iter(_entry(hass).subentries.values()))
    return ir.async_get(hass).async_get_issue(DOMAIN, f"discount_ending_{sub.subentry_id}")
