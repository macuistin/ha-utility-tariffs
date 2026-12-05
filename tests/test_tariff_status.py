"""The tariff status: current, ending, ended or withdrawn, worked out from the store's data."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry
from utility_tariffs_lib.tariffstore import AsyncMemoryCache, AsyncStore, folder_reader

from custom_components.utility_tariffs import coordinator
from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.helper.store_access import TariffStoreAccess
from tests.helpers import async_reader
from tests.support.building import build_store
from tests.support.fixtures import flat, tariff, write_store
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel, subentry_id

STATUS = "sensor.electricity_tariff_tariff_status"


class Swap:
    """A reader that answers from one store, and from another once `now` is replaced."""

    def __init__(self, first: Path) -> None:
        self.folder = first

    def __call__(self, path: str) -> bytes:
        return folder_reader(self.folder)(path)


def _store(root: Path, name: str, files: dict[str, dict]) -> Path:
    folder = write_store(root / name, files)
    build_store(folder)
    return folder


def _issue(hass: HomeAssistant, key: str, entry: MockConfigEntry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"{key}_{subentry_id(entry)}")


async def test_a_plan_on_offer_is_current(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    state = hass.states.get(STATUS)
    assert state is not None and state.state == "current"
    assert state.attributes["needs_attention"] is False
    assert state.attributes["valid_to"] is None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_plan_with_an_end_date_close_and_nothing_after_it_is_ending(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    ending = _store(tmp_path, "ending", {"p/plan/1.json": tariff(effective_to="2026-11-20")})
    use_store(folder_reader(ending))
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    state = hass.states.get(STATUS)
    assert state is not None and state.state == "ending"
    assert state.attributes["valid_to"] == "2026-11-20"
    assert state.attributes["needs_attention"] is False
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_plan_whose_prices_have_ended_is_marked_and_a_repair_is_raised(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    ended = _store(tmp_path, "ended", {"p/plan/1.json": tariff(effective_to="2026-11-16")})
    swap = Swap(use_store())
    use_store(swap)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    assert hass.states.get(STATUS).state == "current"  # type: ignore[union-attr]

    swap.folder = ended
    freezer.move_to("2026-11-17 12:00:00+00:00")
    await coordinator_of(entry).async_refresh_store()
    await hass.async_block_till_done()

    state = hass.states.get(STATUS)
    assert state is not None and state.state == "ended"
    assert state.attributes["needs_attention"] is True
    assert hass.states.get("sensor.electricity_tariff_import_price").state == "0.3"  # type: ignore[union-attr]
    issue = _issue(hass, "plan_ended", entry)
    assert issue is not None
    assert issue.translation_placeholders == {"tariff": DATA["name"]}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_plan_the_store_no_longer_lists_is_withdrawn_and_the_repair_clears_when_it_returns(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    kept = use_store()
    gone = _store(tmp_path, "gone", {"p/flat/1.json": flat()})
    swap = Swap(kept)
    use_store(swap)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    swap.folder = gone
    await coordinator_of(entry).async_refresh_store()
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == "withdrawn"  # type: ignore[union-attr]
    assert _issue(hass, "plan_withdrawn", entry) is not None
    assert _issue(hass, "plan_ended", entry) is None

    swap.folder = kept
    await coordinator_of(entry).async_refresh_store()
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == "current"  # type: ignore[union-attr]
    assert _issue(hass, "plan_withdrawn", entry) is None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_store_that_cannot_be_reached_does_not_call_the_plan_gone(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    from tests.test_cache_options import CountingReader

    reader = CountingReader(use_store())
    use_store(reader)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    reader.down = True
    await coordinator_of(entry).async_refresh_store(clear=False)
    await hass.async_block_till_done()

    assert hass.states.get(STATUS).state == "current"  # type: ignore[union-attr]
    assert _issue(hass, "plan_ended", entry) is None
    assert _issue(hass, "plan_withdrawn", entry) is None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_plan_that_has_ended_at_start_leaves_the_entry_loaded_and_says_why(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path],
    tmp_path: Path,
) -> None:
    ended = _store(tmp_path, "ended", {"p/plan/1.json": tariff(effective_to="2026-11-10")})
    use_store(folder_reader(ended))
    freezer.move_to(NOON)
    await hass.config.async_set_time_zone("Europe/Dublin")
    entry = MockConfigEntry(domain=DOMAIN, unique_id="IE/p/plan/urban", data=DATA, title=DATA["name"])
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED
    assert _issue(hass, "plan_ended", entry) is not None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_fuel_whose_plan_has_ended_does_not_stop_the_other_fuel_loading(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    accesses = {}
    for service, effective_to in (("electricity", "2026-11-10"), ("gas", None)):
        extra = {"service": "gas"} if service == "gas" else {}
        files = {"p/flat/1.json": flat("0.07", effective_to=effective_to, **extra)}
        folder = _store(tmp_path, service, files)
        store = AsyncStore(async_reader(folder_reader(folder)), AsyncMemoryCache())
        accesses[service] = TariffStoreAccess(hass, store)
    monkeypatch.setattr(coordinator, "store_access", lambda _hass, service="electricity": accesses[service])
    freezer.move_to(NOON)
    entry = await setup_fuel(hass, {**DATA, "tariff": "flat", "area": "all", "entity_key": "IE/p/flat/all"})
    await setup_fuel(hass, {**DATA, "service": "gas", "tariff": "flat", "area": "all",
                        "entity_key": "gas/IE/p/flat/all"})

    assert entry.state is ConfigEntryState.LOADED
    assert _issue(hass, "plan_ended", entry) is not None
    assert [c.service for c in entry.runtime_data.values()] == ["gas"]
    await hass.config_entries.async_unload(entry.entry_id)
