"""How a tariff's unit is shown, and the icon a custom utility has until one is chosen."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from utility_tariffs_lib.tariffstore.units import quantity_to_standard

if TYPE_CHECKING:
    from utility_tariffs_lib.tariff import TariffDefinition

_SHOWN = {"m3": "m\u00b3", "l": "L"}  # as Home Assistant writes them
UNIT_ICONS = {
    "kWh": "mdi:heat-wave",
    "m3": "mdi:water",
    "l": "mdi:barrel",
    "kg": "mdi:weight-kilogram",
    "unit": "mdi:counter",
}


# The largest rise a meter may show in an hour when none is set, in the unit it counts.
MAX_RISE_PER_HOUR = {"kWh": 100.0, "m3": 100.0, "l": 10000.0, "kg": 1000.0, "unit": 1000.0}
# The unit the long-term statistics are asked for in, by Home Assistant's name for its kind.
STATISTIC_UNITS: dict[str, dict[str, str]] = {
    "kWh": {"energy": "kWh"},
    "m3": {"volume": "m\u00b3"},
    "l": {"volume": "L"},
    "kg": {"mass": "kg"},
    "unit": {},  # a count is read as the meter gives it
}
# What a sensor may be in for each unit: Home Assistant's name, then the tariff library's.
_SENSOR_UNITS = {
    "m3": ("water", {"m\u00b3": "m3", "L": "l"}),
    "l": ("liquid_fuel", {"L": "l", "m\u00b3": "m3"}),
    "kg": ("mass", {"kg": "kg", "g": "g", "t": "t"}),
}
_ENERGY = {"kWh": 1.0, "Wh": 0.001, "MWh": 1000.0}


def meter_factor(unit: str, measured: str | None) -> float | None:
    """What one of a sensor's *measured* unit is in the tariff's *unit*, or None when it is not
    a measure of it. A count takes any sensor."""
    if unit == "unit":
        return 1.0
    if unit == "kWh":
        return _ENERGY.get(str(measured))
    kind, names = _SENSOR_UNITS[unit]
    if measured not in names:
        return None
    return float(quantity_to_standard(Decimal(1), names[measured], kind))


def shown_unit(unit: str) -> str:
    return _SHOWN.get(unit, unit)


def price_unit(definition: TariffDefinition) -> str:
    """The unit of a price: the tariff's currency for one of its units."""
    return f"{definition.currency}/{shown_unit(definition.unit)}"


def daily_unit(definition: TariffDefinition) -> str:
    """The unit of a charge made each day: the tariff's currency a day."""
    return f"{definition.currency}/d"
