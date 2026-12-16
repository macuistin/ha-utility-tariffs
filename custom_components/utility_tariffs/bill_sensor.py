"""Sensors for the bill so far, from the energy the user's own meters counted."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import RevisedBill

from .bill import switch_saving
from .bill_days import DayRows, with_projection
from .bill_lines import LastBill, band_split, bill_rows, projected_total, revised_lines
from .const import CONF_EXPORT_ENERGY, CONF_IMPORT_ENERGY
from .coordinator import TariffCoordinator
from .entity import TariffEntity
from .plan_memory import name_on
from .priced import last_bill_now, revised_bill_now, tier_now
from .tier import tier_attributes
from .units import shown_unit


@dataclass(frozen=True, kw_only=True)
class BillSensorDescription(SensorEntityDescription):
    """A figure of the bill so far."""

    value: Callable[[RevisedBill], float]
    money: bool = False  # the unit is the tariff's currency


def _import_kwh(bill: RevisedBill) -> float:
    return float(sum(sum(piece.import_kwh_by_band.values()) for _, piece in bill.pieces))


# What Home Assistant calls a quantity in each unit. A count has no class.
_USAGE_CLASSES = {
    "m3": SensorDeviceClass.VOLUME,
    "l": SensorDeviceClass.VOLUME,
    "kg": SensorDeviceClass.WEIGHT,
}

BILL_SENSORS = (
    BillSensorDescription(
        key="bill_so_far",
        translation_key="bill_so_far",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        money=True,
        value=lambda bill: float(bill.total),
    ),
    BillSensorDescription(
        key="period_import",
        translation_key="period_import",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value=_import_kwh,
    ),
    BillSensorDescription(
        key="bill_coverage",
        translation_key="bill_coverage",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        value=lambda bill: bill.coverage * 100,
    ),
)


class BillSensor(TariffEntity, SensorEntity):
    """One figure of the bill so far in the current bill period."""

    entity_description: BillSensorDescription
    # The lines change every minute and are not worth keeping in the history.
    _unrecorded_attributes = frozenset({"lines", "bands", "rows", "days", "plans"})

    def __init__(self, coordinator: TariffCoordinator, description: BillSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self._days = DayRows()
        self.entity_description = description
        if description.money:
            self._attr_native_unit_of_measurement = coordinator.data.definition.currency
        unit = coordinator.data.definition.unit
        if description.key == "period_import" and unit != "kWh":
            self._attr_device_class = _USAGE_CLASSES.get(unit)
            self._attr_native_unit_of_measurement = shown_unit(unit)

    def _bill(self) -> RevisedBill | None:
        return revised_bill_now(self.coordinator)

    @property
    def native_value(self) -> float | None:
        bill = self._bill()
        return None if bill is None else self.entity_description.value(bill)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        bill = self._bill()
        if bill is None or self.entity_description.key != "bill_so_far":
            return None
        first, latest = bill.pieces[0][1], bill.latest
        days = sum(piece.days for _, piece in bill.pieces)
        left = latest.period_days - days
        rows = self._rows(bill)
        lines = with_projection(
            revised_lines([piece for _, piece in bill.pieces]), rows, left, self._changed_on()
        )
        return {
            "period_start": first.first_day.isoformat(),
            "next_period_start": latest.next_first_day.isoformat(),
            "days_priced": days,
            "days_in_period": latest.period_days,
            "days_left": left,
            "projected_bill": self._projection(bill),
            "lines": lines,
            "bands": band_split([piece for _, piece in bill.pieces]),
            "rows": bill_rows(lines, self._last(), self.coordinator.labels),
            "days": rows,
            "plans": self._plans(bill),
            "switch_saving": self._switch_saving(bill),
            **tier_attributes(tier_now(self.coordinator)),
        }

    def _last(self) -> LastBill:
        bill = last_bill_now(self.coordinator)
        if bill is None:
            return LastBill()
        return LastBill(revised_lines([piece for _, piece in bill.pieces]), float(bill.total))

    def _changed_on(self) -> date | None:
        past = self.coordinator.data.past_plans
        return past[-1].until if past else None

    def _plans(self, bill: RevisedBill) -> list[dict[str, Any]]:
        """Each plan the period was billed under, with its first day here and what it cost."""
        past, title = self.coordinator.data.past_plans, self.coordinator.fuel.title
        found: list[dict[str, Any]] = []
        for _revision, piece in bill.pieces:
            name = name_on(past, title, piece.priced_from or piece.first_day)
            if not found or found[-1]["plan"] != name:
                start = (piece.priced_from or piece.first_day).isoformat()
                found.append({"plan": name, "from": start, "days": 0, "paid": 0.0})
            found[-1]["days"] += piece.days
            found[-1]["paid"] += float(piece.priced.total)
        return found

    def _switch_saving(self, bill: RevisedBill) -> float | None:
        accountant = self.coordinator.accountant
        if accountant is None:
            return None
        saving = switch_saving(
            accountant.store.history, self.coordinator.data, self.coordinator.fuel.options, bill
        )
        return None if saving is None else round(saving, 2)

    def _rows(self, bill: RevisedBill) -> list[dict[str, Any]]:
        accountant = self.coordinator.accountant
        if accountant is None:
            return []
        first = bill.pieces[0][1]
        return self._days.rows(
            accountant.store.history,
            self.coordinator.data,
            self.coordinator.fuel.options,
            (first.priced_from or first.first_day, bill.latest.through),
        )

    def _projection(self, bill: RevisedBill) -> float | None:
        accountant = self.coordinator.accountant
        if accountant is None:
            return None
        return projected_total(
            accountant.store.history,
            self.coordinator.data,
            self.coordinator.fuel.options,
            bill,
        )


class ExportCreditSensor(TariffEntity, SensorEntity):
    """What the exported energy earned this bill period, priced half hour by half hour.

    It is worked out with the compensation statistic, so it moves when that is written, a few
    minutes after each hour.
    """

    _attr_translation_key = "export_credit"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: TariffCoordinator) -> None:
        super().__init__(coordinator, "export_credit")
        self._attr_native_unit_of_measurement = coordinator.data.definition.currency

    @property
    def native_value(self) -> float | None:
        stats = self.coordinator.cost_stats
        return None if stats is None else stats.export_credit


class CostRateSensor(TariffEntity, SensorEntity):
    """What the home is costing right now, in the tariff's currency per hour.

    It is the power the import meter shows, averaged over the last five minutes, at the import
    price in force, less the export power at the export price. A negative figure means the home
    is earning. The standing charge is not in it. It needs no power sensor: the power comes from
    the energy meters already chosen.
    """

    _attr_translation_key = "cost_rate"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 3
    _unrecorded_attributes = frozenset({"import_power_kw", "export_power_kw", "import_price"})

    def __init__(self, coordinator: TariffCoordinator) -> None:
        super().__init__(coordinator, "cost_rate")
        self._attr_native_unit_of_measurement = f"{coordinator.data.definition.currency}/h"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def refresh(_now: object) -> None:
            self.async_write_ha_state()

        self.async_on_remove(async_track_time_interval(self.hass, refresh, timedelta(minutes=1)))

    def _powers(self) -> tuple[float, float] | None:
        accountant = self.coordinator.accountant
        if accountant is None:
            return None
        imported = accountant.power_kw(CONF_IMPORT_ENERGY)
        if imported is None:
            return None
        return imported, accountant.power_kw(CONF_EXPORT_ENERGY) or 0.0

    @property
    def native_value(self) -> float | None:
        powers = self._powers()
        slot = self.coordinator.data.slot_at(dt_util.utcnow())
        if powers is None or slot is None:
            return None
        imported, exported = powers
        return float(imported * float(slot.import_price) - exported * float(slot.export_price))

    @property
    def extra_state_attributes(self) -> dict[str, float] | None:
        powers = self._powers()
        slot = self.coordinator.data.slot_at(dt_util.utcnow())
        if powers is None or slot is None:
            return None
        return {
            "import_power_kw": round(powers[0], 3),
            "export_power_kw": round(powers[1], 3),
            "import_price": float(slot.import_price),
        }
