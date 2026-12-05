"""The typed-in tariff pages of the setup flow, up to the base rates form."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant

from custom_components.utility_tariffs.const import DOMAIN

BASE = {
    "name": "My plan",
    "country": "IE",
    "currency": "EUR",
    "base_rate_name": "Day",
    "base_rate": 0.30,
    "export_rate": 0.19,
    "standing_charge": 0.60,
    "levy": 1.5,
    "discount_rate": 0.0,
    "vat_rate": 9.0,
    "vat_included": False,
    "bill_start_day": 5,
}


async def flow_step(hass: HomeAssistant, result: Any, user_input: dict[str, Any]) -> Any:
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def to_base_form(hass: HomeAssistant) -> Any:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flow_step(hass, result, {"service": "electricity"})
    result = await flow_step(hass, result, {"country": "IE"})
    result = await flow_step(hass, result, {"tariff": "Type in my own rates"})
    assert result["step_id"] == "manual_template"
    return await flow_step(hass, result, {"template": "blank"})
