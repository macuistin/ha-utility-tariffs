"""The Energy dashboard's settings. The code is `utility_ha_lib.energy_prefs`, which is the only
place that reads or writes them. Saving fixed costs is added here until the library holds it."""

from homeassistant.core import HomeAssistant
from utility_ha_lib.energy_prefs import (
    BATTERY,
    ELECTRICITY,
    GAS,
    GRID,
    SOLAR,
    WATER,
    EnergyPrefs,
    energy_prefs,
    is_kind,
)


class FixedCostPrefs(EnergyPrefs):
    """The settings, with the fixed costs of Home Assistant 2027.1 open to change."""

    @property
    def takes_fixed_costs(self) -> bool:
        return self._tagged

    async def save_fixed_costs(self, costs: list[dict[str, object]]) -> None:
        await self._save("fixed_costs", costs)


async def fixed_cost_prefs(hass: HomeAssistant) -> FixedCostPrefs:
    # Imported here so the tariff sensors work in a home without the energy integration.
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

    return FixedCostPrefs(await async_get_manager(hass))


__all__ = [
    "BATTERY", "ELECTRICITY", "GAS", "GRID", "SOLAR", "WATER",
    "EnergyPrefs", "FixedCostPrefs", "energy_prefs", "fixed_cost_prefs", "is_kind",
]
