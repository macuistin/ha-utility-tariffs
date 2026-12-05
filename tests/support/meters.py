"""The user's meters on a test Home Assistant: set a reading, pass a minute, book energy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from utility_tariffs_lib.tariff import SlotEnergy

from custom_components.utility_tariffs.const import CONF_HOUSE_ENERGY, CONF_IMPORT_ENERGY
from tests.support.fuel import DATA, NOON, coordinator_of, setup_fuel

METER = "sensor.meter_in"
HOUSE = "sensor.house_energy"


def set_meter(hass: HomeAssistant, entity_id: str, value: float, unit: str = "kWh") -> None:
    hass.states.async_set(entity_id, str(value), {"unit_of_measurement": unit})


async def pass_minute(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def import_meter_setup(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, plan: str = "plan"
) -> tuple[MockConfigEntry, Any]:
    """A fuel with an import meter at noon, and the accountant that books it."""
    freezer.move_to(NOON)
    set_meter(hass, METER, 100)
    data = DATA if plan == "plan" else {**DATA, "tariff": "flat", "area": "all"}
    entry = await setup_fuel(hass, data, options={CONF_IMPORT_ENERGY: METER})
    return entry, _accountant(entry)


async def house_meter_setup(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> tuple[MockConfigEntry, Any]:
    """A fuel with an import and a house meter at noon, and the accountant that books them."""
    freezer.move_to(NOON)
    set_meter(hass, METER, 100.0)
    set_meter(hass, HOUSE, 50.0)
    options = {CONF_IMPORT_ENERGY: METER, CONF_HOUSE_ENERGY: HOUSE}
    entry = await setup_fuel(hass, options=options)
    return entry, _accountant(entry)


def _accountant(entry: MockConfigEntry) -> Any:
    accountant = coordinator_of(entry).accountant
    assert accountant is not None
    return accountant


def at_hour(hour: int, day: int = 14) -> datetime:
    """The start of an hour of a day of November 2026."""
    return datetime(2026, 11, day, hour, tzinfo=timezone.utc)


def book_import(accountant: Any, kwh: float, hour: int, day: int = 14) -> None:
    """Book imported energy in the first half of an hour of a day of November 2026."""
    start = at_hour(hour, day)
    accountant.store.record(SlotEnergy(flows={"import": kwh}), start, start.replace(minute=30))


def book_energy(accountant: Any, day: int, hour: int, **energy: dict[str, float]) -> None:
    """Book any flows and loads in the first half of an hour of a day of November 2026."""
    start = at_hour(hour, day)
    accountant.store.record(SlotEnergy(**energy), start, start + timedelta(minutes=30))
