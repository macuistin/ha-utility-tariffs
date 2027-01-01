"""A followed plan that ends is followed on to the plan the store names as the one that took over."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry
from utility_tariffs_lib.tariffstore import folder_reader

from custom_components.utility_tariffs.const import DOMAIN
from tests.support.building import build_store
from tests.support.fixtures import country, flat, tariff, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel, subentry_id

PROMO = {**DATA, "tariff": "promo", "area": "all", "name": "P Energy Promo",
         "entity_key": "electricity/IE/p/promo/all"}
PRICE = "sensor.electricity_tariff_import_price"
AFTER = "2026-11-17 12:00:00+00:00"


class Swap:
    """A reader that answers from one store, and from another once `folder` is replaced."""

    def __init__(self, first: Path) -> None:
        self.folder = first

    def __call__(self, path: str) -> bytes:
        return folder_reader(self.folder)(path)


def _store(root: Path, name: str, files: dict[str, dict], block: dict | None = None) -> Path:
    folder = write_store(root / name, files, block)
    build_store(folder)
    return folder


def _issue(hass: HomeAssistant, key: str, entry: MockConfigEntry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"{key}_{subentry_id(entry)}")


async def _end_the_plan(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, entry: MockConfigEntry,
    swap: Swap, folder: Path,
) -> None:
    swap.folder = folder
    freezer.move_to(AFTER)
    await coordinator_of(entry).async_refresh_store()
    await hass.async_block_till_done()


async def test_a_plan_that_ends_is_followed_to_the_plan_that_took_over(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    open_ = _store(tmp_path, "open", {"p/promo/1.json": flat("0.25", name="Promo")})
    ended = _store(tmp_path, "ended", {
        "p/promo/1.json": flat("0.25", name="Promo", effective_to="2026-11-16",
                               replaced_by="p/standard"),
        "p/standard/1.json": flat("0.40", start="2026-11-16", name="Standard",
                                  replaces="p/promo"),
    })
    swap = Swap(open_)
    use_store(swap)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, PROMO)
    assert hass.states.get(PRICE).state == "0.25"  # type: ignore[union-attr]

    await _end_the_plan(hass, freezer, entry, swap, ended)

    assert hass.states.get(PRICE).state == "0.4"  # type: ignore[union-attr]
    data = coordinator_of(entry).fuel.data
    assert data["tariff"] == "standard" and data["name"] == "P Energy Standard"
    assert [(row["tariff"], row["switch_day"]) for row in data["past_plans"]] == [
        ("promo", "2026-11-16")
    ]
    assert _issue(hass, "plan_ended", entry) is None
    issue = _issue(hass, "plan_replaced", entry)
    assert issue is not None
    assert issue.translation_placeholders == {
        "old": "P Energy Promo", "new": "P Energy Standard", "date": "2026-11-16",
    }
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_plan_whose_successor_has_no_certain_area_is_left_ended(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    open_ = _store(tmp_path, "open", {"p/plan/1.json": tariff()})
    ended = _store(tmp_path, "ended", {
        "p/plan/1.json": tariff(effective_to="2026-11-16", replaced_by="p/next"),
        "p/next/1.json": tariff(name="Next", effective_from="2026-11-16", replaces="p/plan"),
    })
    swap = Swap(open_)
    use_store(swap)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    await _end_the_plan(hass, freezer, entry, swap, ended)

    assert coordinator_of(entry).fuel.data["tariff"] == "plan"
    assert _issue(hass, "plan_ended", entry) is not None
    assert _issue(hass, "plan_replaced", entry) is None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_the_region_of_the_area_followed_picks_the_area_of_the_plan_that_took_over(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    def split(**changes: Any) -> dict[str, Any]:
        doc = tariff(**changes)
        doc["areas"]["urban"]["subdivision"] = "IE-L"
        doc["areas"]["rural"]["subdivision"] = "IE-C"
        return doc

    block = {**country(), "regions": {"IE-C": {"name": "Connacht"}, "IE-L": {"name": "Leinster"}}}
    open_ = _store(tmp_path, "open", {"p/plan/1.json": split()}, block)
    ended = _store(tmp_path, "ended", {
        "p/plan/1.json": split(effective_to="2026-11-16", replaced_by="p/next"),
        "p/next/1.json": split(name="Next", effective_from="2026-11-16", replaces="p/plan"),
    }, block)
    swap = Swap(open_)
    use_store(swap)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    before = coordinator_of(entry).fuel.data["area"]

    await _end_the_plan(hass, freezer, entry, swap, ended)

    data = coordinator_of(entry).fuel.data
    assert (data["tariff"], data["area"]) == ("next", before)
    assert data["name"] == f"P Energy Next ({before.title()})"
    await hass.config_entries.async_unload(entry.entry_id)
