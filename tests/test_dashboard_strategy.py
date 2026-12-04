"""The bill dashboard built for this install, served as a Lovelace strategy."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY, DOMAIN
from custom_components.utility_tariffs.dashboard import (
    EXAMPLE_ENTITIES,
    TEMPLATE,
    build_dashboard,
    dashboard_from,
)
from custom_components.utility_tariffs.strategy import SCRIPT_FILE, WS_TYPE
from tests.helpers import ROOT
from tests.test_bill import METER, _set
from tests.test_savings import HOUSE
from tests.test_sensor import NOON, _setup

EXAMPLE = ROOT / "docs" / "examples" / "bill-dashboard.yaml"
IDS = re.compile(r"sensor\.electricity_tariff_(\w+)")


def test_the_shipped_dashboard_is_the_documented_example() -> None:
    assert TEMPLATE.read_text(encoding="utf-8") == EXAMPLE.read_text(encoding="utf-8")


def test_every_entity_the_example_uses_can_be_found_again() -> None:
    suffixes = set(IDS.findall(TEMPLATE.read_text(encoding="utf-8")))

    assert suffixes == set(EXAMPLE_ENTITIES)


def test_an_id_the_install_does_not_have_stays_as_the_example_names_it() -> None:
    text = "entity: sensor.electricity_tariff_plan_rank\nviews: []\n"

    assert dashboard_from(text, {})["views"] == []
    swapped = dashboard_from(
        "views:\n  - title: sensor.electricity_tariff_plan_rank\n",
        {"sensor.electricity_tariff_plan_rank": "sensor.my_rank"},
    )
    assert swapped["views"][0]["title"] == "sensor.my_rank"


def test_the_script_defines_the_strategy_under_both_names() -> None:
    script = SCRIPT_FILE.read_text(encoding="utf-8")

    assert "ll-strategy-dashboard-utility-tariffs" in script
    assert "ll-strategy-utility-tariffs" in script
    assert WS_TYPE in script


async def test_a_renamed_entity_is_found_by_its_key(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    _set(hass, METER, 100.0)
    _set(hass, HOUSE, 50.0)
    await _setup(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
    registry = er.async_get(hass)
    old = "sensor.electricity_tariff_bill_so_far"
    registry.async_update_entity(old, new_entity_id="sensor.home_bill")

    config = await build_dashboard(hass)

    assert config is not None
    text = str(config)
    assert "sensor.home_bill" in text
    assert old not in text


async def test_nothing_is_built_before_a_tariff_is_loaded(hass: HomeAssistant) -> None:
    assert await build_dashboard(hass) is None


async def test_the_websocket_command_returns_the_dashboard(
    hass: HomeAssistant,
    hass_ws_client: Callable[..., object],
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
) -> None:
    client = await hass_ws_client(hass)  # type: ignore[misc, operator]  # before time is frozen
    freezer.move_to(NOON)
    _set(hass, METER, 100.0)
    await _setup(hass, options={CONF_IMPORT_ENERGY: METER})

    await client.send_json({"id": 1, "type": f"{DOMAIN}/dashboard"})
    reply = await client.receive_json()

    assert reply["success"], reply
    assert reply["result"]["views"][0]["path"] == "bill"
