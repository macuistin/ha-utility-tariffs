"""The saved energy history when the plan's time zone changes and changes back."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from utility_tariffs_lib.tariff import SlotEnergy
from utility_tariffs_lib.tariff.defaults import SLOT_RETENTION_DAYS

from custom_components.utility_tariffs.energy_store import EnergyStore, storage_key

DUBLIN = ZoneInfo("Europe/Dublin")
ROME = ZoneInfo("Europe/Rome")
NOW = datetime(2026, 12, 10, 12, tzinfo=DUBLIN)
EARLIER = NOW - timedelta(days=3)


async def _loaded(hass: HomeAssistant, zone: ZoneInfo) -> EnergyStore:
    store = EnergyStore(hass, "plan", zone)
    await store.async_load()
    return store


async def _import(store: EnergyStore, kwh: float, start: datetime) -> None:
    store.record(SlotEnergy({"import": kwh}), start, start + timedelta(minutes=10))
    await store.async_save()


def _imported(store: EnergyStore, moment: datetime) -> float:
    day = store.history.get(moment.date())
    return 0.0 if day is None else day.total("import")


async def test_a_change_of_time_zone_and_back_keeps_the_history(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    first = await _loaded(hass, DUBLIN)
    await _import(first, 2.0, EARLIER)
    first.backfilled = {EARLIER.date(): {3}}
    await first.async_save()

    away = await _loaded(hass, ROME)
    assert _imported(away, EARLIER) == 0.0
    await _import(away, 0.5, NOW)

    back = await _loaded(hass, DUBLIN)

    assert _imported(back, EARLIER) == 2.0
    assert back.backfilled == {EARLIER.date(): {3}}


async def test_a_day_of_the_zone_in_use_wins_over_one_set_aside(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    first = await _loaded(hass, DUBLIN)
    await _import(first, 2.0, EARLIER)
    away = await _loaded(hass, ROME)
    await _import(away, 0.5, EARLIER)

    assert _imported(await _loaded(hass, ROME), EARLIER) == 0.5
    assert _imported(await _loaded(hass, DUBLIN), EARLIER) == 2.0


async def test_a_day_set_aside_past_the_retention_is_dropped(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    freezer.move_to(NOW)
    first = await _loaded(hass, DUBLIN)
    await _import(first, 2.0, EARLIER)
    freezer.move_to(NOW + timedelta(days=SLOT_RETENTION_DAYS))

    away = await _loaded(hass, ROME)
    await away.async_save()

    assert "other_zone_days" not in hass_storage[storage_key("plan")]["data"]


async def test_a_day_that_is_not_one_is_dropped(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    hass_storage[storage_key("plan")] = {
        "version": 1,
        "data": {"version": 1, "days": ["nonsense", {"date": "no", "start": 1}]},
    }

    store = await _loaded(hass, DUBLIN)
    await store.async_save()

    assert hass_storage[storage_key("plan")]["data"] == {
        "version": 1, "days": [], "backfilled": {},
    }
