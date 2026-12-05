"""The pages of a custom utility, driven the way a person fills them in."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs.const import DOMAIN

RATES: dict[str, Any] = {
    "base_rate_name": "Standard",
    "base_rate": 1.0,
    "standing_charge": 0.1,
    "levy": 0.0,
    "vat_rate": 0.0,
    "vat_included": False,
    "bill_start_day": 1,
}
NIGHT = {"name": "Night", "rate": 0.5, "start": "23:00:00", "end": "08:00:00"}


async def add_first(
    hass: HomeAssistant, name: str, unit: str, usage: dict[str, Any], *periods: dict[str, Any]
) -> Any:
    """Set the integration up with a custom utility as its first tariff."""
    flows = hass.config_entries.flow
    result = await flows.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flows.async_configure(result["flow_id"], {"service": "custom"})
    return await _pages(hass, flows, result, (_named(name, unit), usage), periods)


async def add_another(
    hass: HomeAssistant, name: str, unit: str, usage: dict[str, Any], *periods: dict[str, Any]
) -> Any:
    """Add one more custom utility from the integration's page."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flows = hass.config_entries.subentries
    result = await flows.async_init((entry.entry_id, "custom"), context={"source": SOURCE_USER})
    return await _pages(hass, flows, result, (_named(name, unit), usage), periods)


def _named(name: str, unit: str) -> dict[str, str]:
    """The first page: the form offers each unit by its name in lower case."""
    return {"name": name, "unit": unit.lower()}


async def _pages(
    hass: HomeAssistant,
    flows: Any,
    result: Any,
    answers: tuple[dict[str, Any], dict[str, Any]],
    periods: tuple[dict[str, Any], ...],
) -> Any:
    """From the name page to the end. Stops at the first page that refuses what it was given."""
    utility, usage = answers
    assert result["step_id"] == "utility"
    result = await flows.async_configure(result["flow_id"], utility)
    if result["step_id"] != "utility_rates":
        return result
    result = await flows.async_configure(result["flow_id"], RATES)
    for period in periods:
        result = await flows.async_configure(result["flow_id"], {"next_step_id": "utility_period"})
        result = await flows.async_configure(result["flow_id"], period)
    result = await flows.async_configure(result["flow_id"], {"next_step_id": "utility_usage"})
    result = await flows.async_configure(result["flow_id"], usage)
    await hass.async_block_till_done()
    return result
