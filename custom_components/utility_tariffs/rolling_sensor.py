"""Cost and saving over the last day, 30 days and 365 days."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .coordinator import TariffCoordinator
from .entity import TariffEntity
from .priced import cost_window_now, saving_window_now
from .rolling import ON_BY_DEFAULT, WINDOW_DAYS, WindowFigure

KEYS = {1: "today", 30: "30_days", 365: "365_days"}


class _WindowSensor(TariffEntity, SensorEntity):
    """A figure over a window of days. A window longer than the history says how much it holds."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _kind = ""

    def __init__(self, coordinator: TariffCoordinator, days: int) -> None:
        key = f"{self._kind}_{KEYS[days]}"
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._days = days
        self._attr_entity_registry_enabled_default = days == ON_BY_DEFAULT
        self._attr_native_unit_of_measurement = coordinator.data.definition.currency

    def _figure(self) -> WindowFigure | None:
        raise NotImplementedError

    @property
    def native_value(self) -> float | None:
        figure = self._figure()
        return None if figure is None else float(figure.total)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        figure = self._figure()
        if figure is None:
            return None
        attributes: dict[str, Any] = {
            "days_in_window": figure.days_in_window,
            "days_covered": figure.days_covered,
            "coverage": round(figure.coverage, 3),
        }
        if figure.without is not None:
            attributes["bill_without_system"] = float(figure.without)
            attributes["share"] = figure.share
        return attributes


class CostWindowSensor(_WindowSensor):
    """What the recorded use of the last days costs under the plan followed now."""

    _kind = "cost"

    def _figure(self) -> WindowFigure | None:
        return cost_window_now(self.coordinator, self._days)


class SavingWindowSensor(_WindowSensor):
    """What solar and a battery saved over the last days."""

    _kind = "saving"

    def _figure(self) -> WindowFigure | None:
        return saving_window_now(self.coordinator, self._days)


def cost_window_sensors(coordinator: TariffCoordinator) -> list[CostWindowSensor]:
    return [CostWindowSensor(coordinator, days) for days in WINDOW_DAYS]


def saving_window_sensors(coordinator: TariffCoordinator) -> list[SavingWindowSensor]:
    return [SavingWindowSensor(coordinator, days) for days in WINDOW_DAYS]
