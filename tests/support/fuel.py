"""Follow a fuel on a test Home Assistant, and read what it made."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from homeassistant.config_entries import ConfigSubentry, ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.util import ulid as ulid_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.utility_tariffs.const import DOMAIN

NOON = "2026-11-14 12:00:00+00:00"
DATA = {
    "country": "IE",
    "provider": "p",
    "tariff": "plan",
    "area": "urban",
    "name": "P Energy Plan (Urban)",
}

GAS = {**DATA, "service": "gas", "tariff": "flat", "area": "all", "name": "Gas Flat",
       "entity_key": "gas/IE/p/flat/all"}
WATER = {**DATA, "service": "water", "tariff": "flat", "area": "all", "name": "Water Flat",
         "entity_key": "water/IE/p/flat/all"}


def _subentry(data: dict[str, str], options: dict[str, str] | None) -> ConfigSubentryData:
    """A followed fuel as the integration stores it: the plan and the options in one mapping."""
    unique = "/".join(data[k] for k in ("country", "provider", "tariff", "area"))
    service = data.get("service", "electricity")
    if service != "electricity":
        unique = f"{service}/{unique}"  # as the setup pages name a plan of another fuel
    return ConfigSubentryData(
        data={"entity_key": unique, **data, **(options or {})},
        subentry_type=service,
        title=data["name"],
        unique_id=unique,
    )


async def setup_fuel(
    hass: HomeAssistant, data: dict[str, str] = DATA, options: dict[str, str] | None = None,
    entry_id: str | None = None,
) -> MockConfigEntry:
    """Follow a fuel. The first one makes the entry, a later one is added to it."""
    await hass.config.async_set_time_zone("Europe/Dublin")
    subentry = _subentry(data, options)
    existing = hass.config_entries.async_entries(DOMAIN)
    if existing:
        entry = existing[0]
        hass.config_entries.async_add_subentry(entry, ConfigSubentry(
            data=MappingProxyType(subentry["data"]), subentry_type=subentry["subentry_type"],
            title=subentry["title"], unique_id=subentry["unique_id"],
        ))
        await hass.async_block_till_done()
        return entry
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DOMAIN, data={}, title="Utility Tariffs", version=2,
        subentries_data=[subentry], entry_id=entry_id or ulid_util.ulid_now(),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def options_of(entry: MockConfigEntry, service: str = "electricity") -> dict[str, Any]:
    """What was set on a fuel besides its plan: the meters, the bill dates and the windows."""
    plan = {"country", "provider", "tariff", "area", "manual", "name", "entity_key", "service"}
    sub = next(s for s in entry.subentries.values() if s.subentry_type == service)
    return {k: v for k, v in sub.data.items() if k not in plan and k != "store_key"}


def subentry_of(entry: MockConfigEntry, service: str = "electricity") -> ConfigSubentry:
    return next(s for s in entry.subentries.values() if s.subentry_type == service)


def subentry_id(entry: MockConfigEntry, service: str = "electricity") -> str:
    """The id of a fuel's subentry, which names its repair issues and its saved history."""
    return next(s.subentry_id for s in entry.subentries.values() if s.subentry_type == service)


def coordinator_of(entry: MockConfigEntry, service: str = "electricity") -> Any:
    """The coordinator of one fuel of the entry."""
    return next(c for c in entry.runtime_data.values() if c.service == service)


def state_of(hass: HomeAssistant, key: str) -> str:
    entity_id = f"sensor.electricity_tariff_{key}"
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state
