"""Find energy sensors a household may want to choose as a meter, by what their names say."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorDeviceClass

from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
)
from .meter import KWH_PER_UNIT

if TYPE_CHECKING:
    from collections.abc import Container

    from homeassistant.core import HomeAssistant

MAX_CANDIDATES = 3
# What a name says, and what rules it out, for each meter an install may not have set.
_NAMES = {
    CONF_EXPORT_ENERGY: (r"export|feed.?in|to.?grid|sold", r"import|from.?grid|battery"),
    CONF_HOUSE_ENERGY: (r"house|home|load|consumption", r"grid|battery|solar|pv|export|import"),
    CONF_BATTERY_DISCHARGE_ENERGY: (r"discharg|battery.*(out|used)", r"charge_in"),
    CONF_BATTERY_CHARGE_ENERGY: (r"(?<!dis)charg", r"discharg"),
}


def candidates(hass: HomeAssistant, option: str, taken: Container[str] = ()) -> list[str]:
    """Up to a few energy sensors whose names fit the meter *option*, never one in *taken*."""
    wanted, unwanted = (re.compile(pattern) for pattern in _NAMES[option])
    found = []
    for state in hass.states.async_all("sensor"):
        if state.entity_id in taken:
            continue
        if state.attributes.get("device_class") != SensorDeviceClass.ENERGY:
            continue
        if state.attributes.get("unit_of_measurement") not in KWH_PER_UNIT:
            continue
        name = f"{state.entity_id} {state.attributes.get('friendly_name', '')}".lower()
        if wanted.search(name) and not unwanted.search(name):
            found.append(state.entity_id)
    return sorted(found)[:MAX_CANDIDATES]
