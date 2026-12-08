"""Check the energy meters chosen in Configure before they are saved."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from utility_tariffs_lib.tariff import SlotDay

LAG_DAYS = 7  # the whole days looked at
LAG_MIN_DAYS = 3  # days that must hold both meters before anything is said
LAG_MIN_KWH = 10.0  # imported over those days, below which the figures say too little
LAG_SHARE = 0.9  # the home counting less than this share of the import is too little

# Each of these counts something different, so no two may be the same sensor.
_ROLES = (
    CONF_IMPORT_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_CHARGE_ENERGY,
)


def reused_meter(chosen: Mapping[str, object]) -> str | None:
    """The first sensor chosen for two meters, or None when every meter has its own.

    A whole home meter set to the import sensor is the usual slip. The savings then think the
    home used only what it imported, so solar shows as a cost.
    """
    seen: set[object] = set()
    for role in _ROLES:
        entity = chosen.get(role)
        if not entity:
            continue
        if entity in seen:
            return str(entity)
        seen.add(entity)
    return None


def home_meter_lags(days: Sequence[SlotDay]) -> bool:
    """Whether the whole home meter counted clearly less than the import meter.

    The home uses at least what it imports, so a home meter that counts less is not the whole
    home. Only whole days that hold both meters count, and the check stays quiet until there are
    enough of them. The caller leaves out a home with a battery charge meter, because charging
    from the grid is imported but is not use by the home.
    """
    both = [d for d in days if d.total("house") > 0 and d.total("import") > 0]
    imported = sum(d.total("import") for d in both)
    if len(both) < LAG_MIN_DAYS or imported < LAG_MIN_KWH:
        return False
    return sum(d.total("house") for d in both) < LAG_SHARE * imported
