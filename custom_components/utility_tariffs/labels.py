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
    "energy_cost": "Import cost",
    "energy_compensation": "Export payment",
    "energy_price": "Import price",
    "energy_export_price": "Export price",
    "energy_standing": "Standing charge",
    "energy_replaces": "in place of {old}",
    "energy_removed": "removed, the import cost already holds it",
    "energy_intro": "This changes your Energy dashboard:",
    "energy_updated": "The Energy dashboard is updated.",
    "energy_current": "The Energy dashboard already uses this plan.",
    "energy_no_connection": (
        "The Energy dashboard has no connection for this meter yet. Add your meter there "
        "first, in Settings, Dashboards, Energy."
    ),
    "energy_external_meter": (
        "This connection reads a history with no sensor, so it cannot take a price. Choose "
        "that history as the import meter in Meters."
    ),
    "energy_currency": (
        "Home Assistant uses {home} and this plan uses {plan}, so the Energy dashboard cannot "
        "use its prices."
    ),
    "energy_fixed_kept": (
        "The standing charge is not added, because there is already a fixed cost. Check that "
        "it holds your standing charge."
    ),
    "energy_no_fixed": (
        "The standing charge is not counted there. Choose your import meter in Meters to "
        "count it."
    ),
    "energy_held": "Energy held in the battery",
    "battery_wear": "Battery wear",
    "cheapest_of": "Cheapest of {count}",
    "rank_of": "{rank} of {count}",
    "on_record": "{count} on record",
    "none_on_record": "None on record",
    "whole_bill": "Each plan here holds every charge on the bill.",
    "whole_bill_pair": "A network plan and a supply plan together hold every charge on the bill.",
    "summary_cheapest": "Your plan is the cheapest of the {count} compared.",
    "summary_top": "Your plan is number {rank} of the {count} compared, in the top {top}.",
    "summary_above": (
        "Your plan is number {rank} of the {count} compared, {gap} above the cheapest."
    ),
    "summary_last_bill": "The last bill would have been cheapest on {plan}, {saving} less.",
    "year_yours": (
        "Over the next twelve months, discounts included, your plan is the cheapest."
    ),
    "year_other": (
        "Over the next twelve months, discounts included, a typical bill would be cheapest "
        "on {plan}, {saving} less."
    ),
    "free_hours": "Free hours",
    "special_hours": "Special price",
    "after_yours": "Once the discounts end, your plan is the cheapest.",
    "after_other": "Once the discounts end, {plan} is the cheapest.",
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
