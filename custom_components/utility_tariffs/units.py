"""How a tariff's unit is shown, and the icon a custom utility has until one is chosen."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from homeassistant.util.unit_conversion import VolumeConverter
from utility_tariffs_lib.tariffstore.units import gas_volume_to_kwh, quantity_to_standard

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
# Energy units converted by the tariff library.
_JOULES = ("MJ", "GJ")
# Volumes the library does not name, converted by Home Assistant to the price's unit.
_OTHER_VOLUMES = ("ft\u00b3", "CCF", "gal")
# What a gas meter that counts volume may be in.
GAS_VOLUME_UNITS = ("m\u00b3", "ft\u00b3", "CCF")


def meter_factor(
    unit: str, measured: str | None, kwh_per_m3: float | None = None
) -> float | None:
    """What one of a sensor's *measured* unit is in the tariff's *unit*, or None when it is not
    a measure of it. A count takes any sensor. A volume of gas is energy only with *kwh_per_m3*."""
    if unit == "unit":
        return 1.0
    if unit == "kWh":
        if kwh_per_m3 and measured in GAS_VOLUME_UNITS:
            cubic_metres = VolumeConverter.convert(1.0, measured, "m\u00b3")
            return float(gas_volume_to_kwh(Decimal(str(cubic_metres)), Decimal(str(kwh_per_m3))))
        if measured in _JOULES:
            return float(quantity_to_standard(Decimal(1), measured, "energy"))
        return _ENERGY.get(str(measured))
    if unit in ("m3", "l") and measured in _OTHER_VOLUMES:
        return float(VolumeConverter.convert(1.0, measured, shown_unit(unit)))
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
    """The unit of a charge made each day, as the Energy dashboard's fixed costs need it."""
    return f"{definition.currency}/day"
