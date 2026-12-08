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
    from collections.abc import Mapping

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
