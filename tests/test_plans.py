"""Suggesting a cheaper plan: the ranking of the store's plans over the last whole bill."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import pytest
import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.template import Template
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, StoreError, folder_reader

from custom_components.utility_tariffs import coordinator as coordinator_module
from custom_components.utility_tariffs import plan_steps
from custom_components.utility_tariffs.const import CONF_IMPORT_ENERGY, DOMAIN
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from custom_components.utility_tariffs.labels import Labels
from custom_components.utility_tariffs.plan_search import attributes
from tests.helpers import ROOT, async_reader
from tests.support.building import build_store
from tests.support.fixtures import country, flat, tariff, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel, state_of
from tests.support.history import fill_october

EXAMPLE = ROOT / "docs" / "examples" / "bill-dashboard.yaml"
METER = "sensor.meter_in"
DUBLIN = ZoneInfo("Europe/Dublin")
TODAY = date(2026, 11, 14)


async def _entry(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    return await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})


async def test_no_ranking_sensors_without_a_meter(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    await setup_fuel(hass)

    assert hass.states.get("sensor.electricity_tariff_plan_rank") is None


async def test_no_rank_until_a_bill_is_recorded(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    await _entry(hass, freezer)
    await hass.async_block_till_done()

    assert state_of(hass, "plan_rank") == "unknown"


async def test_a_cheaper_plan_is_ranked_first_and_suggested(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry = await _entry(hass, freezer)
    coordinator = coordinator_of(entry)
    fill_october(coordinator)

    await coordinator.ranker.async_refresh(TODAY)
    coordinator.async_update_listeners()

    assert state_of(hass, "plan_rank") == "2"
    assert float(state_of(hass, "cheapest_plan_saving")) > 0
    attributes = hass.states.get("sensor.electricity_tariff_plan_rank").attributes
    assert attributes["plans_compared"] == 2
    assert attributes["standing"] == "2 of 2"
    assert attributes["top_plans"][0]["plan"] == "P Energy Flat"
    assert attributes["top_plans"][1]["yours"] is True
    for plan in attributes["top_plans"]:  # the last bill line by line, on each plan listed
        lines = attributes["plan_lines"]["Your plan" if plan["yours"] else plan["plan"]]
        assert sum(line["paid"] for line in lines) == pytest.approx(plan["bill"], abs=0.02)
    assert {line["line"] for line in attributes["plan_lines"]["P Energy Flat"]} != {
        line["line"] for line in attributes["plan_lines"]["Your plan"]
    }
    card = next(
        c for v in yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))["views"]
        for s in v["sections"] for c in s["cards"]
        if c["type"] == "markdown" and "Your last bill on" in c["content"]
    )
    drawn = unquote(Template(card["content"], hass).async_render(parse_result=False))
    assert ">P Energy Flat</text>" in drawn  # the what-if table, on the cheapest plan
    assert ">Total</text>" in drawn
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "cheaper_plan")
    assert issue is not None
    saving = hass.states.get("sensor.electricity_tariff_cheapest_plan_saving").attributes
    ranking = coordinator.ranker.ranking
    assert saving["days_recorded"] == ranking.days_recorded > 0
    assert saving["period_start"] == ranking.first_day.isoformat()
    assert issue.translation_placeholders["days"] == str(ranking.days_recorded)
    assert issue.translation_placeholders["last"] == ranking.last_day.isoformat()


async def test_the_cheapest_plan_raises_no_suggestion(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    entry = await _entry(hass, freezer)
    coordinator = coordinator_of(entry)
    fill_october(coordinator)
    await coordinator.ranker.async_refresh(TODAY)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "cheaper_plan") is not None

    # Following the cheaper plan instead leaves nothing cheaper to suggest.
    sub = next(iter(entry.subentries.values()))
    hass.config_entries.async_update_subentry(
        entry, sub, data={**sub.data, "tariff": "flat", "area": "all"}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = coordinator_of(entry)
    fill_october(coordinator)
    await coordinator.ranker.async_refresh(TODAY)

    assert coordinator.ranker.ranking.current_rank == 1
    assert coordinator.ranker.ranking.saving == 0
    assert ir.async_get(hass).async_get_issue(DOMAIN, "cheaper_plan") is None


async def test_a_store_that_cannot_be_read_keeps_the_last_ranking(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = await _entry(hass, freezer)
    coordinator = coordinator_of(entry)
    fill_october(coordinator)
    kept = await coordinator.ranker.async_refresh(TODAY)

    async def down(*args, **kwargs):
        raise StoreError("down")

    monkeypatch.setattr("custom_components.utility_tariffs.plan_ranker.find_plans", down)
    again = await coordinator.ranker.async_refresh(TODAY)

    assert kept is not None
    assert again is None
    assert coordinator.ranker.ranking == kept


async def test_a_network_only_plan_is_not_ranked_against_a_whole_bill(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    files = {"p/plan/1.json": tariff(), "p/grid/1.json": flat("0.05", component="network")}
    folder = write_store(tmp_path, files)
    build_store(folder)
    access = TariffStoreAccess(
        hass, AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
    )
    monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)
    monkeypatch.setattr(coordinator_module, "store_access", lambda _hass, _service="electricity": access)
    entry = await _entry(hass, freezer)
    coordinator = coordinator_of(entry)
    fill_october(coordinator)

    await coordinator.ranker.async_refresh(TODAY)

    ranking = coordinator.ranker.ranking
    assert ranking.compared == 1
    assert ranking.saving == 0
    assert ranking.other_kind == 1
    assert attributes(ranking, Labels())["plans_of_another_kind_left_out"] == 1


async def test_a_plan_not_sold_in_the_households_region_is_not_ranked(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    files = {"p/plan/1.json": tariff(regions=["IE-D"]), "p/flat/1.json": flat(regions=["IE-L"])}
    block = {**country(), "regions": {"IE-D": {"name": "Dublin"}, "IE-L": {"name": "Leinster"}}}
    folder = write_store(tmp_path, files, block=block)
    build_store(folder)
    access = TariffStoreAccess(
        hass, AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
    )
    monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)
    monkeypatch.setattr(coordinator_module, "store_access", lambda _hass, _service="electricity": access)
    freezer.move_to(NOON)
    hass.states.async_set(METER, "100", {"unit_of_measurement": "kWh"})
    entry = await setup_fuel(
        hass, {**DATA, "region": "IE-D"}, options={CONF_IMPORT_ENERGY: METER}
    )
    coordinator = coordinator_of(entry)
    fill_october(coordinator)

    await coordinator.ranker.async_refresh(TODAY)

    assert coordinator.ranker.ranking.compared == 1
    assert coordinator.ranker.ranking.saving == 0


async def _rank_with(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path, files: dict[str, dict],
):
    folder = write_store(tmp_path, files)
    build_store(folder)
    access = TariffStoreAccess(
        hass, AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
    )
    monkeypatch.setattr(plan_steps, "store_access", lambda _hass, _service="electricity": access)
    monkeypatch.setattr(coordinator_module, "store_access", lambda _hass, _service="electricity": access)
    coordinator = coordinator_of(await _entry(hass, freezer))
    fill_october(coordinator)
    await coordinator.ranker.async_refresh(TODAY)
    return coordinator.ranker.ranking


async def test_a_plan_closed_to_new_customers_is_not_suggested(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    files = {"p/plan/1.json": tariff(), "p/flat/1.json": flat(closed_to_new=True)}

    ranking = await _rank_with(hass, freezer, monkeypatch, tmp_path, files)

    assert ranking.compared == 1
    assert ranking.cheapest == ""
    assert ir.async_get(hass).async_get_issue(DOMAIN, "cheaper_plan") is None


async def test_a_followed_plan_that_closed_is_still_ranked(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    files = {"p/plan/1.json": tariff(closed_to_new=True), "p/flat/1.json": flat()}

    ranking = await _rank_with(hass, freezer, monkeypatch, tmp_path, files)

    assert ranking.compared == 2
    assert ranking.current_rank == 2
    assert ranking.cheapest == "P Energy Flat"
    assert state_of(hass, "tariff_status") == "current"
