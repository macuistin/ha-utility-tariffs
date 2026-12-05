"""The meter use booked since the last queued save is written when Home Assistant stops."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CoreState, HomeAssistant

from custom_components.utility_tariffs.const import DOMAIN
from custom_components.utility_tariffs.energy_store import storage_key
from tests.support.fuel import subentry_id
from tests.support.meters import METER, import_meter_setup, pass_minute, set_meter


def _imported(hass_storage: dict[str, Any], key: str) -> float:
    """The imported energy in the saved history, in kWh."""
    days = hass_storage[key]["data"]["days"]
    return sum(sum(day["flows_wh"]["import"]) for day in days) / 1000


async def _stop(hass: HomeAssistant) -> None:
    """Tell the integration Home Assistant is stopping. No config entry is unloaded."""
    hass.set_state(CoreState.stopping)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    hass.set_state(CoreState.final_write)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
    await hass.async_block_till_done()


async def test_use_booked_since_the_last_save_is_kept_when_home_assistant_stops(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    hass_storage: dict[str, Any],
) -> None:
    entry, _ = await import_meter_setup(hass, freezer)
    key = storage_key(subentry_id(entry))
    for reading in (101.0, 102.0, 103.0):  # all in the half hour from noon
        set_meter(hass, METER, reading)
        await pass_minute(hass, freezer)
    assert _imported(hass_storage, key) == pytest.approx(1.0)  # only the first was queued

    await _stop(hass)

    assert _imported(hass_storage, key) == pytest.approx(3.0)
    hass.set_state(CoreState.running)


async def test_an_unloaded_plan_does_not_write_again_when_home_assistant_stops(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    use_store: Callable[..., Path],
    hass_storage: dict[str, Any],
) -> None:
    entry, _ = await import_meter_setup(hass, freezer)
    key = storage_key(subentry_id(entry))
    set_meter(hass, METER, 101.0)
    await pass_minute(hass, freezer)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(DOMAIN) == []

    await _stop(hass)

    assert key not in hass_storage
    hass.set_state(CoreState.running)
