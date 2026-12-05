"""How a tariff's unit is shown, and the icon a custom utility has until one is chosen."""

from __future__ import annotations

from typing import TYPE_CHECKING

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


def shown_unit(unit: str) -> str:
    return _SHOWN.get(unit, unit)


def price_unit(definition: TariffDefinition) -> str:
    """The unit of a price: the tariff's currency for one of its units."""
    return f"{definition.currency}/{shown_unit(definition.unit)}"
