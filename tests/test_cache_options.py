"""Reading the tariff store again, or deleting the saved files, from the options."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from tests.options_support import configure, fill_page, open_menu
from tests.support.fixtures import CountingReader
from tests.support.fuel import NOON, coordinator_of, options_of, setup_fuel


async def _finish(hass: HomeAssistant, entry_id: str) -> None:
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry_id)


async def _save(hass: HomeAssistant, entry_id: str, **actions: bool) -> dict:
    return await configure(hass, entry_id, store=actions)


async def test_refresh_reads_the_store_index_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    reader = CountingReader(use_store())
    use_store(reader)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    before = reader.count("index.json")

    result = await _save(hass, entry.entry_id, refresh_now=True)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert reader.count("index.json") > before
    assert "refresh_now" not in result["data"]
    await _finish(hass, entry.entry_id)


async def test_clear_deletes_the_saved_files_and_reads_them_again(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    reader = CountingReader(use_store())
    use_store(reader)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    before = reader.count("1.json")

    result = await _save(hass, entry.entry_id, clear_cache=True)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert reader.count("1.json") > before  # the plan's file came from the store, not the cache
    assert "clear_cache" not in result["data"]
    await _finish(hass, entry.entry_id)


async def test_nothing_is_read_again_when_neither_is_asked(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    reader = CountingReader(use_store())
    use_store(reader)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    before = len(reader.reads)

    menu = await open_menu(hass, entry.entry_id)
    menu = await fill_page(hass, menu["flow_id"], "store", {})

    assert menu["description_placeholders"]["saved"] == ""  # nothing was saved
    assert len(reader.reads) == before
    await _finish(hass, entry.entry_id)


async def test_clear_is_refused_while_the_store_is_unreachable(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    reader = CountingReader(use_store())
    use_store(reader)
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)
    reader.down = True
    await coordinator_of(entry).async_refresh_store()
    assert coordinator_of(entry).access.offline

    menu = await open_menu(hass, entry.entry_id)
    await hass.config_entries.options.async_configure(menu["flow_id"], {"next_step_id": "store"})
    result = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"clear_cache": True}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "store"
    assert result["errors"] == {"base": "clear_while_offline"}
    assert hass.states.get("sensor.electricity_tariff_import_price").state == "0.3"
    await _finish(hass, entry.entry_id)


async def test_the_corrections_choice_is_saved_in_the_options(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, use_store: Callable[..., Path]
) -> None:
    freezer.move_to(NOON)
    entry = await setup_fuel(hass)

    result = await configure(hass, entry.entry_id, store={"corrections": "ask"})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert options_of(entry)["corrections"] == "ask"
    await _finish(hass, entry.entry_id)
