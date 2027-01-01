"""The energy sensors of a home, grouped by the Home Assistant device each belongs to.

A smart plug often has several energy sensors that count the same energy: in total, today and this
month. A person thinks of the plug, so the list to choose from has one row for each device, and
says which of its sensors to count. The choice is worked out from the sensor's name and reading, so
it is only a suggestion, and the page shows it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.helpers import area_registry, device_registry, entity_registry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

KWH_PER_UNIT = {"kWh": 1.0, "Wh": 0.001, "MWh": 1000.0}
# Words of a sensor that starts again from zero, so it misses what a running total holds.
_PERIODS = frozenset(
    "today yesterday daily day hourly hour weekly week monthly month quarterly quarter yearly year "
    "annual session cycle last previous".split()
)
# Words of a sensor that counts energy given, not used.
_GIVEN = frozenset(
    "return returned export exported produced production generated generation".split()
)
# A sensor with no other word than these counts all the device used.
_TOTALS = frozenset(
    "energy total consumption consumed usage used lifetime electricity active import imported sum "
    "kwh".split()
)


@dataclass(frozen=True)
class Group:
    """One device of the home. A sensor with no device stands on its own, under its own id."""

    id: str
    name: str
    area: str


@dataclass(frozen=True)
class Reading:
    """One energy sensor, as its device's own page would name it."""

    id: str
    short: str  # its name without the device's
    kwh: float
    resets: bool


class Grouping:
    """Finds the device, the area and the short name of a sensor."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._sensors = entity_registry.async_get(hass)
        self._devices = device_registry.async_get(hass)
        self._areas = area_registry.async_get(hass)

    def of(self, sensor: str) -> Group:
        entry = self._sensors.async_get(sensor)
        device = self._devices.async_get(entry.device_id) if entry and entry.device_id else None
        if device is None:
            return Group(sensor, self.name(sensor), self._area(entry.area_id if entry else None))
        name = device.name_by_user or device.name or self.name(sensor)
        return Group(device.id, name, self._area(device.area_id))

    def _area(self, area_id: str | None) -> str:
        area = self._areas.async_get_area(area_id) if area_id else None
        return "" if area is None else area.name

    def name(self, sensor: str) -> str:
        """The name Home Assistant shows for a sensor, or its id when it has none now."""
        state = self._hass.states.get(sensor)
        return sensor if state is None else state.name

    def platform(self, sensor: str) -> str | None:
        entry = self._sensors.async_get(sensor)
        return None if entry is None else entry.platform

    def reading(self, sensor: str) -> Reading:
        state = self._hass.states.get(sensor)
        attributes = {} if state is None else state.attributes
        return Reading(
            sensor, self._short(sensor), _kwh(state.state if state else "", attributes.get(
                "unit_of_measurement", "kWh")), attributes.get("last_reset") is not None,
        )

    def _short(self, sensor: str) -> str:
        entry = self._sensors.async_get(sensor)
        full = self.name(sensor)
        if entry is None or entry.device_id is None:
            return full
        own = entry.name or entry.original_name or full
        device = self.of(sensor).name
        if own.casefold().startswith(device.casefold()):
            own = own[len(device):].strip(" -_:.") or own
        return own[:1].upper() + own[1:]


def _kwh(value: str, unit: str) -> float:
    try:
        return float(value) * KWH_PER_UNIT.get(unit, 1.0)
    except ValueError:  # unavailable or unknown
        return 0.0


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.casefold()))


def suggested(device: str, readings: Sequence[Reading]) -> list[str]:
    """The sensors that together count all a device used, each kWh once, as far as can be told."""
    left = [
        reading for reading in readings
        if not reading.resets and not _hints(device, reading) & (_PERIODS | _GIVEN)
    ] or list(readings)
    plain = [reading for reading in left if _words(reading.short) <= _TOTALS]
    if not plain and _numbered(left):
        return [reading.id for reading in left]
    return [max(plain or left, key=lambda reading: reading.kwh).id]


def _hints(device: str, reading: Reading) -> set[str]:
    """The words that say what a sensor counts. Its device's name says nothing about that."""
    return _words(reading.short) | (_words(reading.id.partition(".")[2]) - _words(device))


def _numbered(readings: Sequence[Reading]) -> bool:
    """Whether the sensors are the sockets or channels of one device: alike but for a number."""
    alike = {re.sub(r"\d+|\b[a-z]\b", "#", reading.short.casefold()) for reading in readings}
    return len(readings) > 1 and len(alike) == 1


def inside_of(sensor: str, inside: dict[str, str | None]) -> Iterable[str]:
    """Each sensor that holds *sensor*, from the nearest outwards."""
    seen, outer = {sensor}, inside.get(sensor)
    while outer is not None and outer not in seen:
        yield outer
        seen.add(outer)
        outer = inside.get(outer)
