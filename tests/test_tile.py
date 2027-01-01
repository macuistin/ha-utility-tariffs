"""The tariff tile: what the card is told about each tariff, and the script it is served."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.strategy import TILE_FILE, TILE_PATH
from custom_components.utility_tariffs.tile import build_tiles, dashboard_url, price_rows
from tests.support.fuel import GAS, NOON, coordinator_of, setup_fuel
from tests.support.meters import (
    HOUSE,
    METER,
    book_import,
    house_meter_setup,
    import_meter_setup,
    pass_minute,
    set_meter,
)


async def _tile(hass: HomeAssistant, service: str = "electricity") -> dict[str, Any]:
    found = await build_tiles(hass)
    return next(tile for tile in found["tiles"] if tile["service"] == service)


async def test_a_tariff_with_no_meter_is_told_its_prices_and_no_money(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    tile = await _tile(hass)

    assert tile["path"] == "bill"
    assert tile["currency"] == "EUR"
    assert tile["powers"] is None
    assert tile["cost_today"] is None
    assert tile["saved_today"] is None
    assert tile["meters"] == {}
    assert tile["entities"]["import_price"] == "sensor.electricity_tariff_import_price"
    assert "cost_rate" not in tile["entities"]  # no meter, so no sensor to read
    assert tile["drawn"] == []  # what the picture of the home in the popup draws
    assert tile["power_sensors"] is None


async def test_the_prices_run_from_the_start_of_today_and_the_cheapest_band_is_low(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    prices = (await _tile(hass))["prices"]

    assert prices[0]["start"] == "2026-11-14T00:00:00+00:00"
    assert prices[-1]["end"] == "2026-11-16T00:00:00+00:00"
    assert {(row["band"], row["price"], row["level"]) for row in prices} == {
        ("Night", 0.15, "low"), ("Day", 0.3, "high"),
    }
    assert all(a["end"] == b["start"] for a, b in zip(prices, prices[1:], strict=False))


async def test_one_price_all_day_is_neither_low_nor_high(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, GAS)

    tile = await _tile(hass, "gas")

    assert tile["path"] == "gas"
    assert {row["level"] for row in tile["prices"]} == {"mid"}
    assert tile["best_times"] == []  # the best time to run something is an electricity question


async def test_a_price_feed_is_rated_against_the_prices_ahead(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    coordinator = coordinator_of(await setup_fuel(hass))
    coordinator.data = replace(coordinator.data, feeds=("a-feed",))

    rows = price_rows(coordinator, dt_util.now())

    assert {(row["price"], row["level"]) for row in rows} == {(0.15, "low"), (0.3, "high")}


async def test_a_meter_gives_the_power_and_what_today_has_cost(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry, accountant = await import_meter_setup(hass, freezer)
    book_import(accountant, 2.0, 9)  # 2 kWh at the day price of 0.30
    set_meter(hass, METER, 100.5)
    await pass_minute(hass, freezer)
    assert (await _tile(hass))["powers"] == {}  # one step does not say how long it took
    set_meter(hass, METER, 101.0)
    await pass_minute(hass, freezer)

    tile = await _tile(hass)

    assert tile["powers"] == {"import": 30.0}  # half a kWh in a minute
    assert tile["meters"] == {"import": METER}
    assert tile["cost_today"] is not None and tile["cost_today"] > 0.6
    assert tile["saved_today"] is None  # no house meter, so no saving to show
    assert tile["entities"]["cost_rate"] == "sensor.electricity_tariff_cost_rate"
    assert tile["statistics"]["import"].endswith("_import_cost")
    assert tile["statistics"]["export"].endswith("_export_compensation")


async def test_a_meter_that_has_not_risen_yet_is_still_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await import_meter_setup(hass, freezer)

    tile = await _tile(hass)

    assert tile["powers"] == {}  # no power to show yet, and not the None of a tariff with no meter
    assert tile["cost_today"] is not None


async def test_a_house_meter_adds_its_power(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await house_meter_setup(hass, freezer)
    await pass_minute(hass, freezer)
    assert (await _tile(hass))["powers"] == {}  # a meter that has not moved yet is not at 0
    for step in (1, 2):
        set_meter(hass, METER, 100.0 + step / 10)
        set_meter(hass, HOUSE, 50.0 + step / 10)
        await pass_minute(hass, freezer)

    tile = await _tile(hass)

    assert set(tile["powers"]) == {"import", "house"}
    assert set(tile["meters"]) == {"import", "house"}


async def test_the_best_time_for_a_job_is_the_night_rate_and_saves_on_starting_now(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    jobs = {job["job"]: job for job in (await _tile(hass))["best_times"]}

    assert set(jobs) == {"dishwasher", "car", "washing_machine", "dryer", "hot_water"}
    dishwasher = jobs["dishwasher"]  # 1.2 kWh over two hours: 0.36 by day, 0.18 by night
    assert dishwasher["start"] == "2026-11-14T23:00:00+00:00"
    assert dishwasher["cost"] == 0.18
    assert dishwasher["saving"] == 0.18


async def test_electricity_comes_first(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass, GAS)
    await setup_fuel(hass)

    found = await build_tiles(hass)

    assert [tile["service"] for tile in found["tiles"]] == ["electricity", "gas"]
    assert found["dashboard"] is None  # no dashboard shows the bundled strategy


async def test_no_tariff_gives_no_tile(hass: HomeAssistant) -> None:
    assert await build_tiles(hass) == {"dashboard": None, "tiles": []}


def _dashboard(config: object) -> SimpleNamespace:
    async def load(force: bool) -> object:
        if isinstance(config, Exception):
            raise config
        return config

    return SimpleNamespace(async_load=load)


async def test_the_dashboard_is_the_first_one_that_shows_the_bundled_strategy() -> None:
    dashboards = {
        None: _dashboard({"strategy": {"type": "custom:utility-tariffs"}}),  # the default has no address
        "broken": _dashboard(ValueError("cannot be read")),
        "plain": _dashboard({"views": []}),
        "other": _dashboard({"strategy": {"type": "original-states"}}),
        "energy-bill": _dashboard({"strategy": {"type": "custom:utility-tariffs"}}),
    }
    hass: Any = SimpleNamespace(data={"lovelace": SimpleNamespace(dashboards=dashboards)})

    assert await dashboard_url(hass) == "/energy-bill"


async def test_no_dashboard_is_named_when_lovelace_is_not_set_up() -> None:
    hass: Any = SimpleNamespace(data={})

    assert await dashboard_url(hass) is None


async def test_the_websocket_command_returns_the_tiles(
    hass: HomeAssistant,
    hass_ws_client: Callable[..., Any],
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
) -> None:
    client = await hass_ws_client(hass)  # before time is frozen
    freezer.move_to(NOON)
    await setup_fuel(hass)

    await client.send_json({"id": 1, "type": f"{DOMAIN}/tiles"})
    reply = await client.receive_json()

    assert reply["success"], reply
    assert [tile["service"] for tile in reply["result"]["tiles"]] == ["electricity"]


async def test_the_card_script_is_served(
    hass: HomeAssistant, hass_client: Callable[..., Any], use_store: Callable[..., Path]
) -> None:
    assert await async_setup_component(hass, "http", {})
    await setup_fuel(hass)
    client = await hass_client()

    reply = await client.get(TILE_PATH)

    assert reply.status == 200
    assert await reply.text() == TILE_FILE.read_text(encoding="utf-8")


HARNESS = """
globalThis.HTMLElement = class {};
const { story, usualDay, nextChange, slotsOf, store, lastTab } = await import(process.argv[2]);
const HOUR = 3600000, now = Date.now(), midnight = now - (now % (24 * HOUR));
const iso = (ms) => new Date(ms).toISOString();
const band = (from, to, name, price, level) => ({
  start: iso(midnight + from * HOUR), end: iso(midnight + to * HOUR), price, export_price: 0.1, band: name, level,
});
const tile = {
  key: "e", service: "electricity", title: "A plan", path: "bill", currency: "EUR", price_unit: "EUR/kWh",
  entities: { cost_rate: "sensor.rate", bill_so_far: "sensor.bill", last_bill: "sensor.last", import_price: "sensor.price" },
  battery_soc: null, meters: { import: "sensor.meter" }, statistics: { import: "i", export: "x" },
  dynamic: false, out_of_date: null, prices: [band(0, 24, "Day", 0.3, "high"), band(24, 48, "Night", 0.15, "low")],
  powers: { import: 2 }, cost_today: 1.5, saved_today: null, best_times: [],
};
const state = (value, attributes = {}) => ({ state: String(value), attributes });
const hass = {
  locale: { language: "en", time_format: "24" }, config: { time_zone: "UTC" },
  states: {
    "sensor.rate": state(0.6, { import_power_kw: 2, export_power_kw: 0 }),
    "sensor.bill": state(40, { projected_bill: 90.4 }), "sensor.last": state(100), "sensor.price": state(0.3),
  },
};
const told = (st) => ({ lead: st.lead, big: st.big, unit: st.unit, flow: st.flow.long, until: st.until, known: st.known, heading: st.heading });
const selling = { ...hass, states: { ...hass.states, "sensor.rate": state(-0.2, { import_power_kw: 0, export_power_kw: 2 }) } };
const gas = { ...tile, service: "gas", cost_today: 1.92 };
const week = (v) => Array(24).fill(v);
const days = {};
const voice = story(tile, hass).voice;
for (let back = 0; back <= 4; back++) days[voice.local(now - back * 7 * 24 * HOUR).day] = week(back ? 0.2 : 0.1);
const hour = voice.local(now).hour;
console.log(JSON.stringify({
  buying: told(story(tile, hass)), selling: told(story(tile, selling)),
  noMeter: told(story({ ...tile, powers: null, cost_today: null }, hass)),
  waiting: story({ ...tile, powers: {} }, { ...hass, states: { ...hass.states, "sensor.rate": state("unknown") } }),
  late: story({ ...tile, powers: {}, cost_today: null, late: true }, { ...hass, states: { ...hass.states, "sensor.rate": undefined } }),
  lateGas: told(story({ ...gas, powers: {}, cost_today: null, late: true }, hass)),
  stepped: told(story(tile, { ...hass, states: { ...hass.states, "sensor.bill": state(40, { projected_bill: 90.4, tier: 2 }) } })),
  old: told(story({ ...tile, out_of_date: "2026-11-14" }, hass)), gas: told(story(gas, hass)),
  next: nextChange(slotsOf(tile), now).s === midnight + 24 * HOUR,
  usual: usualDay(days, now, voice), hour, tiles: store.tiles,
  lines: ["Standing", "Levy", "VAT", "Saving", "Export", "Credit", "Export Export", "Export Night", "Day", "constructor"].map((name) => voice.line(name)),
  lastBars: lastTab(story(tile, hass), { ...hass, states: { ...hass.states, "sensor.last": state(100, {
    period_end: "2026-10-31", bills: [{ period_end: "2026-09-30", total: 80 }, { period_end: "2026-10-31", total: 100 }] }) } }).match(/data-tip="[^"]+"/g),
}));
"""


@pytest.fixture(scope="module")
def card_run(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    harness = tmp_path_factory.mktemp("card") / "run.mjs"
    harness.write_text(HARNESS, encoding="utf-8")
    done = subprocess.run(  # noqa: S603 - node runs the card's own script
        [node, str(harness), TILE_FILE.as_uri()], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_a_line_the_bill_names_by_its_key_is_said_in_words(card_run: dict[str, Any]) -> None:
    assert card_run["lines"] == [
        "Standing charge", "Monthly charge", "VAT", "Saving", "Export", "Export", "Export", "Export Night",
        "Day", "constructor",
    ]


def test_the_card_leads_with_what_buying_costs_an_hour(card_run: dict[str, Any]) -> None:
    buying = card_run["buying"]

    assert buying["lead"] == "Electricity is costing you"
    assert (buying["big"], buying["unit"]) == ("€0.60", "an hour")
    assert buying["flow"] == "Buying 2.0 kW at €0.300 per kWh"
    assert buying["until"] == "Day rate until 00:00"
    assert buying["heading"] == 90.4


def test_the_last_bill_is_drawn_once_among_the_earlier_ones(card_run: dict[str, Any]) -> None:
    assert len(card_run["lastBars"]) == 3  # one earlier bill, the last one and what this one heads for


def test_the_card_says_earning_while_more_is_sold(card_run: dict[str, Any]) -> None:
    selling = card_run["selling"]

    assert selling["lead"] == "Electricity is earning you"
    assert selling["big"] == "€0.20"
    assert selling["flow"] == "Selling 2.0 kW at €0.100 per kWh"


def test_the_card_falls_back_to_the_price_with_no_meter_or_old_prices(
    card_run: dict[str, Any],
) -> None:
    no_meter, old = card_run["noMeter"], card_run["old"]

    assert (no_meter["lead"], no_meter["big"], no_meter["unit"]) == (
        "Electricity costs", "€0.300", "per kWh",
    )
    assert no_meter["until"] == "Add your meter to see what you spend"
    assert no_meter["known"] is False
    assert old["flow"] == "Old prices, from Nov 14"
    assert old["until"] == "Money figures are paused"
    assert old["known"] is False


def test_the_card_waits_for_the_meter_rather_than_say_nothing_is_used(
    card_run: dict[str, Any],
) -> None:
    waiting = card_run["waiting"]

    assert waiting["waiting"] is True
    assert waiting["lead"] == "Electricity costs"
    assert waiting["until"] == "Waiting for your meter to move"


def test_the_card_says_when_the_energy_comes_later(card_run: dict[str, Any]) -> None:
    late, gas = card_run["late"], card_run["lateGas"]

    assert (late["lead"], late["big"]) == ("Electricity costs", "€0.300")
    assert late["until"] == gas["until"] == "Your utility gives the energy later"
    assert late["known"] is gas["known"] is True  # the bill so far is still shown
    assert (gas["lead"], gas["big"]) == ("Gas costs", "€0.300")


def test_a_price_in_steps_has_its_heading_too(card_run: dict[str, Any]) -> None:
    assert card_run["buying"]["heading"] == 90.4
    assert card_run["stepped"]["heading"] == 90.4


def test_a_gas_card_leads_with_what_today_has_cost(card_run: dict[str, Any]) -> None:
    gas = card_run["gas"]

    assert (gas["lead"], gas["big"], gas["unit"]) == ("Gas has cost you", "€1.92", "today")


def test_the_card_compares_today_with_the_same_weekday(card_run: dict[str, Any]) -> None:
    hour = card_run["hour"]

    assert card_run["next"] is True
    assert card_run["tiles"] is None  # nothing is asked of Home Assistant until a card has it
    if hour == 0:
        assert card_run["usual"] is None  # no whole hour of today to compare yet
    else:
        assert card_run["usual"]["usual"] == pytest.approx(0.2 * hour)
        assert card_run["usual"]["today"] == pytest.approx(0.1 * hour)
