"""The pages that add, edit and remove the dated rates of a utility of your own."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON
from tests.support.utility import RATES, add_first

TYPICAL = {"typical_amount": 60.0, "typical_per": "month"}  # the test clock is 14 November 2026
FORM = {k: v for k, v in RATES.items() if k != "bill_start_day"}


@pytest.fixture(autouse=True)
async def _home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Any
) -> None:
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    hass.config.currency = "EUR"
    hass.config.country = "IE"
    await add_first(hass, "LPG tank", "l", TYPICAL)


async def _open(hass: HomeAssistant) -> Any:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    (subentry,) = entry.subentries.values()
    flows = hass.config_entries.subentries
    result = await flows.async_init(
        (entry.entry_id, "custom"),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": subentry.subentry_id},
    )
    assert result["step_id"] == "reconfigure"
    return flows, await flows.async_configure(result["flow_id"], {"next_step_id": "rate_changes"})


def _saved(hass: HomeAssistant) -> list[dict[str, Any]]:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    (subentry,) = entry.subentries.values()
    return list(subentry.data.get("rate_changes", []))


async def _add(flows: Any, result: Any, start: str, rate: float) -> Any:
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_add"})
    return await flows.async_configure(
        result["flow_id"], {**FORM, "start": start, "base_rate": rate}
    )


async def test_the_menu_says_what_is_in_force_and_offers_only_add_until_there_is_a_change(
    hass: HomeAssistant,
) -> None:
    _flows, result = await _open(hass)

    assert result["step_id"] == "rate_changes"
    assert result["menu_options"] == ["rate_add"]
    assert "In force now: 1 EUR/L" in result["description_placeholders"]["summary"]


async def test_a_change_in_the_future_is_checked_then_saved_without_a_rebuild(
    hass: HomeAssistant,
) -> None:
    flows, result = await _open(hass)

    result = await _add(flows, result, "2026-12-20", 1.1)
    assert result["step_id"] == "rate_check"
    assert "nothing is rebuilt" in result["description_placeholders"]["where"]
    result = await flows.async_configure(result["flow_id"], {})

    assert result["step_id"] == "rate_changes"
    assert result["menu_options"] == ["rate_add", "rate_pick"]
    assert "Next: 1.1 EUR/L on 2026-12-20" in result["description_placeholders"]["summary"]
    assert [row["from"] for row in _saved(hass)] == ["2026-12-20"]


async def test_a_change_in_the_past_says_how_many_days_it_rebuilds_and_takes_effect(
    hass: HomeAssistant,
) -> None:
    flows, result = await _open(hass)

    result = await _add(flows, result, "2026-11-10", 1.3)
    assert "rebuilds 5 days" in result["description_placeholders"]["where"]
    await flows.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()

    price = hass.states.get("sensor.lpg_tank_price")
    assert price is not None
    assert price.state == "1.3"


async def test_a_day_that_has_a_change_shows_an_error_on_the_start_field(
    hass: HomeAssistant,
) -> None:
    flows, result = await _open(hass)
    result = await _add(flows, result, "2026-12-20", 1.1)
    result = await flows.async_configure(result["flow_id"], {})

    again = await _add(flows, result, "2026-12-20", 1.2)

    assert again["type"] is FlowResultType.FORM
    assert again["step_id"] == "rate_add"
    assert again["errors"] == {"start": "day_used"}


async def test_a_change_can_be_moved_and_then_removed(hass: HomeAssistant) -> None:
    flows, result = await _open(hass)
    result = await _add(flows, result, "2026-12-20", 1.1)
    result = await flows.async_configure(result["flow_id"], {})

    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_pick"})
    result = await flows.async_configure(result["flow_id"], {"day": "2026-12-20"})
    assert result["step_id"] == "rate_edit"
    result = await flows.async_configure(
        result["flow_id"], {**FORM, "start": "2026-12-22", "base_rate": 1.15, "remove": False}
    )
    result = await flows.async_configure(result["flow_id"], {})
    assert [row["from"] for row in _saved(hass)] == ["2026-12-22"]

    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_pick"})
    result = await flows.async_configure(result["flow_id"], {"day": "2026-12-22"})
    result = await flows.async_configure(
        result["flow_id"], {**FORM, "start": "2026-12-22", "remove": True}
    )
    await flows.async_configure(result["flow_id"], {})

    assert _saved(hass) == []


async def test_a_utility_can_be_made_with_an_earlier_price_change(hass: HomeAssistant) -> None:
    from homeassistant.config_entries import SOURCE_USER

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flows = hass.config_entries.subentries
    result = await flows.async_init((entry.entry_id, "custom"), context={"source": SOURCE_USER})
    result = await flows.async_configure(result["flow_id"], {"name": "Water", "unit": "m3"})
    result = await flows.async_configure(result["flow_id"], RATES)
    assert "rate_add" in result["menu_options"]
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_add"})
    result = await flows.async_configure(
        result["flow_id"], {**FORM, "start": "2026-06-01", "base_rate": 2.0}
    )
    assert result["step_id"] == "utility_more"
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "utility_usage"})
    result = await flows.async_configure(result["flow_id"], TYPICAL)
    await hass.async_block_till_done()

    water = next(s for s in entry.subentries.values() if s.title == "Water")
    assert [row["from"] for row in water.data["rate_changes"]] == ["2026-06-01"]
