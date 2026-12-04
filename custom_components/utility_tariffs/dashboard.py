"""The bill dashboard, built for this install so it needs no setup.

The dashboard is the example in `docs/examples/bill-dashboard.yaml`, which `dashboard_bill.yaml`
copies because Home Assistant ships only this folder. The example names the entities a new
tariff gets. This module swaps each for the id the entity registry holds, so a renamed device or
entity still works.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, SERVICE_GAS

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


def dashboard_from(text: str, ids: dict[str, str]) -> dict[str, Any]:
    """The example as a dashboard, each entity id replaced by the one in *ids* when it has one.

    A card for a sensor that exists only with an option set, and that *ids* lacks, is left out.
    """
    missing = {
        f"sensor.electricity_tariff_{suffix}" for suffix in OPTIONAL_ENTITIES
    } - set(ids)
    swapped = _EXAMPLE_ID.sub(lambda match: ids.get(match.group(0), match.group(0)), text)
    loaded = yaml.safe_load(swapped)
    _without_missing(loaded["views"], missing)
    return {"views": loaded["views"]}


async def build_dashboard(hass: HomeAssistant) -> dict[str, Any] | None:
    """The dashboard for the first loaded electricity tariff, or None when none is loaded."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        for coordinator in entry.runtime_data.values():
            if coordinator.service != SERVICE_GAS:
                text = await hass.async_add_executor_job(TEMPLATE.read_text, "utf-8")
                return dashboard_from(text, entity_ids(hass, coordinator.fuel.key))
    return None
