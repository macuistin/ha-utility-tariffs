"""The estimated bill sensor of a gas tariff or a custom utility that has no meter."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import EstimateRefused, PeriodBill, TypicalUse, estimate_gaps

from .bill_lines import revised_lines
from .bill_period import period_rules
from .const import SERVICE_ELECTRICITY
from .coordinator import TariffCoordinator
from .entity import TariffEntity
from .estimate import estimated_bill, typical_use
from .units import shown_unit


def estimate_sensors(coordinator: TariffCoordinator) -> list[SensorEntity]:
    """The estimate, where a typical use is given and no meter keeps a real bill.

    Electricity has none: its bill needs a load sensor.
    """
    typical = typical_use(coordinator.fuel.options)
    if typical is None or coordinator.accountant is not None:
        return []
    if coordinator.service == SERVICE_ELECTRICITY:
        return []
    return [EstimatedBillSensor(coordinator, typical)]


class EstimatedBillSensor(TariffEntity, SensorEntity):
    """What this bill period would cost at the typical use. Unknown when it cannot be told."""

    _attr_translation_key = "estimated_bill"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = frozenset({"lines"})

    def __init__(self, coordinator: TariffCoordinator, typical: TypicalUse) -> None:
        super().__init__(coordinator, "estimated_bill")
        self._typical = typical
        self._attr_native_unit_of_measurement = coordinator.data.definition.currency

    def _bill(self) -> PeriodBill | None:
        coordinator = self.coordinator

        def work() -> PeriodBill | None:
            try:
                return estimated_bill(
                    coordinator.data, coordinator.fuel.options, self._typical, dt_util.now()
                )
            except EstimateRefused:
                return None

        return coordinator.once("estimate", work)

    @property
    def native_value(self) -> float | None:
        bill = self._bill()
        return None if bill is None else float(bill.priced.total)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        definition = self.coordinator.data.definition
        said: dict[str, Any] = {
            "estimate": True,
            "typical_amount": float(self._typical.amount),
            "typical_per": self._typical.per,
            "unit": shown_unit(definition.unit),
        }
        bill = self._bill()
        if bill is None:
            options, data = self.coordinator.fuel.options, self.coordinator.data
            rules = period_rules(options, data.is_holiday)
            gaps = estimate_gaps(definition, rules.load_kw.keys())
            return said | {"cannot_estimate": [gap.reason for gap in gaps]}
        return said | {
            "period_start": bill.first_day.isoformat(),
            "next_period_start": bill.next_first_day.isoformat(),
            "days_in_period": bill.period_days,
            "usage": float(sum(bill.import_kwh_by_band.values())),
            "lines": revised_lines([bill]),
        }
