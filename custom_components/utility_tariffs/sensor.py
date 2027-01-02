"""Price and band sensors of one tariff, read from the held price series."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import price_rating, priced_by_usage
from utility_tariffs_lib.tariff.price_stats import RATINGS

from .band_sensor import async_setup_band_sensors
from .bill_sensor import BILL_SENSORS, BillSensor, CostRateSensor, ExportCreditSensor
from .budget_sensor import async_setup_ahead_sensors
from .cheap_sensor import CHEAP_SHARE_SENSORS, CheapRatingSensor, CheapShareSensor
from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_EXPORT_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_MANUAL,
    CONF_WINDOW_MINUTES,
    DEFAULT_WINDOW_MINUTES,
    DOMAIN,
    SERVICE_CUSTOM,
    SERVICE_ELECTRICITY,
    SERVICE_HEATING,
    SERVICE_WATER,
)
from .coordinator import TariffConfigEntry, TariffCoordinator, TariffData
from .day_class_forecast import day_class_forecast_sensors
from .day_class_sensor import day_class_sensors
from .device_sensor import async_setup_device_sensors
from .entity import AddEntities, TariffEntity, per_fuel
from .estimate_sensor import estimate_sensors
from .forecast import band_prices
from .forecast_sensor import (
    NextPeriodSensor,
    NextTariffChangeSensor,
    PriceForecastSensor,
    PriceLevelSensor,
)
from .gas_price_sensor import KEY as GAS_VOLUME_PRICE
from .gas_price_sensor import gas_price_sensors
from .info_sensor import info_sensors
from .insight_sensor import PossibleSavingSensor, TariffHistorySensor, UnitCostSensor
from .last_bill_sensor import LastBillSensor
from .manual import changes_of
from .pair_sensor import PAIR_KEYS, pair_sensors
from .payback_sensor import KEYS as PAYBACK_KEYS
from .payback_sensor import payback_sensors
from .peak_sensor import add_peak_entities
from .plan_sensor import CheapestPlanSavingSensor, PlanRankSensor
from .price_attributes import band_price_parts, price_attributes
from .price_figures import (
    cheaper_periods,
    export_moves,
    extreme_time,
    next_export_change,
    percent_of_highest,
)
from .priced import import_price_now, tier_now
from .rolling_sensor import cost_window_sensors, saving_window_sensors
from .savings_sensor import (
    BatterySavingsSensor,
    SavingsSensor,
    SavingsShareSensor,
    SolarSavingsSensor,
)
from .solar_sensor import async_setup_solar_sensors
from .standing import standing_attributes, standing_charge
from .tier import tier_attributes
from .units import daily_unit, price_unit
from .windows import best_export_window, current_window

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class TariffSensorDescription(SensorEntityDescription):
    """A sensor and how to read its value from the tariff at a moment."""

    value: Callable[[TariffData, datetime, int], str | float | datetime | None]
    per_kwh: bool = False  # the unit is the tariff's currency per kWh
    per_day: bool = False  # the unit is the tariff's currency a day


def _price(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _current(field: str) -> Callable[[TariffData, datetime, int], str | float | None]:
    def read(data: TariffData, now: datetime, _minutes: int) -> str | float | None:
        slot = data.slot_at(now)
        if slot is None:
            return None
        value = getattr(slot, field)
        return value if isinstance(value, str) else _price(value)

    return read


def _next(field: str) -> Callable[[TariffData, datetime, int], str | float | datetime | None]:
    def read(data: TariffData, now: datetime, _minutes: int) -> str | float | datetime | None:
        slot = data.next_change(now)
        if slot is None:
            return None
        if field == "start":
            return slot.start
        return _price(getattr(slot, field))

    return read


def _standing(data: TariffData, _now: datetime, _minutes: int) -> float:
    return float(standing_charge(data))


def _previous(data: TariffData, now: datetime, _minutes: int) -> float | None:
    slot = data.previous_change(now)
    return None if slot is None else _price(slot.import_price)


def _day(
    flow: Literal["import", "export"], field: str
) -> Callable[[TariffData, datetime, int], float | None]:
    def read(data: TariffData, now: datetime, _minutes: int) -> float | None:
        stats = data.day_stats(now, flow)
        return None if stats is None else _price(getattr(stats, field))

    return read


def _tomorrow(
    flow: Literal["import", "export"], field: str
) -> Callable[[TariffData, datetime, int], float | None]:
    """A figure of tomorrow's prices. Unknown until the whole day is priced, never a guess."""

    def read(data: TariffData, now: datetime, _minutes: int) -> float | None:
        stats = data.day_stats(now + timedelta(days=1), flow)
        if stats is None or not stats.complete:
            return None
        return _price(getattr(stats, field))

    return read


def _extreme_time(
    *, highest: bool, days: int = 0
) -> Callable[[TariffData, datetime, int], datetime | None]:
    def read(data: TariffData, now: datetime, _minutes: int) -> datetime | None:
        return extreme_time(data, now + timedelta(days=days), highest=highest)

    return read


def _percent_of_highest(data: TariffData, now: datetime, _minutes: int) -> float | None:
    return percent_of_highest(data, now)


def _cheaper(data: TariffData, now: datetime, _minutes: int) -> int | None:
    return cheaper_periods(data, now)


def _rating(data: TariffData, now: datetime, _minutes: int) -> str | None:
    slot = data.slot_at(now)
    stats = data.day_stats(now, "import")
    if slot is None or stats is None:
        return None
    return price_rating(slot.import_price, stats)


def _window(
    edge: str, *, highest: bool = False
) -> Callable[[TariffData, datetime, int], datetime | None]:
    def read(data: TariffData, now: datetime, minutes: int) -> datetime | None:
        window = current_window(data, now, minutes, highest=highest)
        return None if window is None else getattr(window, edge)

    return read


def _next_export(data: TariffData, now: datetime, _minutes: int) -> float | None:
    slot = next_export_change(data, now)
    return None if slot is None else _price(slot.export_price)


def _export_window(edge: str) -> Callable[[TariffData, datetime, int], datetime | None]:
    def read(data: TariffData, now: datetime, minutes: int) -> datetime | None:
        window = best_export_window(data, now, minutes)
        return None if window is None else getattr(window, edge)

    return read


SENSORS = (
    TariffSensorDescription(
        key="standing_charge",
        translation_key="standing_charge",
        suggested_display_precision=4,
        per_day=True,
        value=_standing,
    ),
    TariffSensorDescription(
        key="import_price",
        translation_key="import_price",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        per_kwh=True,
        value=_current("import_price"),
    ),
    TariffSensorDescription(
        key="export_price",
        translation_key="export_price",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        per_kwh=True,
        value=_current("export_price"),
    ),
    TariffSensorDescription(
        key="import_band", translation_key="import_band", value=_current("import_band")
    ),
    TariffSensorDescription(
        key="next_import_price",
        translation_key="next_import_price",
        suggested_display_precision=4,
        per_kwh=True,
        value=_next("import_price"),
    ),
    TariffSensorDescription(
        key="previous_import_price",
        translation_key="previous_import_price",
        suggested_display_precision=4,
        per_kwh=True,
        value=_previous,
    ),
    TariffSensorDescription(
        key="import_price_rating",
        translation_key="import_price_rating",
        device_class=SensorDeviceClass.ENUM,
        options=list(RATINGS),
        value=_rating,
    ),
    *(
        TariffSensorDescription(
            key=f"{prefix}_{flow}_price_today",
            translation_key=f"{prefix}_{flow}_price_today",
            suggested_display_precision=4,
            per_kwh=True,
            entity_registry_enabled_default=flow == "import",
            value=_day(flow, field),
        )
        for flow in ("import", "export")
        for prefix, field in (
            ("lowest", "lowest"),
            ("highest", "highest"),
            ("average", "average"),
        )
    ),
    *(
        TariffSensorDescription(
            key=f"{prefix}_{flow}_price_tomorrow",
            translation_key=f"{prefix}_{flow}_price_tomorrow",
            suggested_display_precision=4,
            per_kwh=True,
            entity_registry_enabled_default=False,
            value=_tomorrow(flow, field),
        )
        for flow in ("import", "export")
        for prefix, field in (
            ("lowest", "lowest"),
            ("highest", "highest"),
            ("average", "average"),
        )
    ),
    *(
        TariffSensorDescription(
            key=f"{kind}_price_time_{day}",
            translation_key=f"{kind}_price_time_{day}",
            device_class=SensorDeviceClass.TIMESTAMP,
            entity_registry_enabled_default=False,
            value=_extreme_time(highest=kind == "highest", days=offset),
        )
        for kind in ("lowest", "highest")
        for day, offset in (("today", 0), ("tomorrow", 1))
    ),
    TariffSensorDescription(
        key="import_price_percent_of_highest",
        translation_key="import_price_percent_of_highest",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value=_percent_of_highest,
    ),
    TariffSensorDescription(
        key="cheaper_periods_today",
        translation_key="cheaper_periods_today",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value=_cheaper,
    ),
    TariffSensorDescription(
        key="next_price_change",
        translation_key="next_price_change",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_next("start"),
    ),
    TariffSensorDescription(
        key="cheapest_window_start",
        translation_key="cheapest_window_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_window("start"),
    ),
    TariffSensorDescription(
        key="cheapest_window_end",
        translation_key="cheapest_window_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_window("end"),
    ),
    TariffSensorDescription(
        key="dearest_window_start",
        translation_key="dearest_window_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_window("start", highest=True),
    ),
    TariffSensorDescription(
        key="dearest_window_end",
        translation_key="dearest_window_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_window("end", highest=True),
    ),
    TariffSensorDescription(
        key="export_band", translation_key="export_band", value=_current("export_band")
    ),
    TariffSensorDescription(
        key="next_export_price",
        translation_key="next_export_price",
        suggested_display_precision=4,
        per_kwh=True,
        value=_next_export,
    ),
    TariffSensorDescription(
        key="best_export_start",
        translation_key="best_export_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_export_window("start"),
    ),
    TariffSensorDescription(
        key="best_export_end",
        translation_key="best_export_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_export_window("end"),
    ),
)


def _is_export(key: str) -> bool:
    """Whether a sensor prices what is sold to the grid, which gas and water never are."""
    return key.startswith("export") or "_export_" in key


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TariffConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for coordinator, add in per_fuel(entry, async_add_entities):
        _add_fuel_sensors(coordinator, add)


def _add_fuel_sensors(coordinator: TariffCoordinator, add: AddEntities) -> None:
    add(
        TariffSensor(coordinator, description)
        for description in SENSORS
        if coordinator.service == SERVICE_ELECTRICITY or not _is_export(description.key)
    )
    add_peak_entities(coordinator, add, "sensor")
    _add_gas_volume_price(coordinator, add)
    add(info_sensors(coordinator))
    add(day_class_sensors(coordinator))
    add(day_class_forecast_sensors(coordinator))
    async_setup_band_sensors(coordinator, add)
    _add_pair_sensors(coordinator, add)
    add(estimate_sensors(coordinator))
    add([
        PriceForecastSensor(coordinator),
        NextTariffChangeSensor(coordinator),
        TariffHistorySensor(coordinator),
        NextPeriodSensor(coordinator, high=False),
        NextPeriodSensor(coordinator, high=True),
    ])
    if coordinator.data.on_a_feed:  # a fixed tariff has no price that is low or high by chance
        add([PriceLevelSensor(coordinator)])
    if coordinator.accountant is not None:
        add([
            *(BillSensor(coordinator, description) for description in BILL_SENSORS),
            LastBillSensor(coordinator),
        ])
        async_setup_ahead_sensors(coordinator, add)
        if coordinator.service in (SERVICE_CUSTOM, SERVICE_WATER, SERVICE_HEATING):
            return  # the rest compares store plans, or reads the meter as power
        if coordinator.service == SERVICE_ELECTRICITY:
            async_setup_device_sensors(coordinator, add)
            async_setup_solar_sensors(coordinator, add)
        add([PlanRankSensor(coordinator), CheapestPlanSavingSensor(coordinator)])
        _add_cost_rate(coordinator, add)
        add(cost_window_sensors(coordinator))
        if coordinator.fuel.options.get(CONF_EXPORT_ENERGY):
            add([ExportCreditSensor(coordinator)])
        add(CheapShareSensor(coordinator, description) for description in CHEAP_SHARE_SENSORS)
        add([CheapRatingSensor(coordinator), PossibleSavingSensor(coordinator)])
        if coordinator.fuel.options.get(CONF_HOUSE_ENERGY):
            _add_savings_sensors(coordinator, add)
    if not _splits_savings(coordinator):
        _remove_entities(
            coordinator, ("solar_savings_this_period", "battery_savings_this_period")
        )


def _add_gas_volume_price(coordinator: TariffCoordinator, add: AddEntities) -> None:
    sensors = gas_price_sensors(coordinator)
    add(sensors)
    if not sensors:
        _remove_entities(coordinator, (GAS_VOLUME_PRICE,))


def _add_pair_sensors(coordinator: TariffCoordinator, add: AddEntities) -> None:
    """The band and the price of each plan of a home on two, and none left from a former pair."""
    add(pair_sensors(coordinator))
    if not coordinator.data.paired:
        _remove_entities(coordinator, PAIR_KEYS)


def _add_cost_rate(coordinator: TariffCoordinator, add: AddEntities) -> None:
    """What the home costs right now. A meter read from its history shows no power."""
    if coordinator.accountant is not None and coordinator.accountant.live:
        add([CostRateSensor(coordinator)])
    else:
        _remove_entities(coordinator, ("cost_rate",))


def _splits_savings(coordinator: TariffCoordinator) -> bool:
    """Whether the meters that part the battery's saving from the solar saving are set."""
    keys = (CONF_HOUSE_ENERGY, CONF_BATTERY_DISCHARGE_ENERGY, CONF_BATTERY_CHARGE_ENERGY)
    return coordinator.accountant is not None and all(map(coordinator.fuel.options.get, keys))


def _add_savings_sensors(coordinator: TariffCoordinator, add: AddEntities) -> None:
    """What needs the use of the whole home."""
    add([SavingsSensor(coordinator), SavingsShareSensor(coordinator)])
    add([UnitCostSensor(coordinator)])
    add(saving_window_sensors(coordinator))
    if _splits_savings(coordinator):
        add([SolarSavingsSensor(coordinator), BatterySavingsSensor(coordinator)])
    payback = payback_sensors(coordinator)
    add(payback)
    kept = {sensor.translation_key for sensor in payback}
    _remove_entities(coordinator, tuple(k for k in PAYBACK_KEYS.values() if k not in kept))


def _remove_entities(coordinator: TariffCoordinator, keys: tuple[str, ...]) -> None:
    """Remove entities left over from before a meter or a cost was cleared.

    Without this Home Assistant keeps listing each as unavailable and "no longer provided".
    """
    registry = er.async_get(coordinator.hass)
    for key in keys:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{coordinator.fuel.key}_{key}")
        if entity_id is not None:
            registry.async_remove(entity_id)


def _next_export_start(data: TariffData) -> dict[str, Any] | None:
    slot = next_export_change(data, dt_util.now())
    return None if slot is None else {"starts": slot.start.isoformat()}


_ATTRIBUTES: dict[str, Callable[[TariffData], dict[str, Any] | None]] = {
    "standing_charge": standing_attributes,
    "next_export_price": _next_export_start,
}
# Of use only where the export price moves, so off at first where it does not.
_TIMED_EXPORT = frozenset(
    {"export_band", "next_export_price", "best_export_start", "best_export_end"}
)


class TariffSensor(TariffEntity, SensorEntity):
    """One value of the tariff in force now."""

    entity_description: TariffSensorDescription
    # The day lists are long and change with each refresh, so the history keeps only the state.
    _unrecorded_attributes = frozenset({"raw_today", "raw_tomorrow", "forecast"})

    def __init__(
        self, coordinator: TariffCoordinator, description: TariffSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if description.key in _TIMED_EXPORT:
            self._attr_entity_registry_enabled_default = export_moves(coordinator.data)
        if description.per_kwh:
            self._attr_native_unit_of_measurement = price_unit(coordinator.data.definition)
        if description.per_day:
            self._attr_native_unit_of_measurement = daily_unit(coordinator.data.definition)

    @property
    def native_value(self) -> str | float | datetime | None:
        if self.entity_description.key == "import_price":
            stepped = import_price_now(self.coordinator)
            if stepped is not None:  # a tier table: the block the bill period has reached
                return float(stepped)
        minutes = self.coordinator.fuel.options.get(
            CONF_WINDOW_MINUTES, DEFAULT_WINDOW_MINUTES
        )
        return self.entity_description.value(self.coordinator.data, dt_util.now(), minutes)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The day lists for other tools, on the two sensors that hold the price now."""
        key = self.entity_description.key
        if key in _ATTRIBUTES:
            return _ATTRIBUTES[key](self.coordinator.data)
        if key not in ("import_price", "export_price"):
            return None
        flow: Literal["import", "export"] = "import" if key == "import_price" else "export"
        now = dt_util.now()
        attributes = price_attributes(self.coordinator.data, now, flow)
        if (last := self.coordinator.data.priced_on) is not None:  # not today's price
            attributes["out_of_date"] = True
            attributes["last_priced_day"] = last.isoformat()
        discount = self.coordinator.discount_end(now.date()) if flow == "import" else None
        if discount is not None:  # nothing extra for a tariff with no discount running
            attributes["discount_ends"] = discount.day.isoformat()
            attributes["standard_price"] = band_prices(discount.standard.definition)
        if flow == "import":
            attributes.update(tier_attributes(tier_now(self.coordinator)))
            changes = self._price_changes()
            if changes:
                attributes["price_changes"] = changes
        parts = self._price_parts(now, flow)
        if parts is not None:
            attributes["price_parts"] = parts
        return attributes

    def _price_changes(self) -> list[dict[str, Any]]:
        """The dated price changes of a utility of your own, earliest first. The first prices have
        no start day. Left out when there are none, and for a plan followed from the store."""
        data = self.coordinator.fuel.data
        if CONF_MANUAL not in data or not changes_of(data):
            return []
        first = {"from": None, "price": float(data[CONF_MANUAL]["base_rate"])}
        return [first, *(
            {"from": day.isoformat(), "price": float(rates["base_rate"])}
            for day, rates in changes_of(data)
        )]

    def _price_parts(
        self, now: datetime, flow: Literal["import", "export"]
    ) -> dict[str, float] | None:
        """What the price in force is made of. Not shown on a price feed or a tier table, where
        the band's price is not the price in force."""
        data = self.coordinator.data
        slot = data.slot_at(now)
        if data.on_a_feed or data.paired or slot is None:
            return None
        if priced_by_usage(data.definition.total):
            return None
        band = slot.import_band if flow == "import" else slot.export_band
        return band_price_parts(data.definition, band, flow)
