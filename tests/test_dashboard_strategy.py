"""The bill dashboard built for this install, served as a Lovelace strategy."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY, DOMAIN
from custom_components.utility_tariffs.dashboard import (
    CUSTOM_ENTITIES,
    CUSTOM_TEMPLATE,
    DARK_INK,
    EXAMPLE_ENTITIES,
    EXAMPLE_INK,
    GAS_ENTITIES,
    GAS_TEMPLATE,
    LIGHT_INK,
    TEMPLATE,
    build_dashboard,
    dashboard_from,
    with_ink,
)
from custom_components.utility_tariffs.strategy import (
    SCRIPT_FILE,
    SCRIPT_PATH,
    WS_TYPE,
    async_remove_resource,
    async_sync_resource,
)
from tests.helpers import ROOT
from tests.support.fuel import NOON, setup_fuel
from tests.support.meters import HOUSE, METER, set_meter
from tests.support.utility import add_another, add_first

EXAMPLE = ROOT / "docs" / "examples" / "bill-dashboard.yaml"
GAS_EXAMPLE = ROOT / "docs" / "examples" / "gas-dashboard.yaml"
CUSTOM_EXAMPLE = ROOT / "docs" / "examples" / "custom-dashboard.yaml"
IDS = re.compile(r"sensor\.electricity_tariff_(\w+)")
# Sensors that exist only when an option beyond the import meter is set.
OPTIONAL = (
    "export_credit_this_bill_period",
    "solar_savings_this_bill_period",
    "battery_savings_this_bill_period",
    "savings_this_bill_period",
    "savings_share_this_bill_period",
    "cost_per_unit_used_this_bill_period",
)


def test_the_shipped_dashboard_is_the_documented_example() -> None:
    assert TEMPLATE.read_text(encoding="utf-8") == EXAMPLE.read_text(encoding="utf-8")
    assert GAS_TEMPLATE.read_text(encoding="utf-8") == GAS_EXAMPLE.read_text(encoding="utf-8")
    assert CUSTOM_TEMPLATE.read_text(encoding="utf-8") == CUSTOM_EXAMPLE.read_text(
        encoding="utf-8"
    )


def test_every_entity_the_example_uses_can_be_found_again() -> None:
    suffixes = set(IDS.findall(TEMPLATE.read_text(encoding="utf-8")))

    assert suffixes == set(EXAMPLE_ENTITIES)
    gas = GAS_TEMPLATE.read_text(encoding="utf-8")
    assert set(re.findall(r"sensor\.gas_tariff_(\w+)", gas)) == set(GAS_ENTITIES)
    custom = CUSTOM_TEMPLATE.read_text(encoding="utf-8")
    assert set(re.findall(r"sensor\.custom_utility_(\w+)", custom)) == set(CUSTOM_ENTITIES)


def test_an_id_the_tariff_does_not_have_names_no_entity() -> None:
    text = "views:\n  - title: sensor.electricity_tariff_plan_rank\n"

    unset = dashboard_from(text, {})["views"][0]["title"]
    swapped = dashboard_from(text, {"sensor.electricity_tariff_plan_rank": "sensor.my_rank"})

    assert unset == "sensor.utility_tariffs_not_set_up_electricity_tariff_plan_rank"
    assert swapped["views"][0]["title"] == "sensor.my_rank"


def _entities(dashboard: dict[str, Any]) -> set[str]:
    """The sensor each tile shows. A picture names its sensors too, and says when one is missing."""
    return {
        card["entity"]
        for view in dashboard["views"]
        for section in view["sections"]
        for card in section["cards"]
        if card["type"] == "tile"
    }


def _ids(suffixes: tuple[str, ...] | list[str]) -> dict[str, str]:
    return {f"sensor.electricity_tariff_{s}": f"sensor.mine_{s}" for s in suffixes}


def test_a_card_for_a_sensor_the_tariff_lacks_is_left_out() -> None:
    text = TEMPLATE.read_text(encoding="utf-8")

    without = _entities(dashboard_from(text, {}))
    with_all = _entities(dashboard_from(text, _ids(list(EXAMPLE_ENTITIES))))

    assert without == set()
    for suffix in OPTIONAL:
        assert f"sensor.mine_{suffix}" in with_all


def _hint_text(ids: dict[str, str]) -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    sections = dashboard_from(text, ids)["views"][0]["sections"]
    return "\n".join(
        str(card.get("content", "")) for s in sections for card in s["cards"] if "turn on" in str(card)
    )


def test_a_folded_note_says_how_to_turn_on_each_part_that_is_left_out() -> None:
    nothing = _hint_text({})
    only_export = _hint_text(_ids([s for s in OPTIONAL if s != "export_credit_this_bill_period"]))

    assert "More you can turn on" in nothing
    assert "Export credit" in nothing
    assert "Solar and battery savings" in nothing
    assert "Export credit" in only_export
    assert "Solar and battery savings" not in only_export


def test_no_note_is_shown_when_every_part_is_there() -> None:
    assert _hint_text(_ids(OPTIONAL)) == ""


def test_the_pictures_take_the_colour_of_the_theme() -> None:
    text = TEMPLATE.read_text(encoding="utf-8")

    assert EXAMPLE_INK in text
    assert EXAMPLE_INK not in with_ink(text, dark=True)
    assert DARK_INK in with_ink(text, dark=True)
    assert LIGHT_INK in with_ink(text, dark=False)


def test_the_script_defines_the_strategy_under_both_names() -> None:
    script = SCRIPT_FILE.read_text(encoding="utf-8")

    assert "ll-strategy-dashboard-utility-tariffs" in script
    assert "ll-strategy-utility-tariffs" in script
    assert WS_TYPE in script


async def test_a_renamed_entity_is_found_by_its_key(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE})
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
    set_meter(hass, METER, 100.0)
    await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})

    await client.send_json({"id": 1, "type": f"{DOMAIN}/dashboard"})
    reply = await client.receive_json()

    assert reply["success"], reply
    assert reply["result"]["views"][0]["path"] == "bill"
    assert EXAMPLE_INK in str(reply["result"])  # no theme was named, so the example's grey stays

    await client.send_json({"id": 2, "type": f"{DOMAIN}/dashboard", "dark": True})
    dark = await client.receive_json()

    assert DARK_INK in str(dark["result"])
    assert EXAMPLE_INK not in str(dark["result"])


# The script runs under node, with the few browser objects it touches replaced by stubs.
NODE = shutil.which("node")
HARNESS = """
const fs = require("fs");
globalThis.HTMLElement = class {};
const defined = {};
globalThis.customElements = { get: (n) => defined[n], define: (n, c) => { defined[n] = c; } };
globalThis.window = { customStrategies: [{ type: "someone-elses" }] };
const source = fs.readFileSync(process.argv[2], "utf8");
eval(source);
const afterFirst = window.customStrategies.map((e) => e.type);
eval(source);
const afterSecond = window.customStrategies.map((e) => e.type);
const Strategy = defined["ll-strategy-utility-tariffs"];
const before = Object.keys(defined);
const fresh = {};
globalThis.customElements = {
  get: (n) => fresh[n],
  define: (n, c) => { if (fresh[n]) throw new Error("again"); fresh[n] = c; },
};
const fail = (err) => ({ callWS: async () => { throw err; } });
const text = (value) => ({ nodeType: 3, nodeValue: value, childNodes: [] });
const element = (kids, shadow) => ({ nodeType: 1, childNodes: kids, shadowRoot: shadow });
const page = (message) => element([element([], element([text(message)]))]);
(async () => {
  Strategy.retryForMs = 0;
  const ok = await Strategy.generate({}, { callWS: async (m) => ({ views: [m] }) });
  const broken = await Strategy.generate({}, fail({ code: "boom", message: "it broke" }));
  Strategy.retryEveryMs = 1;
  Strategy.retryForMs = 5000;
  let tries = 0;
  const slow = await Strategy.generate({}, { callWS: async () => {
    tries += 1;
    if (tries < 3) throw { code: tries % 2 ? "unknown_command" : "not_found" };
    return { views: [{ title: "ready" }] };
  } });
  let calls = 0;
  Strategy.retryForMs = 30;
  const never = await Strategy.generate({}, { callWS: async () => { calls += 1; throw { code: "not_found" }; } });
  const rebuilt = [];
  const recover = (root) => Strategy.recoverIfTimedOut(root, () => rebuilt.push(1));
  const recovery = {
    shadow: recover(page("Timeout waiting for strategy element ll-strategy-dashboard-utility-tariffs to be registered")),
    plain: recover(page("Timeout waiting for strategy element ll-strategy-utility-tariffs to be registered")),
    other: recover(page("Timeout waiting for strategy element ll-strategy-dashboard-someone-else to be registered")),
    healthy: recover(page("Bill so far")),
    nothing: recover(null),
    huge: recover(element(Array.from({ length: 20000 }, () => text("x")))),
    last: recover(element([element(Array.from({ length: 7000 }, () => text("x")).concat([text("Timeout waiting for strategy element ll-strategy-dashboard-utility-tariffs")]))])),
    calls: rebuilt.length,
  };
  await new Promise((resolve) => setTimeout(resolve, 450));
  console.log(JSON.stringify({
    names: before, againInNewRegistry: Object.keys(fresh), afterFirst, afterSecond,
    ok: ok.views[0], brokenText: broken.views[0].cards[0].content, slow, tries, calls,
    neverText: never.views[0].cards[0].content, recovery, trace: window.utilityTariffsStrategy,
    suggestions: Strategy.getCreateSuggestions({}), noEditor: Strategy.noEditor,
    listed: window.customStrategies.find((e) => e.type === "utility-tariffs"),
  }));
  process.exit(0); // the script's 30 second watch would otherwise hold node open
})();
"""


@pytest.fixture(scope="module")
def script_run(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    if NODE is None:
        pytest.skip("node is not installed")
    harness = tmp_path_factory.mktemp("harness") / "run.js"
    harness.write_text(HARNESS, encoding="utf-8")
    done = subprocess.run(
        [NODE, str(harness), str(SCRIPT_FILE)], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_script_defines_both_names_and_defines_them_again_in_a_new_registry(
    script_run: dict[str, Any],
) -> None:
    both = ["ll-strategy-dashboard-utility-tariffs", "ll-strategy-utility-tariffs"]
    assert script_run["names"] == both
    assert script_run["againInNewRegistry"] == both
    assert {name for name, _at in script_run["trace"]["defined"]} == set(both)


def test_the_script_lists_itself_once_beside_other_strategies(script_run: dict[str, Any]) -> None:
    assert script_run["afterFirst"] == ["someone-elses", "utility-tariffs"]
    assert script_run["afterSecond"] == ["someone-elses", "utility-tariffs"]
    assert script_run["listed"]["name"] == "Utility Tariffs"
    assert script_run["noEditor"] is True
    assert script_run["suggestions"]["title"] == "Utility Tariffs"


def test_the_script_asks_again_while_the_integration_starts(script_run: dict[str, Any]) -> None:
    assert script_run["ok"] == {"type": WS_TYPE, "dark": False}  # the page's theme goes along
    assert script_run["tries"] == 3
    assert script_run["slow"] == {"views": [{"title": "ready"}]}
    assert script_run["calls"] > 1  # kept asking until the wait ran out
    assert "troubleshooting" in script_run["neverText"]
    assert "it broke" in script_run["brokenText"]


def test_the_script_finds_the_timeout_card_anywhere_on_the_page(
    script_run: dict[str, Any],
) -> None:
    recovery = script_run["recovery"]

    assert (recovery["shadow"], recovery["plain"]) == (True, True)
    assert (recovery["other"], recovery["healthy"], recovery["nothing"]) == (False, False, False)
    assert recovery["huge"] is False
    assert recovery["last"] is True  # a real page holds about 6,000 nodes, so 7,000 are searched
    assert recovery["calls"] == 3


class _Resources:
    """The stored Lovelace resource list, with what the script's code calls."""

    def __init__(self, urls: list[str]) -> None:
        self.items = [{"id": str(n), "url": url, "type": "module"} for n, url in enumerate(urls)]

    async def async_get_info(self) -> dict[str, int]:
        return {"resources": len(self.items)}

    def async_items(self) -> list[dict[str, str]]:
        return list(self.items)

    async def async_create_item(self, data: dict[str, str]) -> None:
        self.items.append({"id": "new", "url": data["url"], "type": data["res_type"]})

    async def async_delete_item(self, item_id: str) -> None:
        self.items = [item for item in self.items if item["id"] != item_id]


def _hass_with(resources: _Resources) -> Any:
    return SimpleNamespace(data={"lovelace": {"resources": resources}})


async def test_the_script_is_kept_as_one_resource_at_this_versions_address() -> None:
    other = "/local/other.js"
    resources = _Resources([other, f"{SCRIPT_PATH}?v=0.1", f"{SCRIPT_PATH}?v=0.2"])

    await async_sync_resource(_hass_with(resources), "0.2")
    await async_sync_resource(_hass_with(resources), "0.2")

    assert [item["url"] for item in resources.items] == [other, f"{SCRIPT_PATH}?v=0.2"]


async def test_the_resource_is_left_alone_where_the_list_is_not_stored() -> None:
    await async_sync_resource(SimpleNamespace(data={}), "0.2")  # no error, nothing to write
    await async_remove_resource(SimpleNamespace(data={"lovelace": {"resources": None}}))


async def test_removing_the_last_entry_takes_the_resource_out() -> None:
    other = "/local/other.js"
    resources = _Resources([other, f"{SCRIPT_PATH}?v=0.2"])

    await async_remove_resource(_hass_with(resources))

    assert [item["url"] for item in resources.items] == [other]


async def test_each_custom_utility_gets_a_tab_with_its_own_name_unit_and_path(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    typical = {"typical_amount": 60.0, "typical_per": "month"}
    await add_first(hass, "LPG tank", "l", typical)
    await add_another(hass, "Water", "m3", typical)

    config = await build_dashboard(hass)

    assert config is not None
    tabs = [(v["title"], v["path"], v["icon"]) for v in config["views"]]
    assert [t[0] for t in tabs] == ["LPG tank", "Water"]
    assert len({t[1] for t in tabs}) == 2
    text = json.dumps(config)
    assert "sensor.lpg_tank_price" in text
    assert "sensor.water_price" in text
    assert "sensor.lpg_tank_estimated_bill" in text
    assert "not_set_up" in text  # no meter, so the bill sensor is not there
    assert "electricity" not in text.lower()
    assert "sensor.water_price" not in json.dumps(config["views"][0])


async def test_a_custom_utility_tab_sits_after_the_electricity_and_gas_tabs(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)
    await add_another(hass, "Water", "m3", {"typical_amount": 60.0, "typical_per": "month"})

    config = await build_dashboard(hass)

    assert config is not None
    assert [v["path"] for v in config["views"]][0] == "bill"
    assert config["views"][-1]["title"] == "Water"
