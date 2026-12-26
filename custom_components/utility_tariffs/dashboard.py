"""The bill dashboard, built for this install so it needs no setup.

It has one tab for each tariff added. Each kind of tariff has its own example in
`docs/examples`, which a `dashboard_*.yaml` here copies because Home Assistant ships only this
folder. An example names the entities a new tariff gets. This module swaps each for the id the
entity registry holds for that tariff, so a renamed device or entity still works. A tab never
names another tariff's entity.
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
    CONF_ICON,
    DOMAIN,
    SERVICE_CUSTOM,
    SERVICE_ELECTRICITY,
    SERVICE_GAS,
    SERVICE_WATER,
)
from .dashboard_text import read_phrases, translated
from .meter_candidates import candidates
from .units import UNIT_ICONS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffConfigEntry, TariffCoordinator

TEMPLATE = Path(__file__).parent / "dashboard_bill.yaml"
GAS_TEMPLATE = Path(__file__).parent / "dashboard_gas.yaml"
CUSTOM_TEMPLATE = Path(__file__).parent / "dashboard_custom.yaml"
NOTES = Path(__file__).parent / "dashboard_notes.yaml"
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
GAS_ENTITIES = {
    "bill_so_far": "bill_so_far",
    "cheap_gas_used_this_bill_period": "cheap_share_period",
    "cheapest_plan_saving": "cheapest_plan_saving",
    "gas_price": "import_price",
    "gas_rate_band": "import_band",
    "gas_used_this_bill_period": "period_import",
    "last_bill": "last_bill",
    "next_gas_price": "next_import_price",
    "next_price_change": "next_price_change",
    "next_tariff_change": "next_tariff_change",
    "plan_rank": "plan_rank",
    "possible_saving_a_month": "possible_saving",
    "tariff_price_changes": "tariff_history",
}
CUSTOM_ENTITIES = {
    "bill_so_far": "bill_so_far",
    "estimated_bill": "estimated_bill",
    "last_bill": "last_bill",
    "next_price": "next_import_price",
    "next_price_change": "next_price_change",
    "price": "import_price",
    "rate_band": "import_band",
    "used_this_bill_period": "period_import",
}
# The sensors the folded note explains how to turn on.
EXPORT_SUFFIX = "export_credit_this_bill_period"
SPLIT_SUFFIXES = ("solar_savings_this_bill_period", "battery_savings_this_bill_period")


@dataclass(frozen=True)
class TabKind:
    """A kind of tariff: its example, the device name in the example's ids, and its first view."""

    service: str
    template: Path
    device: str
    entities: dict[str, str]  # example suffix -> entity key
    title: str
    path: str
    icon: str


ELECTRICITY_TAB = TabKind(
    SERVICE_ELECTRICITY, TEMPLATE, "electricity_tariff", EXAMPLE_ENTITIES,
    "Electricity", "bill", "mdi:lightning-bolt",
)
GAS_TAB = TabKind(
    SERVICE_GAS, GAS_TEMPLATE, "gas_tariff", GAS_ENTITIES, "Gas", "gas", "mdi:fire"
)
# Water has one meter like a utility of your own, so it uses the same example under its own name.
WATER_TAB = TabKind(
    SERVICE_WATER, CUSTOM_TEMPLATE, "custom_utility", CUSTOM_ENTITIES,
    "Water", "water", "mdi:water",
)
CUSTOM_TAB = TabKind(
    SERVICE_CUSTOM, CUSTOM_TEMPLATE, "custom_utility", CUSTOM_ENTITIES,
    "Utility", "custom", "mdi:counter",
)
TABS = (ELECTRICITY_TAB, GAS_TAB, WATER_TAB, CUSTOM_TAB)  # in the order the tabs show
# Stands in for a sensor the tariff does not have. No entity has such an id.
_MISSING = "sensor.utility_tariffs_not_set_up_"
# The pictures are images, which cannot read the theme. Their text is drawn in this grey, which
# reads on a light and a dark page, and the built dashboard swaps it for the colour of the theme.
EXAMPLE_INK = "#8b8f98"
DARK_INK = "#e6e7ec"
LIGHT_INK = "#1c1e26"
_EXAMPLE_ID = re.compile(r"sensor\.(?:(?:electricity|gas)_tariff|custom_utility)_\w+")


def entity_ids(
    hass: HomeAssistant, fuel_key: str, kind: TabKind = ELECTRICITY_TAB
) -> dict[str, str]:
    """The entity id of each example entity this tariff has, by the id the example uses."""
    registry = er.async_get(hass)
    found: dict[str, str] = {}
    for suffix, key in kind.entities.items():
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{fuel_key}_{key}")
        if entity_id is not None:
            found[f"sensor.{kind.device}_{suffix}"] = entity_id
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


def _full_width(card: dict[str, Any]) -> dict[str, Any]:
    """A section holding one card across the page."""
    return {
        "type": "grid",
        "column_span": 2,
        "cards": [{**card, "grid_options": {"columns": 24}}],
    }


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
    return _full_width({"type": "markdown", "content": body})


def with_ink(text: str, *, dark: bool) -> str:
    """The example with the text of its pictures in the colour that suits the theme."""
    return text.replace(EXAMPLE_INK, DARK_INK if dark else LIGHT_INK)


def dashboard_from(
    text: str, ids: dict[str, str], details: HintDetails | None = None
) -> dict[str, Any]:
    """An example as a dashboard, each entity id replaced by the one in *ids*.

    An id that *ids* lacks is a sensor the tariff does not have. Its cards are left out, and a
    picture that reads it finds nothing.
    """
    missing: set[str] = set()

    def swap(match: re.Match[str]) -> str:
        example = match.group(0)
        if example in ids:
            return ids[example]
        missing.add(example)
        return _MISSING + example.removeprefix("sensor.")

    loaded = yaml.safe_load(_EXAMPLE_ID.sub(swap, text))
    _without_missing(loaded["views"], {_MISSING + m.removeprefix("sensor.") for m in missing})
    hint = _hint_section(missing, details)
    if hint is not None and loaded["views"] and "sections" in loaded["views"][0]:
        loaded["views"][0]["sections"].append(hint)
    return {"views": loaded["views"]}


def _texts_in(language: str) -> dict[Path, str]:
    """Each example and the notes, with their own words in *language* where it is written."""
    phrases = read_phrases(language)
    paths = (*(kind.template for kind in TABS), NOTES)
    return {path: translated(path.read_text("utf-8"), phrases) for path in paths}


async def build_dashboard(
    hass: HomeAssistant, *, dark: bool | None = None
) -> dict[str, Any] | None:
    """A tab for each tariff added, or None when there is none to show.

    *dark* is the theme of the page that asked. Without it the pictures keep the example's grey.
    """
    texts = await hass.async_add_executor_job(_texts_in, hass.config.language)
    if dark is not None:
        texts = {path: with_ink(text, dark=dark) for path, text in texts.items()}
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    views = [v for kind in TABS for entry in entries for v in _views(hass, entry, kind, texts)]
    return {"views": views} if views else None


def _views(
    hass: HomeAssistant, entry: TariffConfigEntry, kind: TabKind, texts: dict[Path, str]
) -> list[dict[str, Any]]:
    """The tabs of one kind of tariff with the pages behind them, or nothing when none is added.

    Electricity and gas have one tab each. A custom utility has a tab of its own for each one.
    """
    if kind.service == SERVICE_CUSTOM:
        return [
            view
            for coordinator in entry.runtime_data.values()
            if coordinator.service == SERVICE_CUSTOM
            for view in _utility_tab(hass, coordinator, kind, texts)
        ]
    for coordinator in entry.runtime_data.values():
        if coordinator.service == kind.service:
            return _tab(hass, coordinator, kind, texts)
    ended = (entry.subentries.get(i) for i in entry.runtime_data.ended)
    if any(sub is not None and sub.subentry_type == kind.service for sub in ended):
        return [_gone_view(kind, texts)]
    return []


def _tab(
    hass: HomeAssistant, coordinator: TariffCoordinator, kind: TabKind, texts: dict[Path, str]
) -> list[dict[str, Any]]:
    ids = entity_ids(hass, coordinator.fuel.key, kind)
    details = _hint_details(hass, coordinator)
    views: list[dict[str, Any]] = dashboard_from(texts[kind.template], ids, details)["views"]
    if kind.service == SERVICE_WATER:
        views[0].update(_water_front(kind, texts))
    currency = coordinator.data.definition.currency
    if currency != hass.config.currency:
        note = yaml.safe_load(texts[NOTES])["currency"]
        note["content"] = (
            note["content"]
            .replace("TARIFF_CURRENCY", currency)
            .replace("HOME_CURRENCY", hass.config.currency)
        )
        views[0]["sections"].insert(0, _full_width(note))
    return views


def _utility_tab(
    hass: HomeAssistant, coordinator: TariffCoordinator, kind: TabKind, texts: dict[Path, str]
) -> list[dict[str, Any]]:
    """The tab of one custom utility: its name and icon, and a path no other utility shares."""
    views = _tab(hass, coordinator, kind, texts)
    fuel = coordinator.fuel
    views[0]["title"] = fuel.title
    views[0]["icon"] = str(fuel.data.get(CONF_ICON) or UNIT_ICONS[coordinator.data.definition.unit])
    views[0]["path"] = fuel.key.replace("_", "-")  # fixed for life, so a rename keeps the link
    return views


def _water_front(kind: TabKind, texts: dict[Path, str]) -> dict[str, str]:
    """The name, icon and path of the water tab, whose example is that of a utility of your own."""
    title = yaml.safe_load(texts[NOTES])["water"]["title"]
    return {"title": title, "icon": kind.icon, "path": kind.path}


def _gone_view(kind: TabKind, texts: dict[Path, str]) -> dict[str, Any]:
    """The tab of a tariff whose plan the store no longer offers: its name and what to do."""
    front = yaml.safe_load(texts[kind.template])["views"][0]
    note = yaml.safe_load(texts[NOTES])["gone"]
    if kind.service == SERVICE_WATER:
        front = {**front, **_water_front(kind, texts)}
    return {
        **{key: front[key] for key in ("title", "path", "icon", "type", "max_columns")},
        "sections": [_full_width(note)],
    }


def _hint_details(hass: HomeAssistant, coordinator: TariffCoordinator) -> HintDetails:
    """The home's currency, and for each meter not set the sensors that may fit it."""
    options = coordinator.fuel.options
    chosen = {value for key, value in options.items() if key.endswith("_energy_entity")}
    unset = {
        option: candidates(hass, option, chosen)
        for option in _METERS
        if not options.get(option)
    }
    return HintDetails(hass.config.currency, unset)
