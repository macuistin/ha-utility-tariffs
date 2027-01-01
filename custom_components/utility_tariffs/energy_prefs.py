"""The Energy dashboard's settings. The code is `utility_ha_lib.energy_prefs`, which is the only
place that reads or writes them."""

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

__all__ = [
    "BATTERY", "ELECTRICITY", "GAS", "GRID", "SOLAR", "WATER",
    "EnergyPrefs", "energy_prefs", "is_kind",
]
