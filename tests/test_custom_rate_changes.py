"""Dated rates of a utility of your own: add, replace, remove and read them with the actions."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.utility_tariffs.const import DOMAIN, MAX_RATE_CHANGES
from custom_components.utility_tariffs.manual import (
    RateChangeError,
    revisions_between,
    with_change,
    without_change,
)
from tests.support.fuel import NOON
from tests.support.utility import RATES, add_first

TYPICAL = {"typical_amount": 60.0, "typical_per": "month"}  # the test clock is 14 November 2026


@pytest.fixture(autouse=True)
async def _home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Any
) -> None:
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    hass.config.currency = "EUR"
    hass.config.country = "IE"
    await add_first(hass, "LPG tank", "l", TYPICAL)


async def _call(hass: HomeAssistant, action: str, **data: Any) -> Any:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    return await hass.services.async_call(
        DOMAIN, action, {"config_entry_id": entry.entry_id, "utility": "LPG tank", **data},
        blocking=True, return_response=True,
    )


def _price(hass: HomeAssistant) -> str:
    state = hass.states.get("sensor.lpg_tank_price")
    assert state is not None
    assert state.attributes["unit_of_measurement"] == "EUR/L"
    return state.state


async def test_a_change_that_starts_in_the_future_is_kept_and_changes_nothing_yet(
    hass: HomeAssistant,
) -> None:
    done = await _call(hass, "set_rates", **{"from": "2026-12-20", "base_rate": 1.1})

    assert done == {"rebuilt": False, "first_day": None, "hours_written": 0}
    assert _price(hass) == "1.0"
    listed = await _call(hass, "get_rates")
    assert [row["from"] for row in listed["rates"]] == [None, "2026-12-20"]
    assert listed["rates"][1]["rates"]["base_rate"] == 1.1
    assert listed["rates"][1]["rates"]["standing_charge"] == RATES["standing_charge"]
    assert listed["in_force"]["base_rate"] == 1.0


async def test_a_change_starting_today_takes_effect_without_a_reload(hass: HomeAssistant) -> None:
    done = await _call(hass, "set_rates", base_rate=1.25)  # no day means today

    assert done["rebuilt"] is True
    assert done["first_day"] == "2026-11-14"
    assert _price(hass) == "1.25"


async def test_a_day_that_has_a_change_is_refused_unless_it_is_replaced(
    hass: HomeAssistant,
) -> None:
    await _call(hass, "set_rates", **{"from": "2026-12-20", "base_rate": 1.1})

    with pytest.raises(ServiceValidationError) as refused:
        await _call(hass, "set_rates", **{"from": "2026-12-20", "base_rate": 1.2})
    await _call(hass, "set_rates", **{"from": "2026-12-20", "base_rate": 1.2, "replace": True})

    assert refused.value.translation_key == "change_exists"
    listed = await _call(hass, "get_rates")
    assert [row["rates"]["base_rate"] for row in listed["rates"]] == [1.0, 1.2]


async def test_a_removed_change_goes_back_to_the_one_before_it(hass: HomeAssistant) -> None:
    await _call(hass, "set_rates", **{"from": "2026-10-01", "base_rate": 0.9})
    await _call(hass, "set_rates", base_rate=1.25)
    assert _price(hass) == "1.25"

    done = await _call(hass, "remove_rates", **{"from": "2026-11-14"})

    assert done["rebuilt"] is True
    assert _price(hass) == "0.9"
    with pytest.raises(ServiceValidationError) as refused:
        await _call(hass, "remove_rates", **{"from": "2026-11-14"})
    assert refused.value.translation_key == "no_such_change"


def test_changes_are_kept_in_day_order_with_a_change_added_between_two_others() -> None:
    data: dict[str, Any] = {"manual": {"base_rate": 1.0}}
    for day in (date(2026, 9, 1), date(2026, 3, 1), date(2026, 6, 1)):
        data["rate_changes"] = with_change(data, day, {"base_rate": day.month})

    assert [row["from"] for row in data["rate_changes"]] == ["2026-03-01", "2026-06-01", "2026-09-01"]
    assert [r["from"] for r in without_change(data, date(2026, 6, 1))] == [
        "2026-03-01", "2026-09-01",
    ]


def test_a_utility_holds_at_most_one_hundred_changes_and_a_full_one_can_still_replace() -> None:
    data: dict[str, Any] = {"manual": {}, "rate_changes": []}
    for n in range(MAX_RATE_CHANGES):
        data["rate_changes"] = with_change(data, date.fromordinal(739000 + n), {"n": n})

    with pytest.raises(RateChangeError, match="too_many_changes"):
        with_change(data, date.fromordinal(740000), {})
    assert len(with_change(data, date.fromordinal(739000), {}, replace_day=True)) == MAX_RATE_CHANGES


def test_a_period_is_priced_under_the_set_in_force_on_each_day() -> None:
    from utility_tariffs_lib.tariff import Revision

    first, second, third = (object(), object(), object())
    revisions = [
        Revision(date(2000, 1, 1), first),  # type: ignore[arg-type]
        Revision(date(2026, 3, 1), second),  # type: ignore[arg-type]
        Revision(date(2026, 9, 1), third),  # type: ignore[arg-type]
    ]

    found = revisions_between(revisions, date(2026, 2, 1), date(2026, 10, 1))

    assert [(r.first_day, r.definition) for r in found] == [
        (date(2026, 2, 1), first), (date(2026, 3, 1), second), (date(2026, 9, 1), third),
    ]


async def test_the_price_sensor_lists_the_changes_and_the_dashboard_card_shows_them(
    hass: HomeAssistant,
) -> None:
    from pathlib import Path

    import yaml
    from homeassistant.helpers.template import Template

    assert hass.states.get("sensor.lpg_tank_price") is not None
    assert "price_changes" not in hass.states.get("sensor.lpg_tank_price").attributes  # type: ignore[union-attr]
    await _call(hass, "set_rates", **{"from": "2026-10-01", "base_rate": 0.9})
    await _call(hass, "set_rates", **{"from": "2026-12-20", "base_rate": 1.1})

    attributes = hass.states.get("sensor.lpg_tank_price").attributes  # type: ignore[union-attr]
    assert attributes["price_changes"] == [
        {"from": None, "price": 1.0},
        {"from": "2026-10-01", "price": 0.9},
        {"from": "2026-12-20", "price": 1.1},
    ]

    root = Path(__file__).parents[1]
    view = yaml.safe_load(
        (root / "custom_components/utility_tariffs/dashboard_custom.yaml").read_text()
    )["views"][0]
    cards = [c for s in view["sections"] for c in s["cards"] if c.get("type") == "markdown"]
    content = next(c["content"] for c in cards if "Price changes" in c["content"])
    text = Template(content.replace("custom_utility", "lpg_tank"), hass).async_render()

    assert "| the first prices | 1.000 |  |" in text
    assert "| 2026-10-01 | 0.900 | in force now |" in text
    assert "| 2026-12-20 | 1.100 | coming |" in text
