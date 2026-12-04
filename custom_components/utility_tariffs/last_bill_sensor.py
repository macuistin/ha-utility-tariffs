"""The bill of the period before this one, to set the bill so far against."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import RevisedBill

from .bill import last_bill
from .bill_days import DayRows
from .bill_lines import revised_lines
from .coordinator import TariffCoordinator
from .entity import TariffEntity
from .plan_memory import name_on


class LastBillSensor(TariffEntity, SensorEntity):
    """What the last whole bill period cost, priced under the plan followed then."""

    _attr_translation_key = "last_bill"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    # The lines are big and only change when a period ends.
    _unrecorded_attributes = frozenset({"lines", "days"})

    def __init__(self, coordinator: TariffCoordinator) -> None:
        super().__init__(coordinator, "last_bill")
        self._attr_native_unit_of_measurement = coordinator.data.definition.currency
        self._days = DayRows()

    def _bill(self) -> RevisedBill | None:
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
        return None if bill is None else float(bill.total)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        bill = self._bill()
        if bill is None:
            return None
        first, latest = bill.pieces[0][1], bill.latest
        pieces = [piece for _, piece in bill.pieces]
        return {
            "period_start": first.first_day.isoformat(),
            "period_end": (latest.next_first_day - timedelta(days=1)).isoformat(),
            "days_priced": sum(piece.days for piece in pieces),
            "days_in_period": latest.period_days,
            "coverage": round(bill.coverage, 3),
            "import_kwh": float(sum(sum(p.import_kwh_by_band.values()) for p in pieces)),
            "plan": name_on(
                self.coordinator.data.past_plans, self.coordinator.fuel.title, latest.through
            ),
            "lines": revised_lines(pieces),
            "days": self._rows(bill),
        }

    def _rows(self, bill: RevisedBill) -> list[dict[str, Any]]:
        accountant = self.coordinator.accountant
        if accountant is None:
            return []
        return self._days.rows(
            accountant.store.history,
            self.coordinator.data,
            self.coordinator.fuel.options,
            (bill.pieces[0][1].priced_from or bill.pieces[0][1].first_day, bill.latest.through),
        )
