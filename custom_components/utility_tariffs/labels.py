"""The few words a sensor puts in an attribute, in the language of the home.

An attribute cannot be translated by the frontend, so these are read once from the `label`
selector in the translations when the fuel starts. English stands in for a key a language lacks.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

ENGLISH = {
    "total": "Total",
    "energy_held": "Energy held in the battery",
    "battery_wear": "Battery wear",
    "cheapest_of": "Cheapest of {count}",
    "rank_of": "{rank} of {count}",
    "on_record": "{count} on record",
    "none_on_record": "None on record",
}


class Labels:
    """Words by key, with their placeholders filled in."""

    def __init__(self, texts: dict[str, str] | None = None) -> None:
        self._texts = {**ENGLISH, **(texts or {})}

    def text(self, key: str, **values: object) -> str:
        """The words for *key*. A translation with a broken placeholder falls back to English."""
        try:
            return self._texts[key].format(**values)
        except (KeyError, IndexError, ValueError):
            return ENGLISH[key].format(**values)


async def async_labels(hass: HomeAssistant) -> Labels:
    """The labels in the language Home Assistant is set to."""
    found = await async_get_translations(hass, hass.config.language, "selector", [DOMAIN])
    prefix = f"component.{DOMAIN}.selector.label.options."
    return Labels({
        key.removeprefix(prefix): text for key, text in found.items() if key.startswith(prefix)
    })
