"""The devices to cost, with this integration's own settings and grid costs.

The code is `utility_ha_lib.prefs`. What is said here is the domain it keeps its settings under,
and which statistics hold what the followed plan costs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from utility_ha_lib import prefs
from utility_ha_lib.prefs import CostsTaken, Device, GridCosts, UnknownDevice

from .const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY, DOMAIN, METER_TARGETS
from .cost_statistics import statistic_id

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator


class DeviceList(prefs.DeviceList):
    """Reads and changes the list of devices."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(hass, DOMAIN)

    async def costs(self, coordinator: TariffCoordinator) -> dict[str, Any] | None:
        """Whether the Energy dashboard's grid costs are this plan's, and what they are if not."""
        return await self.grid_costs(grid_of(coordinator))

    async def use_our_costs(self, coordinator: TariffCoordinator, *, replace: bool) -> None:
        """Have the Energy dashboard read this plan's cost and compensation statistics."""
        await self.use_grid_costs(grid_of(coordinator), replace=replace)


def grid_of(coordinator: TariffCoordinator) -> GridCosts | None:
    """The meters and statistics of the followed plan, or None without an import meter."""
    meter = coordinator.fuel.options.get(CONF_IMPORT_ENERGY)
    if not meter or coordinator.cost_stats is None:
        return None
    key = coordinator.fuel.store_key
    return GridCosts(
        meter, coordinator.fuel.options.get(CONF_EXPORT_ENERGY),
        statistic_id(key, "import"), statistic_id(key, "export"),
    )


def meters_of(coordinator: TariffCoordinator) -> list[str]:
    """The home's own meters, which are no device."""
    options = coordinator.fuel.options
    return [options[option] for option in METER_TARGETS if options.get(option)]


__all__ = [
    "CostsTaken", "Device", "DeviceList", "GridCosts", "UnknownDevice", "grid_of", "meters_of",
]
