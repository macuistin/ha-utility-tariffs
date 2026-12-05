"""Service actions. They return their answer, so an automation can use it in a template."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.core import ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import WindowSearch, find_window

from .bill import bill_so_far
from .bill_summary import render_bill_html
from .const import ALL_SERVICES, CONF_NAME, DOMAIN, SERVICE_ELECTRICITY
from .units import price_unit
from .windows import end_of_tomorrow

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffConfigEntry, TariffCoordinator

SERVICE_FIND_WINDOW = "find_window"
SERVICE_GET_PRICES = "get_prices"
SERVICE_BILL_SUMMARY = "bill_summary"
SERVICE_BACKFILL = "backfill"
SERVICE_REBUILD_PRICES = "rebuild_prices"
ATTR_ENTRY = "config_entry_id"
ATTR_SERVICE = "service"
ATTR_UTILITY = "utility"  # which custom utility, by its name
FLOWS = ("import", "export")

FIND_WINDOW_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Required("duration"): vol.All(cv.time_period, vol.Range(min=timedelta(minutes=1))),
        vol.Optional("flow", default="import"): vol.In(FLOWS),
        vol.Optional("highest", default=False): cv.boolean,
        vol.Optional("power_kw", default=1.0): vol.All(vol.Coerce(float), vol.Range(min=0.001)),
        vol.Optional("earliest_start"): cv.datetime,
        vol.Optional("latest_end"): cv.datetime,
    }
)

GET_PRICES_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Optional("start"): cv.datetime,
        vol.Optional("end"): cv.datetime,
    }
)


BILL_SUMMARY_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
    }
)

BACKFILL_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Optional("start"): cv.date,
    }
)

REBUILD_PRICES_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Required("start"): cv.date,
    }
)


def _coordinator(call: ServiceCall) -> TariffCoordinator:
    """The coordinator of the tariff the call names, from the integration's one entry."""
    entry = _entry(call.hass, call.data[ATTR_ENTRY])
    service, name = call.data[ATTR_SERVICE], call.data.get(ATTR_UTILITY)
    found = [
        coordinator
        for coordinator in entry.runtime_data.values()
        if coordinator.service == service and name in (None, coordinator.fuel.title)
    ]
    if len(found) == 1:
        return found[0]
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="utility_not_named" if found else "fuel_not_followed",
        translation_placeholders={"service": service},
    )


def _entry(hass: HomeAssistant, entry_id: str) -> TariffConfigEntry:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_entry",
            translation_placeholders={"entry": entry_id},
        )
    if not hasattr(entry, "runtime_data"):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return entry


def _aware(value: datetime | None) -> datetime | None:
    """A time the user typed in Home Assistant's time zone, unless it names its own."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=dt_util.get_default_time_zone())


async def _find_window(call: ServiceCall) -> ServiceResponse:
    data = _coordinator(call).data
    search = WindowSearch(
        duration=call.data["duration"],
        flow=call.data["flow"],
        highest=call.data["highest"],
        power_kw=Decimal(str(call.data["power_kw"])),
        earliest_start=_aware(call.data.get("earliest_start")) or dt_util.now(),
        latest_end=_aware(call.data.get("latest_end")) or end_of_tomorrow(data, dt_util.now()),
    )
    window = await call.hass.async_add_executor_job(find_window, data.slots, search)
    if window is None:
        return {"found": False}
    return {
        "found": True,
        "start": window.start.isoformat(),
        "end": window.end.isoformat(),
        "cost": float(window.cost),
        "average_price": float(window.average_price),
        "saving": None if window.saving is None else float(window.saving),
        "complete": window.complete,
        "currency": data.definition.currency,
    }


async def _get_prices(call: ServiceCall) -> ServiceResponse:
    """The held prices that overlap the range, cut to it. Defaults to the next 24 hours."""
    data = _coordinator(call).data
    start = _aware(call.data.get("start")) or dt_util.now()
    end = _aware(call.data.get("end")) or start + timedelta(days=1)
    if end <= start:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="end_before_start")
    slots = [slot for slot in data.slots if slot.end > start and slot.start < end]
    covered = bool(slots) and slots[0].start <= start and slots[-1].end >= end
    known = data.known_until(start)
    return {
        "currency": data.definition.currency,
        "unit": price_unit(data.definition),
        "complete": covered,
        "known_until": None if known is None else known.isoformat(),
        "holidays_known": data.holidays_known,
        "prices": [
            {
                "start": max(slot.start, start).isoformat(),
                "end": min(slot.end, end).isoformat(),
                "import_price": float(slot.import_price),
                "export_price": float(slot.export_price),
                "import_band": slot.import_band,
                "export_band": slot.export_band,
                "source": slot.source,
            }
            for slot in slots
        ],
    }


async def _bill_summary(call: ServiceCall) -> ServiceResponse:
    """The bill so far as an HTML page, with its total and period."""
    coordinator = _coordinator(call)
    accountant = coordinator.accountant
    if accountant is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_meter")
    data = coordinator.data
    bill = bill_so_far(accountant.store.history, data, coordinator.fuel.options, dt_util.now())
    if bill is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_load")
    return {
        "html": render_bill_html(bill, data.definition, coordinator.fuel.data[CONF_NAME]),
        "total": float(bill.priced.total),
        "currency": data.definition.currency,
        "period_start": bill.first_day.isoformat(),
        "next_period_start": bill.next_first_day.isoformat(),
        "days_priced": bill.days,
        "days_in_period": bill.period_days,
    }


async def _backfill(call: ServiceCall) -> ServiceResponse:
    """Fill the half hours nothing was booked for from the meters' hourly statistics."""
    coordinator = _coordinator(call)
    accountant = coordinator.accountant
    if accountant is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_meter_history")
    result = await accountant.async_backfill(call.data.get("start"))
    if result.slots:
        coordinator.async_update_listeners()
        if coordinator.cost_stats is not None:
            await coordinator.cost_stats.async_rebuild()
    return {
        "half_hours_filled": result.slots,
        "first_day": None if result.first is None else result.first.isoformat(),
        "last_day": None if result.last is None else result.last.isoformat(),
    }


async def _rebuild_prices(call: ServiceCall) -> ServiceResponse:
    """Write the price statistics again from a day, under the revision in force each hour."""
    result = await _coordinator(call).rebuilder.async_rebuild(call.data["start"])
    return {
        "hours_written": result.hours,
        "sensors": result.sensors,
        "first_day": None if result.first_day is None else result.first_day.isoformat(),
    }


def async_register_services(hass: HomeAssistant) -> None:
    hass.services.async_register(
        DOMAIN,
        SERVICE_FIND_WINDOW,
        _find_window,
        schema=FIND_WINDOW_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_PRICES,
        _get_prices,
        schema=GET_PRICES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BILL_SUMMARY,
        _bill_summary,
        schema=BILL_SUMMARY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BACKFILL,
        _backfill,
        schema=BACKFILL_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REBUILD_PRICES,
        _rebuild_prices,
        schema=REBUILD_PRICES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
