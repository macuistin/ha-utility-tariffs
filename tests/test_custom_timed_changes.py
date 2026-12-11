"""The timed rates of a dated price change, set by the action and by the pages."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_RECONFIGURE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.fuel import NOON
from tests.support.utility import NIGHT, RATES, add_first

TYPICAL = {"typical_amount": 60.0, "typical_per": "month"}
FORM = {k: v for k, v in RATES.items() if k != "bill_start_day"}
TIMED = {"name": "Night", "rate": 0.4, "start": "23:00:00", "end": "08:00:00"}


@pytest.fixture(autouse=True)
async def _home(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Any
) -> None:
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    hass.config.currency = "EUR"
    hass.config.country = "IE"
    await add_first(hass, "LPG tank", "l", TYPICAL, NIGHT)


async def _call(hass: HomeAssistant, action: str, **data: Any) -> Any:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    return await hass.services.async_call(
        DOMAIN, action, {"config_entry_id": entry.entry_id, "utility": "LPG tank", **data},
        blocking=True, return_response=True,
    )


async def _periods(hass: HomeAssistant, index: int) -> list[dict[str, Any]]:
    listed = await _call(hass, "get_rates")
    return list(listed["rates"][index]["rates"].get("periods", []))


async def test_a_new_change_copies_the_timed_rates_in_force(hass: HomeAssistant) -> None:
    await _call(hass, "set_rates", **{"from": "2026-12-20", "base_rate": 1.1})

    assert [p["name"] for p in await _periods(hass, 1)] == ["Night"]


async def test_the_action_replaces_the_timed_rates_of_a_change(hass: HomeAssistant) -> None:
    await _call(
        hass, "set_rates",
        **{"from": "2026-12-20", "periods": [{**TIMED, "start": "22:00", "days": ["sat", "sun"]}]},
    )

    (period,) = await _periods(hass, 1)
    assert period["rate"] == 0.4
    assert period["start"] == "22:00:00"
    assert period["days"] == ["sat", "sun"]
    assert [p["rate"] for p in await _periods(hass, 0)] == [0.5]  # the first set is unchanged


async def test_the_action_clears_the_timed_rates_with_an_empty_list(hass: HomeAssistant) -> None:
    await _call(hass, "set_rates", **{"from": "2026-12-20", "periods": []})

    assert await _periods(hass, 1) == []


async def test_a_timed_rate_that_starts_and_ends_together_is_refused(
    hass: HomeAssistant,
) -> None:
    with pytest.raises(ServiceValidationError):
        await _call(
            hass, "set_rates",
            **{"from": "2026-12-20", "periods": [{**TIMED, "end": "23:00:00"}]},
        )


async def _open(hass: HomeAssistant) -> tuple[Any, Any]:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    (subentry,) = entry.subentries.values()
    flows = hass.config_entries.subentries
    result = await flows.async_init(
        (entry.entry_id, "custom"),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": subentry.subentry_id},
    )
    return flows, await flows.async_configure(result["flow_id"], {"next_step_id": "rate_changes"})


async def test_the_page_changes_the_timed_rates_of_a_change(hass: HomeAssistant) -> None:
    flows, result = await _open(hass)
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_add"})
    result = await flows.async_configure(
        result["flow_id"], {**FORM, "start": "2026-12-20", "edit_timed": True}
    )
    assert result["step_id"] == "rate_timed"
    assert "Night" in result["description_placeholders"]["timed"]

    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_timed_clear"})
    assert result["description_placeholders"]["timed"] == "None"
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_timed_add"})
    result = await flows.async_configure(result["flow_id"], {**TIMED, "holidays": "normal"})
    assert result["step_id"] == "rate_timed"
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_timed_done"})
    assert result["step_id"] == "rate_check"
    await flows.async_configure(result["flow_id"], {})

    assert [p["rate"] for p in await _periods(hass, 1)] == [0.4]


async def test_the_page_refuses_a_timed_rate_that_starts_and_ends_together(
    hass: HomeAssistant,
) -> None:
    flows, result = await _open(hass)
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_add"})
    result = await flows.async_configure(
        result["flow_id"], {**FORM, "start": "2026-12-20", "edit_timed": True}
    )
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "rate_timed_add"})

    result = await flows.async_configure(
        result["flow_id"], {**TIMED, "end": "23:00:00", "holidays": "normal"}
    )

    assert result["errors"] == {"base": "empty_period"}
