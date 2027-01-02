"""The last comparison of plans is shown again after a restart, and only while it still holds."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from utility_tariffs_lib.tariffaccess import find_plans
from utility_tariffs_lib.tariffstore import StoreError

from custom_components.utility_tariffs.board import BillBook, board_of
from custom_components.utility_tariffs.const import (
    CONF_COMPARE_BILLS,
    CONF_IMPORT_ENERGY,
    DOMAIN,
)
from custom_components.utility_tariffs.plan_ranker import TRY_AGAIN, PlanRanker
from tests.support.fuel import NOON, coordinator_of, setup_fuel, state_of, subentry_id
from tests.support.history import fill_october
from tests.support.meters import METER, set_meter

TODAY = date(2026, 11, 14)
GATHER = "custom_components.utility_tariffs.plan_ranker.find_plans"

pytestmark = pytest.mark.usefixtures("use_store")


@pytest.fixture
async def ranked(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> MockConfigEntry:
    """A tariff whose plans were compared over October."""
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    entry = await setup_fuel(hass, options={CONF_IMPORT_ENERGY: METER})
    fill_october(coordinator_of(entry))
    await coordinator_of(entry).ranker.async_refresh(TODAY)
    return entry


async def _restart(
    hass: HomeAssistant, entry: MockConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> Any:
    """Load the entry again, stopped at the moment before any plan has been priced."""
    monkeypatch.setattr(PlanRanker, "async_start", lambda _self: None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return coordinator_of(entry)


def _change(hass: HomeAssistant, entry: MockConfigEntry, **settings: Any) -> None:
    sub = next(iter(entry.subentries.values()))
    hass.config_entries.async_update_subentry(entry, sub, data={**sub.data, **settings})


async def test_the_comparison_is_shown_again_after_a_restart(
    hass: HomeAssistant, ranked: MockConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = coordinator_of(ranked).ranker
    shown = (await board_of(hass, coordinator_of(ranked), BillBook()))["comparison"]

    coordinator = await _restart(hass, ranked, monkeypatch)

    assert coordinator.ranker is not before
    assert coordinator.ranker.rankings == before.rankings
    assert (await board_of(hass, coordinator, BillBook()))["comparison"] == shown
    assert state_of(hass, "plan_rank") == "2"
    assert ir.async_get(hass).async_get_issue(DOMAIN, "cheaper_plan") is not None


async def test_another_plan_does_not_get_the_comparison_of_the_one_before(
    hass: HomeAssistant, ranked: MockConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> None:
    _change(hass, ranked, tariff="flat", area="all")

    assert (await _restart(hass, ranked, monkeypatch)).ranker.rankings == {}


async def test_the_range_shown_does_not_matter_to_what_is_kept(
    hass: HomeAssistant, ranked: MockConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> None:
    _change(hass, ranked, **{CONF_COMPARE_BILLS: "3"})

    assert (await _restart(hass, ranked, monkeypatch)).ranker.ranking is not None


async def test_a_comparison_of_an_older_bill_is_not_shown_as_the_last(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, ranked: MockConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freezer.move_to("2026-12-02 12:00:00+00:00")

    assert (await _restart(hass, ranked, monkeypatch)).ranker.rankings == {}


async def test_a_file_from_another_version_is_left_alone(
    hass: HomeAssistant, ranked: MockConfigEntry, monkeypatch: pytest.MonkeyPatch,
    hass_storage: dict[str, Any],
) -> None:
    key = f"{DOMAIN}.plan_ranking_{subentry_id(ranked)}"
    saved = json.loads(json.dumps(hass_storage[key]))
    saved["data"]["ranges"]["1"]["ranking"]["unheard_of"] = 1
    hass_storage[key] = saved

    assert (await _restart(hass, ranked, monkeypatch)).ranker.rankings == {}


async def test_the_comparison_goes_with_the_tariff(
    hass: HomeAssistant, ranked: MockConfigEntry, hass_storage: dict[str, Any]
) -> None:
    key = f"{DOMAIN}.plan_ranking_{subentry_id(ranked)}"
    assert key in hass_storage

    await hass.config_entries.async_remove(ranked.entry_id)

    assert key not in hass_storage


async def test_the_board_says_when_plans_are_being_compared(
    hass: HomeAssistant, ranked: MockConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> None:
    coordinator = coordinator_of(ranked)
    seen: list[bool] = []

    async def look(*_args: Any) -> None:
        seen.append((await board_of(hass, coordinator, BillBook()))["comparing"])
        raise ValueError("stop here")

    monkeypatch.setattr(GATHER, look)
    await coordinator.ranker.async_refresh(TODAY)
    monkeypatch.undo()
    await coordinator.ranker.async_refresh(TODAY)

    assert seen == [True]
    assert (await board_of(hass, coordinator, BillBook()))["comparing"] is False


async def test_plans_that_could_not_be_read_are_tried_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, ranked: MockConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ranker = coordinator_of(ranked).ranker
    ranker.rankings = {}
    tried: list[int] = []

    async def down_once(*args: Any) -> Any:
        tried.append(1)
        if len(tried) == 1:
            raise StoreError("down")
        return await find_plans(*args)

    monkeypatch.setattr(GATHER, down_once)
    await ranker.async_refresh(TODAY)
    assert (ranker.ranking, ranker.comparing) == (None, True)

    freezer.tick(TRY_AGAIN + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(tried) == 2
    assert ranker.ranking is not None
    assert ranker.comparing is False
