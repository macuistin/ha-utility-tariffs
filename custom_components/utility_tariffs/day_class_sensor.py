"""The class of today and of tomorrow, for a plan whose prices depend on one.

A plan can price a day by a class the supplier announces, such as a colour or a critical-peak day.
The sensor shows the class, or `standard` for a day with none of the plan's classes. It is unknown
before the day is announced. It exists only for a plan with such classes.
"""

from __future__ import annotations

from typing import Literal

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .coordinator import TariffCoordinator
from .day_classes import BASE_CLASS
from .entity import TariffEntity

type Day = Literal["today", "tomorrow"]
DAYS: tuple[Day, ...] = ("today", "tomorrow")


class DayClassSensor(TariffEntity, SensorEntity):
    """The class of one day: the class name, `standard`, or unknown when not announced yet."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: TariffCoordinator, day: Day) -> None:
        super().__init__(coordinator, f"day_class_{day}")
        self._day: Day = day
        self._attr_translation_key = f"day_class_{day}"
        classes = coordinator.data.day_classes
        self._attr_options = [BASE_CLASS, *(classes.classes if classes else ())]

    @property
    def native_value(self) -> str | None:
        classes = self.coordinator.data.day_classes
        if classes is None:
            return None
        return classes.today if self._day == "today" else classes.tomorrow


def day_class_sensors(coordinator: TariffCoordinator) -> list[DayClassSensor]:
    """Today's and tomorrow's sensors for a plan with day classes, else none."""
    if coordinator.data.day_classes is None:
        return []
    return [DayClassSensor(coordinator, day) for day in DAYS]
