"""One dashboard with a tab for each tariff added."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.template import Template

from custom_components.utility_tariffs.const import CONF_IMPORT_ENERGY, CONF_MANUAL
from custom_components.utility_tariffs.dashboard import build_dashboard
from custom_components.utility_tariffs.dashboard_text import TEXT_DIR
from tests.helpers import PKG
from tests.support.fuel import DATA, GAS, NOON, setup_fuel, subentry_id
from tests.support.manual import BASE
from tests.support.meters import METER, set_meter
from tests.support.utility import add_first

GAS_METER = "sensor.gas_energy"
LANGUAGES = ["en", *sorted(path.stem for path in TEXT_DIR.glob("*.json"))]
RATES = {**BASE, "timezone": "Europe/Dublin", "periods": [], "discount_months": 0}
OWN = {**DATA, "tariff": "own", CONF_MANUAL: RATES}
OWN_GAS = {**GAS, "tariff": "own", "entity_key": "gas/manual", CONF_MANUAL: RATES}
ENTITY = re.compile(r"\b(?:sensor|binary_sensor|number)\.[a-z0-9_]+")


async def _both(hass: HomeAssistant, electricity: Any = DATA, gas: Any = GAS) -> Any:
    set_meter(hass, METER, 100.0)
    set_meter(hass, GAS_METER, 200.0)
    entry = await setup_fuel(hass, gas, options={CONF_IMPORT_ENERGY: GAS_METER})
    await setup_fuel(hass, electricity, options={CONF_IMPORT_ENERGY: METER})
    await hass.async_block_till_done()
    return entry


def _tabs(config: dict[str, Any]) -> list[tuple[str, str]]:
    return [(v["title"], v["path"]) for v in config["views"] if not v.get("subview")]


def _page(config: dict[str, Any], tab: str) -> list[dict[str, Any]]:
    """The tab at path *tab* and the pages that lead back to it."""
    return [v for v in config["views"] if v["path"] == tab or v.get("back_path") == tab]


def _cards(views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [c for v in views for s in v["sections"] for c in s["cards"]]


def _drawn(hass: HomeAssistant, views: list[dict[str, Any]]) -> str:
    return "\n".join(
        unquote(Template(c["content"], hass).async_render(parse_result=False))
        for c in _cards(views)
        if c["type"] == "markdown"
    )


async def test_a_gas_only_home_gets_a_gas_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, GAS)

    config = await build_dashboard(hass)

    assert config is not None
    assert _tabs(config) == [("Gas", "gas")]
    assert "electricity" not in json.dumps(config).lower()


async def test_an_electricity_only_home_gets_one_tab_at_todays_paths(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    config = await build_dashboard(hass)

    assert config is not None
    assert _tabs(config) == [("Electricity", "bill")]
    assert [v["path"] for v in config["views"]] == [
        "bill", "save", "savings", "best-time", "tariff", "efficiency", "this-bill", "plan"
    ]
    assert "sensor.electricity_tariff_import_price" in json.dumps(config)


async def test_electricity_comes_first_whichever_was_added_first(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _both(hass)

    config = await build_dashboard(hass)

    assert config is not None
    assert _tabs(config) == [("Electricity", "bill"), ("Gas", "gas")]
    assert [v["icon"] for v in config["views"] if not v.get("subview")] == [
        "mdi:lightning-bolt", "mdi:fire"
    ]


async def test_no_tab_names_an_entity_of_another_tariff(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await _both(hass)
    registry = er.async_get(hass)
    config = await build_dashboard(hass)
    assert config is not None

    for tab, service in (("bill", "electricity"), ("gas", "gas")):
        own = {
            e.entity_id
            for e in er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.config_subentry_id == subentry_id(entry, service)
        }
        named = set(ENTITY.findall(json.dumps(_page(config, tab))))
        assert named & own
        assert {n for n in named - own if "_not_set_up_" not in n} == set()


async def test_every_page_has_its_own_path_and_leads_back_to_its_own_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _both(hass)
    config = await build_dashboard(hass)
    assert config is not None
    paths = [v["path"] for v in config["views"]]

    assert len(paths) == len(set(paths))
    for tab in ("bill", "gas"):
        views = _page(config, tab)
        opened = {
            c["tap_action"]["navigation_path"] for c in _cards(views) if "tap_action" in c
        }
        assert opened
        assert opened <= {v["path"] for v in views}
    assert len(_page(config, "bill")) + len(_page(config, "gas")) == len(paths)


async def test_the_gas_tab_has_no_electricity_only_pages(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await _both(hass)
    config = await build_dashboard(hass)
    assert config is not None

    gas = _page(config, "gas")

    assert [v["path"] for v in gas] == ["gas", "gas-save", "gas-tariff", "gas-this-bill", "gas-plan"]
    text = json.dumps(gas).lower()
    for word in ("solar", "export_credit", "efficiency", "electricity"):
        assert word not in text


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("metered", [True, False])
async def test_every_gas_card_renders_with_and_without_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    language: str, metered: bool,
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, GAS_METER, 200.0)
    await setup_fuel(hass, GAS, options={CONF_IMPORT_ENERGY: GAS_METER} if metered else None)
    hass.config.language = language

    config = await build_dashboard(hass)

    assert config is not None
    assert _drawn(hass, config["views"])
    if metered:  # a meter gives every sensor the gas example reads
        assert "_not_set_up_" not in json.dumps(config)
    for card in _cards(config["views"]):
        if card["type"] == "tile":
            assert hass.states.get(card["entity"]) is not None, card["entity"]


async def test_without_a_gas_meter_the_tab_says_how_to_add_one(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, GAS)

    config = await build_dashboard(hass)

    assert config is not None
    assert "Choose your gas meter in the options." in _drawn(hass, config["views"])


async def test_a_tariff_whose_plan_is_gone_keeps_its_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await _both(hass)
    gone = subentry_id(entry, "gas")
    entry.runtime_data.pop(gone)
    entry.runtime_data.ended.add(gone)  # as setup leaves a fuel whose plan the store dropped

    config = await build_dashboard(hass)

    assert config is not None
    assert _tabs(config) == [("Electricity", "bill"), ("Gas", "gas")]
    assert "Plan no longer offered" in _drawn(hass, _page(config, "gas"))
    assert len(_page(config, "gas")) == 1


async def test_a_removed_tariff_loses_its_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await _both(hass)
    hass.config_entries.async_remove_subentry(entry, subentry_id(entry, "electricity"))
    await hass.async_block_till_done()

    config = await build_dashboard(hass)

    assert config is not None
    assert _tabs(config) == [("Gas", "gas")]


async def test_the_homes_currency_shows_on_every_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.config.currency = "SEK"
    await _both(hass, electricity=OWN, gas=OWN_GAS)

    config = await build_dashboard(hass)

    assert config is not None
    for tab, device in (("bill", "electricity"), ("gas", "gas")):
        price = "import_price" if device == "electricity" else "gas_price"
        state = hass.states.get(f"sensor.{device}_tariff_{price}")
        assert state is not None
        assert state.attributes["unit_of_measurement"] == "SEK/kWh"
        drawn = _drawn(hass, _page(config, tab))
        assert "SEK" in drawn
        assert "EUR" not in drawn
        assert "Another currency" not in drawn


async def test_a_plan_published_in_another_currency_is_said_on_its_tab(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.config.currency = "SEK"
    await _both(hass)

    config = await build_dashboard(hass)

    assert config is not None
    for tab in ("bill", "gas"):
        assert "published in EUR and Home Assistant is set to SEK" in _drawn(
            hass, _page(config, tab)[:1]
        )


def test_no_setup_page_asks_for_a_currency() -> None:
    def fields(node: Any) -> set[str]:
        if not isinstance(node, dict):
            return set()
        here = set(node.get("data", {}))
        return here.union(*(fields(child) for child in node.values()))

    strings = json.loads((PKG / "strings.json").read_text("utf-8"))
    asked = fields(strings)

    assert "base_rate" in asked
    assert not {f for f in asked if "currency" in f}


async def test_a_custom_utility_tab_draws_its_price_in_its_own_unit_and_its_estimate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    hass.config.currency = "SEK"
    await add_first(hass, "LPG tank", "l", {"typical_amount": 60.0, "typical_per": "month"})
    config = await build_dashboard(hass)
    assert config is not None

    drawn = _drawn(hass, config["views"])

    assert "for each L at this moment" in drawn
    assert "estimated for the whole bill" in drawn
    assert "No bill yet" not in drawn
    assert "No price yet" not in drawn
