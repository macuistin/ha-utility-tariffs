"""What is shown with each device. The code is `utility_ha_lib.looks`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from utility_ha_lib import looks
from utility_ha_lib.looks import AWAKE, CarParts, Look, Looks

from .device_prefs import DeviceList

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def pictured(hass: HomeAssistant) -> list[dict[str, Any]]:
    """The devices drawn in the picture of the home, with the part of it each one is."""
    return await looks.pictured(hass, DeviceList(hass))


__all__ = ["AWAKE", "CarParts", "Look", "Looks", "pictured"]
