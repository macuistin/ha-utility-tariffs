"""The bill of the period before this one, to set the bill so far against."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import PeriodBill

from .bill import last_bill
from .bill_days import DayRows
from .bill_lines import paid_lines
from .coordinator import TariffCoordinator
from .entity import TariffEntity


class LastBillSensor(TariffEntity, SensorEntity):
    """What the last whole bill period cost, priced under the plan followed now."""

    _attr_translation_key = "last_bill"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    # The lines are big and only change when a period ends.
    _unrecorded_attributes = frozenset({"lines", "days"})

    def __init__(self, coordinator: TariffCoordinator) -> None:
        super().__init__(coordinator, "last_bill")
        self._attr_native_unit_of_measurement = coordinator.data.definition.currency
        self._days = DayRows()

    def _bill(self) -> PeriodBill | None:
        accountant = self.coordinator.accountant
        if accountant is None:
            return None
        return last_bill(
            accountant.store.history,
            self.coordinator.data,
            self.coordinator.fuel.options,
            dt_util.now(),
        )

    @property
    def native_value(self) -> float | None:
        bill = self._bill()
        return None if bill is None else float(bill.priced.total)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        bill = self._bill()
        if bill is None:
            return None
        return {
            "period_start": bill.first_day.isoformat(),
            "period_end": (bill.next_first_day - timedelta(days=1)).isoformat(),
            "days_priced": bill.days,
            "days_in_period": bill.period_days,
            "coverage": round(bill.coverage, 3),
            "import_kwh": float(sum(bill.import_kwh_by_band.values())),
            "lines": paid_lines(bill),
            "days": self._rows(bill),
        }

    def _rows(self, bill: PeriodBill) -> list[dict[str, Any]]:
        accountant = self.coordinator.accountant
        if accountant is None:
            return []
        return self._days.rows(
            accountant.store.history,
            self.coordinator.data,
            self.coordinator.fuel.options,
            (bill.priced_from or bill.first_day, bill.through),
        )
