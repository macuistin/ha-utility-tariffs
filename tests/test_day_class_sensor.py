"""A plan priced by day class: the class of today and tomorrow, and the price of the class day."""

from __future__ import annotations

from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader

from custom_components.utility_tariffs import coordinator, plan_steps
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import country, tariff, write_store
from tests.support.fuel import DATA, NOON, setup_fuel, state_of

BANDS = [{"name": "Standard"},
         {"name": "Red", "hours": "00:00-23:59", "events": "colour-red"},
         {"name": "White", "hours": "00:00-23:59", "events": "colour-white"}]
RATES = {"Standard": "0.20", "Red": "0.70", "White": "0.30"}


def _lists(last: str) -> dict:
    source = "https://example.test/colours"

    def one(*periods: list[str]) -> dict:
        return {"source": source, "from": "2026-11-01", "to": last, "periods": [list(p) for p in periods]}

    white = [["2026-11-15T06:00:00+00:00", "2026-11-16T06:00:00+00:00"]] if last >= "2026-11-15" else []
    return {
        "colour-red": one(["2026-11-14T06:00:00+00:00", "2026-11-15T06:00:00+00:00"]),
        "colour-white": one(*white),
    }


def _install(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, last: str) -> None:
    files = {
        "p/days/1.json": tariff(bands=BANDS, areas={"all": {"standing": "1", "rates": RATES}}),
        "p/plain/1.json": tariff(areas={"all": {"standing": "1", "rates": {"Day": "0.3", "Night": "0.1"}}}),
    }
    folder = write_store(tmp_path, files, block={**country(), "events": _lists(last)})
    build_store(folder)
    access = TariffStoreAccess(hass, AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache()))
    monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)
    monkeypatch.setattr(coordinator, "store_access", lambda _hass, _service="electricity": access)


def _data(tariff_id: str) -> dict[str, str]:
    return {**DATA, "tariff": tariff_id, "area": "all", "name": tariff_id}


async def test_the_sensors_show_the_class_of_today_and_tomorrow(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(hass, monkeypatch, tmp_path, "2026-11-16")
    freezer.move_to(NOON)
    await setup_fuel(hass, _data("days"))

    assert state_of(hass, "day_class_today") == "red"
    assert state_of(hass, "day_class_tomorrow") == "white"


async def test_the_price_now_is_the_price_of_the_class_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(hass, monkeypatch, tmp_path, "2026-11-16")
    freezer.move_to(NOON)
    await setup_fuel(hass, _data("days"))

    assert float(state_of(hass, "import_price")) == pytest.approx(0.70)


async def test_a_day_not_announced_yet_is_unknown_not_standard(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(hass, monkeypatch, tmp_path, "2026-11-14")
    freezer.move_to(NOON)
    await setup_fuel(hass, _data("days"))

    assert state_of(hass, "day_class_today") == "red"
    assert state_of(hass, "day_class_tomorrow") == "unknown"


async def test_a_plan_with_no_day_classes_has_no_such_sensors(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(hass, monkeypatch, tmp_path, "2026-11-16")
    freezer.move_to(NOON)
    await setup_fuel(hass, _data("plain"))

    assert hass.states.get("sensor.electricity_tariff_day_class_today") is None
