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
from .meter_candidates import candidates

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

TEMPLATE = Path(__file__).parent / "dashboard_bill.yaml"
# The example's entity ids end in the entity's name. The registry knows an entity by its key.
EXAMPLE_ENTITIES = {
    "battery_savings_this_bill_period": "battery_savings_this_period",
    "bill_so_far": "bill_so_far",
    "cheapest_plan_saving": "cheapest_plan_saving",
    "cost_rate": "cost_rate",
    "export_credit_this_bill_period": "export_credit",
    "import_this_bill_period": "period_import",
    "last_bill": "last_bill",
    "plan_rank": "plan_rank",
    "savings_share_this_bill_period": "savings_share_this_period",
    "savings_this_bill_period": "savings_this_period",
    "solar_savings_this_bill_period": "solar_savings_this_period",
}
# Sensors that exist only when an option is set. A card for one the install lacks is left out.
EXPORT_SUFFIX = "export_credit_this_bill_period"
SPLIT_SUFFIXES = ("solar_savings_this_bill_period", "battery_savings_this_bill_period")
OPTIONAL_ENTITIES = frozenset(
    {
        "export_credit_this_bill_period",
        "solar_savings_this_bill_period",
        "battery_savings_this_bill_period",
    }
)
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


# What to tell a user whose dashboard leaves a card out, by the sensors that are missing.
_EXPORT = "**Export credit this bill period** (for example 4.20 {currency}). "
_SPLIT = "**Solar and battery saved** (for example 12.50 {currency} each). "
_METER_NAMES = {
    CONF_EXPORT_ENERGY: "Energy exported to the grid",
    CONF_HOUSE_ENERGY: "Energy used by the whole home",
    CONF_BATTERY_DISCHARGE_ENERGY: "Energy taken out of the battery",
    CONF_BATTERY_CHARGE_ENERGY: "Energy put into the battery",
}
_EXPORT_OPTIONS = (CONF_EXPORT_ENERGY,)
_SPLIT_OPTIONS = (CONF_HOUSE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_CHARGE_ENERGY)


@dataclass(frozen=True)
class HintDetails:
    """What the note shows beyond the plain advice: the currency and the meters to choose."""

    currency: str
    unset: dict[str, list[str]]  # each meter option not set, with the sensors that may fit it


def _meter_lines(options: tuple[str, ...], details: HintDetails) -> list[str]:
    lines = []
    for option in options:
        if option not in details.unset:
            continue
        found = ", ".join(f"`{entity}`" for entity in details.unset[option])
        lines.append(f"  - {_METER_NAMES[option]}: {found if found else 'no likely sensor found'}")
    return lines


def _hint_lines(missing: set[str], details: HintDetails | None) -> list[str]:
    shown = details or HintDetails("EUR", {})
    lines = []
    if f"sensor.electricity_tariff_{EXPORT_SUFFIX}" in missing:
        intro = _EXPORT.format(currency=shown.currency)
        lines.append(f"- {intro}Set an export meter in the options.")
        lines.extend(_meter_lines(_EXPORT_OPTIONS, shown))
    if any(f"sensor.electricity_tariff_{suffix}" in missing for suffix in SPLIT_SUFFIXES):
        intro = _SPLIT.format(currency=shown.currency)
        lines.append(f"- {intro}Set these meters in the options:")
        lines.extend(_meter_lines(_SPLIT_OPTIONS, shown))
    return lines


def _hint_section(missing: set[str], details: HintDetails | None = None) -> dict[str, Any] | None:
    """A folded list of the parts left out, each with where to turn it on, or None."""
    lines = _hint_lines(missing, details)
    if not lines:
        return None
    body = (
        "<details><summary>More you can turn on</summary>\n\n"
        + "\n".join(lines)
        + "\n\nOpen the [Utility Tariffs integration]"
        + f"(/config/integrations/integration/{DOMAIN}), then **Configure**."
        + "\n\n</details>"
    )
    return {
        "type": "grid",
        "column_span": 2,
        "cards": [{"type": "markdown", "grid_options": {"columns": 24}, "content": body}],
    }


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


async def build_dashboard(hass: HomeAssistant) -> dict[str, Any] | None:
    """The dashboard for the first loaded electricity tariff, or None when none is loaded."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        for coordinator in entry.runtime_data.values():
            if coordinator.service != SERVICE_GAS:
                text = await hass.async_add_executor_job(TEMPLATE.read_text, "utf-8")
                ids = entity_ids(hass, coordinator.fuel.key)
                return dashboard_from(text, ids, _hint_details(hass, coordinator))
    return None


def _hint_details(hass: HomeAssistant, coordinator: Any) -> HintDetails:
    """The currency, and for each meter not set the sensors that may fit it."""
    options = coordinator.fuel.options
    chosen = {value for key, value in options.items() if key.endswith("_energy_entity")}
    unset = {
        option: candidates(hass, option, chosen)
        for option in _METER_NAMES
        if not options.get(option)
    }
    return HintDetails(coordinator.data.definition.currency, unset)
