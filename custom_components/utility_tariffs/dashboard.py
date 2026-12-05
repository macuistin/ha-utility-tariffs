"""The bill dashboard, built for this install so it needs no setup.

The dashboard is the example in `docs/examples/bill-dashboard.yaml`, which `dashboard_bill.yaml`
copies because Home Assistant ships only this folder. The example names the entities a new
tariff gets. This module swaps each for the id the entity registry holds, so a renamed device or
entity still works.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    DOMAIN,
    SERVICE_GAS,
)
from .dashboard_text import read_phrases, translated
from .meter_candidates import candidates

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

TEMPLATE = Path(__file__).parent / "dashboard_bill.yaml"
# The example's entity ids end in the entity's name. The registry knows an entity by its key.
EXAMPLE_ENTITIES = {
    "battery_savings_this_bill_period": "battery_savings_this_period",
    "bill_so_far": "bill_so_far",
    "cheap_electricity_used_this_bill_period": "cheap_share_period",
    "cheapest_plan_saving": "cheapest_plan_saving",
    "cheapest_window_end": "cheapest_window_end",
    "cheapest_window_start": "cheapest_window_start",
    "cost_per_unit_used_this_bill_period": "unit_cost",
    "cost_rate": "cost_rate",
    "export_credit_this_bill_period": "export_credit",
    "import_price": "import_price",
    "import_rate_band": "import_band",
    "import_this_bill_period": "period_import",
    "last_bill": "last_bill",
    "next_import_price": "next_import_price",
    "next_price_change": "next_price_change",
    "next_tariff_change": "next_tariff_change",
    "plan_rank": "plan_rank",
    "possible_saving_a_month": "possible_saving",
    "savings_share_this_bill_period": "savings_share_this_period",
    "savings_this_bill_period": "savings_this_period",
    "solar_savings_this_bill_period": "solar_savings_this_period",
    "tariff_price_changes": "tariff_history",
}
# Sensors that exist only when an option is set. A card for one the install lacks is left out.
EXPORT_SUFFIX = "export_credit_this_bill_period"
SPLIT_SUFFIXES = ("solar_savings_this_bill_period", "battery_savings_this_bill_period")
OPTIONAL_ENTITIES = frozenset(
    {
        "export_credit_this_bill_period",
        "solar_savings_this_bill_period",
        "battery_savings_this_bill_period",
        "savings_this_bill_period",
        "savings_share_this_bill_period",
        "cost_per_unit_used_this_bill_period",
    }
)
# The pictures are images, which cannot read the theme. Their text is drawn in this grey, which
# reads on a light and a dark page, and the built dashboard swaps it for the colour of the theme.
EXAMPLE_INK = "#8b8f98"
DARK_INK = "#e6e7ec"
LIGHT_INK = "#1c1e26"
_EXAMPLE_ID = re.compile(r"sensor\.electricity_tariff_(\w+)")


def entity_ids(hass: HomeAssistant, fuel_key: str) -> dict[str, str]:
    """The entity id of each example entity this install has, by the id the example uses."""
    registry = er.async_get(hass)
    found: dict[str, str] = {}
    for suffix, key in EXAMPLE_ENTITIES.items():
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{fuel_key}_{key}")
        if entity_id is not None:
            found[f"sensor.electricity_tariff_{suffix}"] = entity_id
    return found


def _entity_ids_of(card: dict[str, Any]) -> list[str]:
    """The entity ids a card shows, from its `entity` and its `entities`."""
    found = [card["entity"]] if isinstance(card.get("entity"), str) else []
    for item in card.get("entities") or []:
        found.append(item if isinstance(item, str) else str(item.get("entity", "")))
    return found


def _without_missing(views: list[dict[str, Any]], missing: set[str]) -> None:
    """Drop each card for a sensor in *missing*, then a section left with only a heading."""
    for view in views:
        sections = view.get("sections", [])
        for section in sections:
            section["cards"] = [
                card
                for card in section["cards"]
                if not missing.intersection(_entity_ids_of(card))
            ]
        view["sections"] = [
            s for s in sections if any(c.get("type") != "heading" for c in s["cards"])
        ]


# The note for a user whose dashboard leaves a card out: what each part shows, and what to choose.
_LINK = f"[Utility Tariffs](/config/integrations/integration/{DOMAIN})"
_EXPORT = (
    "**Export credit**\n\n"
    "Shows what the energy you sent to the grid has earned this bill period, "
    "for example 4.20 {currency}.\n\n"
    "To turn it on, choose a sensor for this meter:"
)
_SPLIT = (
    "**Solar and battery savings**\n\n"
    "Shows how much of your saving came from solar and how much from the battery, "
    "for example 12.50 {currency} and 6.30 {currency}.\n\n"
    "To turn it on, choose a sensor for each of these meters:"
)
# Each meter: the name of its field in the options, the options page it is on, what it counts.
_METERS = {
    CONF_EXPORT_ENERGY: (
        "Energy exported to the grid",
        "Energy meters",
        "the energy sent to the grid",
    ),
    CONF_HOUSE_ENERGY: (
        "Energy used by the whole home",
        "Energy meters",
        "all the energy the home used",
    ),
    CONF_BATTERY_DISCHARGE_ENERGY: (
        "Energy taken out of the battery",
        "Battery",
        "the energy the battery gave out",
    ),
    CONF_BATTERY_CHARGE_ENERGY: (
        "Energy put into the battery",
        "Battery",
        "the energy that went into the battery",
    ),
}
_EXPORT_OPTIONS = (CONF_EXPORT_ENERGY,)
_SPLIT_OPTIONS = (CONF_HOUSE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_CHARGE_ENERGY)


@dataclass(frozen=True)
class HintDetails:
    """What the note shows beyond the plain advice: the currency and the meters to choose."""

    currency: str
    unset: dict[str, list[str]]  # each meter option not set, with the sensors that may fit it


def _meter_line(option: str, found: list[str]) -> str:
    name, page, counts = _METERS[option]
    if found:
        fits = "On your system, this looks right: " + " or ".join(f"`{e}`" for e in found) + "."
    else:
        fits = f"No sensor on your system looks right. You need a kWh sensor that counts {counts}."
    return f"- **{name}** (on the {page} page). {fits}"


def _part(intro: str, options: tuple[str, ...], details: HintDetails) -> str:
    wanted = [option for option in options if option in details.unset] or list(options)
    lines = [_meter_line(option, details.unset.get(option, [])) for option in wanted]
    return intro.format(currency=details.currency) + "\n\n" + "\n".join(lines)


def _hint_parts(missing: set[str], details: HintDetails | None) -> list[str]:
    shown = details or HintDetails("EUR", {})
    parts = []
    if f"sensor.electricity_tariff_{EXPORT_SUFFIX}" in missing:
        parts.append(_part(_EXPORT, _EXPORT_OPTIONS, shown))
    if any(f"sensor.electricity_tariff_{suffix}" in missing for suffix in SPLIT_SUFFIXES):
        parts.append(_part(_SPLIT, _SPLIT_OPTIONS, shown))
    return parts


def _hint_section(missing: set[str], details: HintDetails | None = None) -> dict[str, Any] | None:
    """A folded note on the parts left out: what each shows and what to choose, or None."""
    parts = _hint_parts(missing, details)
    if not parts:
        return None
    body = (
        "<details><summary>More you can turn on</summary>\n\n"
        + "\n\n".join(parts)
        + f"\n\nTo choose a sensor, open {_LINK} and press **Configure**."
        + "\n\n</details>"
    )
    return {
        "type": "grid",
        "column_span": 2,
        "cards": [{"type": "markdown", "grid_options": {"columns": 24}, "content": body}],
    }


def with_ink(text: str, *, dark: bool) -> str:
    """The example with the text of its pictures in the colour that suits the theme."""
    return text.replace(EXAMPLE_INK, DARK_INK if dark else LIGHT_INK)


def dashboard_from(
    text: str, ids: dict[str, str], details: HintDetails | None = None
) -> dict[str, Any]:
    """The example as a dashboard, each entity id replaced by the one in *ids* when it has one.

    A card for a sensor that exists only with an option set, and that *ids* lacks, is left out.
    """
    missing = {
        f"sensor.electricity_tariff_{suffix}" for suffix in OPTIONAL_ENTITIES
    } - set(ids)
    swapped = _EXAMPLE_ID.sub(lambda match: ids.get(match.group(0), match.group(0)), text)
    loaded = yaml.safe_load(swapped)
    _without_missing(loaded["views"], missing)
    hint = _hint_section(missing, details)
    if hint is not None and loaded["views"] and "sections" in loaded["views"][0]:
        loaded["views"][0]["sections"].append(hint)
    return {"views": loaded["views"]}


def _text_in(language: str) -> str:
    """The example with its own words in *language*, where the dashboard is written in it."""
    return translated(TEMPLATE.read_text("utf-8"), read_phrases(language))


async def build_dashboard(
    hass: HomeAssistant, *, dark: bool | None = None
) -> dict[str, Any] | None:
    """The dashboard for the first loaded electricity tariff, or None when none is loaded.

    *dark* is the theme of the page that asked. Without it the pictures keep the example's grey.
    """
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        for coordinator in entry.runtime_data.values():
            if coordinator.service != SERVICE_GAS:
                text = await hass.async_add_executor_job(_text_in, hass.config.language)
                ids = entity_ids(hass, coordinator.fuel.key)
                if dark is not None:
                    text = with_ink(text, dark=dark)
                return dashboard_from(text, ids, _hint_details(hass, coordinator))
    return None


def _hint_details(hass: HomeAssistant, coordinator: Any) -> HintDetails:
    """The currency, and for each meter not set the sensors that may fit it."""
    options = coordinator.fuel.options
    chosen = {value for key, value in options.items() if key.endswith("_energy_entity")}
    unset = {
        option: candidates(hass, option, chosen)
        for option in _METERS
        if not options.get(option)
    }
    return HintDetails(coordinator.data.definition.currency, unset)
