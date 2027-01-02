"""Reads and writes the Energy dashboard's settings, in the form this Home Assistant keeps them.

Home Assistant 2027.1 keeps every source in `sources` and every device in `devices`, each with the
`resource` it is for. Before that they were in `energy_sources`, and in one `device_consumption`
list for each resource. Home Assistant translates the old names for a browser, but not for an
integration: an update with an old name is dropped without an error. So no other file here names
them.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from homeassistant.components.energy.data import EnergyManager
    from homeassistant.core import HomeAssistant

GRID, SOLAR, BATTERY, GAS, WATER = "grid", "solar", "battery", "gas", "water"
ELECTRICITY = "electricity"
# What 2027.1 calls each kind of source: the resource, and the part it plays.
_ROLES = {
    GRID: (ELECTRICITY, "meter"),
    SOLAR: (ELECTRICITY, "production"),
    BATTERY: (ELECTRICITY, "storage"),
    GAS: (GAS, "meter"),
    WATER: (WATER, "meter"),
}
_OLD_DEVICES = {ELECTRICITY: "device_consumption", WATER: "device_consumption_water"}


def is_kind(source: Mapping[str, Any], kind: str) -> bool:
    """Whether a source is the grid, solar panels, a battery, gas or water, in either form."""
    if "resource" in source:
        return (source["resource"], source["type"]) == _ROLES[kind]
    return source.get("type") == kind


class EnergyPrefs:
    """The Energy dashboard's sources and devices. Every row given out is a copy."""

    def __init__(self, manager: EnergyManager) -> None:
        self._manager = manager

    @property
    def _saved(self) -> Mapping[str, Any]:
        return cast(Mapping[str, Any], self._manager.data or {})

    @property
    def _tagged(self) -> bool:
        """Whether rows say what resource they are for. Nothing is saved in a new home, so the
        form is read from the empty settings when there are none."""
        return "sources" in (self._saved or self._manager.default_preferences())

    def sources(self) -> list[dict[str, Any]]:
        key = "sources" if self._tagged else "energy_sources"
        return [dict(source) for source in self._saved.get(key, [])]

    async def save_sources(self, sources: Sequence[dict[str, Any]]) -> None:
        await self._save("sources" if self._tagged else "energy_sources", sources)

    def devices(self, resource: str = ELECTRICITY) -> list[dict[str, Any]]:
        if self._tagged:
            rows = self._saved.get("devices", [])
            return [dict(row) for row in rows if row["resource"] == resource]
        return [dict(row) for row in self._saved.get(_OLD_DEVICES[resource], [])]

    async def save_devices(self, rows: Sequence[dict[str, Any]]) -> None:
        """Keep *rows* as the devices that use electricity. Those of water, gas and heat stay."""
        if not self._tagged:
            await self._save(_OLD_DEVICES[ELECTRICITY], rows)
            return
        others = [row for row in self._saved.get("devices", []) if row["resource"] != ELECTRICITY]
        await self._save("devices", [*({**row, "resource": ELECTRICITY} for row in rows), *others])

    def fixed_costs(self) -> list[dict[str, Any]]:
        """The costs charged once a day, month or year. None before 2027.1."""
        return [dict(cost) for cost in self._saved.get("fixed_costs", [])]

    def listen(self, listener: Callable[[], Awaitable[None]]) -> None:
        """Call *listener* each time the settings are saved, until Home Assistant stops."""
        self._manager.async_listen_updates(listener)

    async def _save(self, key: str, rows: Sequence[dict[str, Any]]) -> None:
        await self._manager.async_update(cast(Any, {key: list(rows)}))


async def energy_prefs(hass: HomeAssistant) -> EnergyPrefs:
    """The Energy dashboard's settings."""
    # Imported here so the tariff sensors work in a home without the energy integration.
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

    return EnergyPrefs(await async_get_manager(hass))


class FixedCostPrefs(EnergyPrefs):
    """The settings, with the fixed costs of Home Assistant 2027.1 open to change."""

    @property
    def takes_fixed_costs(self) -> bool:
        return self._tagged

    async def save_fixed_costs(self, costs: list[dict[str, object]]) -> None:
        await self._save("fixed_costs", costs)


async def fixed_cost_prefs(hass: HomeAssistant) -> FixedCostPrefs:
    """The settings, with the fixed costs open to change.

    Args:
        hass: the running Home Assistant.
    """
    # Imported here so the tariff sensors work in a home without the energy integration.
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

    return FixedCostPrefs(await async_get_manager(hass))
