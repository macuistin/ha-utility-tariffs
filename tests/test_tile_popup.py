"""The popup of the tariff tile: it stays put while it is drawn again, and names the battery."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

import pytest

from custom_components.utility_tariffs.strategy import TILE_FILE

# A page just real enough to draw the popup into: every part remembers how often it was written.
HARNESS = """
globalThis.HTMLElement = class {};
globalThis.window = { innerWidth: 412, innerHeight: 870, matchMedia: () => ({ matches: true }) };
const { TariffSheet, TariffTile, store, story, flowLines } = await import(process.argv[2]);
const HOUR = 3600000;
Date.now = () => Date.parse("2026-11-14T17:30:00Z");
const iso = (hour) => new Date(Date.parse("2026-11-14T00:00:00Z") + hour * HOUR).toISOString();
const tile = {
  key: "e", service: "electricity", title: "A plan", path: "bill", currency: "EUR", price_unit: "EUR/kWh",
  entities: { cost_rate: "sensor.rate", import_price: "sensor.price" }, battery_soc: null,
  meters: { import: "sensor.meter", house: "sensor.house", battery_discharge: "sensor.out" },
  statistics: { import: "i", export: "x" }, dynamic: false, out_of_date: null, cost_today: 1.5, saved_today: null, best_times: [],
  prices: [{ start: iso(0), end: iso(48), price: 0.3, export_price: 0.1, band: "Day", level: "mid" }],
  powers: { house: 2, battery_discharge: 2 },
};
const state = (value, attributes = {}) => ({ state: String(value), attributes });
const hass = {
  locale: { language: "en", time_format: "24" }, config: { time_zone: "UTC" }, themes: {},
  states: { "sensor.rate": state(0, { import_power_kw: 0, export_power_kw: 0 }), "sensor.price": state(0.3) },
};

const writes = {}, parts = {};
const part = (name) => parts[name] ??= {
  set innerHTML(html) { writes[name] = (writes[name] ?? 0) + 1; this.html = html; }, get innerHTML() { return this.html; },
  querySelector: (inner) => part(`${name} ${inner}`), setAttribute() {}, textContent: "", value: "", max: 0,
};
const sheet = new TariffSheet();
Object.assign(sheet, {
  config: {}, key: "e", _hass: hass, tab: null, list: false, info: false, at: null, playing: null,
  classList: { toggle() {} }, read: { keep: () => () => {}, clear() {} },
  shadowRoot: { set innerHTML(html) { writes.root = (writes.root ?? 0) + 1; }, querySelector: part },
});
store.tiles = [tile];
sheet.draw();
for (const stop of sheet.stops().slice(0, 5)) { sheet.at = stop; sheet.draw(); }

const lines = (more, form) => flowLines(story({ ...tile, ...more }, hass), form).replace(/<[^>]*>/g, "|").split("|").filter(Boolean);
console.log(JSON.stringify({
  writes, slider: part(".replay input").max,
  tall: lines({}, { long: true, two: true }),
  wide: lines({}, { long: true, two: false }),
  share: lines({ powers: { house: 2, battery_discharge: 1.5 } }, { long: true, two: true }),
  none: lines({ powers: { house: 2, battery_discharge: 0 } }, { long: true, two: true }),
}));
"""


@pytest.fixture(scope="module")
def popup(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    harness = tmp_path_factory.mktemp("popup") / "run.mjs"
    harness.write_text(HARNESS, encoding="utf-8")
    done = subprocess.run(  # noqa: S603 - node runs the card's own script
        [node, str(harness), TILE_FILE.as_uri()], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_playback_keeps_the_popup_its_buttons_and_its_slider(popup: dict[str, Any]) -> None:
    writes = popup["writes"]

    assert writes["root"] == 1  # the sheet, its scroll and the replay bar are made once
    assert writes[".head"] == 1  # the close button is never replaced under a finger
    assert writes[".fixed"] == 1  # nor are the tabs
    assert writes[".picbox"] > 1  # while the picture does move
    assert popup["slider"] == 17


def test_the_battery_is_named_with_its_share_of_the_use(popup: dict[str, Any]) -> None:
    assert popup["tall"] == ["Battery gives 2.0 kW, all you use"]
    assert popup["wide"] == ["Battery 2.0 kW · 100%"]
    assert popup["share"] == ["Battery gives 1.5 kW, 75% of use"]
    assert "Battery" not in " ".join(popup["none"])
