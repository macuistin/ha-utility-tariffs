"""Service actions. They return their answer, so an automation can use it in a template."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components import persistent_notification
from homeassistant.core import ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import (
    DateRange,
    HistoryFiller,
    SlotSearch,
    WindowSearch,
    find_window,
    select_slots,
)

from .bill import bill_so_far
from .bill_check import check_period, difference
from .bill_ends import BillEnd, BillEndRefused, async_remove_end, async_save_end
from .bill_summary import render_bill_html
from .const import (
    ALL_SERVICES,
    CONF_IMPORT_ENERGY,
    CONF_MANUAL,
    CONF_NAME,
    DOMAIN,
    MAX_RATE_CHANGES,
    METER_TARGETS,
    SERVICE_CUSTOM,
    SERVICE_ELECTRICITY,
)
from .manual import HOLIDAY_RULES, WEEKDAYS, RateChangeError, changes_of, rates_in_force
from .price_window_actions import register_price_windows
from .rate_changes import async_remove, async_set, check_custom
from .solar_answer import place, placed_row, solar_answer
from .solar_sensor import outlook_of
from .solar_surplus import Job
from .units import price_unit
from .usage_import import UsageError, parse_usage, usage_totals
from .windows import end_of_tomorrow

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffConfigEntry, TariffCoordinator

SERVICE_FIND_WINDOW = "find_window"
SERVICE_FIND_CHEAPEST_SLOTS = "find_cheapest_slots"
SERVICE_CHECK_BILL = "check_bill"
SERVICE_SET_BILL_END = "set_bill_end"
SERVICE_REMOVE_BILL_END = "remove_bill_end"
SERVICE_GET_PRICES = "get_prices"
SERVICE_GET_SOLAR_SURPLUS = "get_solar_surplus"
SERVICE_BILL_SUMMARY = "bill_summary"
SERVICE_BACKFILL = "backfill"
SERVICE_IMPORT_USAGE = "import_usage"
SERVICE_REBUILD_PRICES = "rebuild_prices"
SERVICE_SET_RATES = "set_rates"
SERVICE_REMOVE_RATES = "remove_rates"
SERVICE_GET_RATES = "get_rates"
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

SLOT_MODES = ("separate", "continuous")
_PRICE = vol.All(vol.Coerce(Decimal), vol.Range(min=0))
FIND_CHEAPEST_SLOTS_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Required("duration"): vol.All(cv.time_period, vol.Range(min=timedelta(minutes=1))),
        vol.Optional("mode", default="separate"): vol.In(SLOT_MODES),
        vol.Optional("flow", default="import"): vol.In(FLOWS),
        vol.Optional("highest", default=False): cv.boolean,
        vol.Optional("prefer_latest", default=False): cv.boolean,
        vol.Optional("min_price"): _PRICE,
        vol.Optional("max_price"): _PRICE,
        vol.Optional("power_kw", default=1.0): vol.All(vol.Coerce(float), vol.Range(min=0.001)),
        vol.Optional("earliest_start"): cv.datetime,
        vol.Optional("latest_end"): cv.datetime,
    }
)

SOLAR_SURPLUS_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Inclusive("energy", "job"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=1000)),
        vol.Inclusive("duration", "job"): vol.All(
            cv.time_period, vol.Range(min=timedelta(minutes=1), max=timedelta(hours=24))
        ),
    }
)

CHECK_BILL_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Required("first_day"): cv.date,
        vol.Required("last_day"): cv.date,
        vol.Required("amount"): vol.All(vol.Coerce(Decimal), vol.Range(min=0)),
        vol.Optional("kwh"): vol.All(vol.Coerce(Decimal), vol.Range(min=0)),
        vol.Optional("threshold_percent", default=10): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=1000)
        ),
        vol.Optional("notify", default=False): cv.boolean,
    }
)

SET_BILL_END_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Required("last_day"): cv.date,
        vol.Optional("amount"): vol.Coerce(Decimal),
        vol.Optional("replaces"): cv.date,
    }
)

REMOVE_BILL_END_SCHEMA: Any = vol.Schema(
    {
        vol.Required(ATTR_ENTRY): cv.string,
        vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
        vol.Optional(ATTR_UTILITY): cv.string,
        vol.Required("last_day"): cv.date,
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

IMPORT_USAGE_SCHEMA: Any = vol.All(
    vol.Schema(
        {
            vol.Required(ATTR_ENTRY): cv.string,
            vol.Optional(ATTR_SERVICE, default=SERVICE_ELECTRICITY): vol.In(ALL_SERVICES),
            vol.Optional(ATTR_UTILITY): cv.string,
            vol.Optional("csv"): cv.string,
            vol.Optional("file"): cv.string,
        }
    ),
    cv.has_at_least_one_key("csv", "file"),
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


RATE_KEYS = (
    "base_rate_name", "base_rate", "export_rate", "standing_charge", "levy", "vat_rate",
    "vat_included",
)
RATE_FIELDS: dict[Any, Any] = {
    vol.Optional("base_rate_name"): cv.string,
    vol.Optional("base_rate"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("export_rate"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("standing_charge"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("levy"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("vat_rate"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    vol.Optional("vat_included"): cv.boolean,
}
def _clock(value: Any) -> str:
    """A time of day as the saved rates hold it, such as 23:00:00."""
    return str(cv.time(value).replace(microsecond=0).isoformat())


PERIOD_SCHEMA: Any = vol.Schema(
    {
        vol.Required("name"): cv.string,
        vol.Required("rate"): vol.All(vol.Coerce(float), vol.Range(min=0)),
        vol.Required("start"): _clock,
        vol.Required("end"): _clock,
        vol.Optional("days"): vol.All(cv.ensure_list, [vol.In(WEEKDAYS)]),
        vol.Optional("holidays"): vol.In(HOLIDAY_RULES),
    }
)
TIER_SCHEMA: Any = vol.Schema(
    {
        vol.Required("rate"): vol.All(vol.Coerce(float), vol.Range(min=0)),
        vol.Optional("upto"): vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False)),
    }
)
CUSTOM_ONLY: dict[Any, Any] = {
    vol.Required(ATTR_ENTRY): cv.string,
    vol.Required(ATTR_UTILITY): cv.string,
}

SET_RATES_SCHEMA: Any = vol.Schema(
    {
        **CUSTOM_ONLY,
        vol.Optional("from"): cv.date,
        vol.Optional("replace", default=False): cv.boolean,
        vol.Optional("periods"): vol.All(cv.ensure_list, [PERIOD_SCHEMA]),
        vol.Optional("tiers"): vol.All(cv.ensure_list, [TIER_SCHEMA]),
        **RATE_FIELDS,
    }
)
REMOVE_RATES_SCHEMA: Any = vol.Schema({**CUSTOM_ONLY, vol.Required("from"): cv.date})
GET_RATES_SCHEMA: Any = vol.Schema(CUSTOM_ONLY)


def coordinator_of_call(call: ServiceCall, only: str | None = None) -> TariffCoordinator:
    """The coordinator of the tariff the call names, from the integration's one entry."""
    entry = _entry(call.hass, call.data[ATTR_ENTRY])
    service, name = only or call.data[ATTR_SERVICE], call.data.get(ATTR_UTILITY)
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
    data = coordinator_of_call(call).data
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


async def _find_cheapest_slots(call: ServiceCall) -> ServiceResponse:
    """The cheapest slots that add up to the duration, together or apart."""
    data = coordinator_of_call(call).data
    search = SlotSearch(
        duration=call.data["duration"],
        mode=call.data["mode"],
        flow=call.data["flow"],
        highest=call.data["highest"],
        latest=call.data["prefer_latest"],
        min_price=call.data.get("min_price"),
        max_price=call.data.get("max_price"),
        earliest_start=_aware(call.data.get("earliest_start")) or dt_util.now(),
        latest_end=_aware(call.data.get("latest_end")) or end_of_tomorrow(data, dt_util.now()),
    )
    found = await call.hass.async_add_executor_job(select_slots, data.slots, search)
    if found is None:
        return {"found": False}
    power = Decimal(str(call.data["power_kw"]))
    return {
        "found": True,
        "complete": found.complete,
        "start": found.picks[0].start.isoformat(),
        "end": found.picks[-1].end.isoformat(),
        "minutes": int(found.duration.total_seconds() // 60),
        "average_price": float(found.average_price),
        "cost": float(found.cost * power),
        "runs": [{"start": a.isoformat(), "end": b.isoformat()} for a, b in found.runs],
        "slots": [
            {"start": p.start.isoformat(), "end": p.end.isoformat(), "price": float(p.price)}
            for p in found.picks
        ],
        "currency": data.definition.currency,
    }


async def _check_bill(call: ServiceCall) -> ServiceResponse:
    """A supplier's bill against what the meters recorded over the same days."""
    coordinator = coordinator_of_call(call)
    accountant = coordinator.accountant
    if accountant is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_meter")
    first, last = call.data["first_day"], call.data["last_day"]
    if last < first:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="end_before_start")
    data = coordinator.data
    found = await call.hass.async_add_executor_job(
        check_period,
        accountant.store.history,
        data,
        coordinator.fuel.options,
        DateRange(first, last),
    )
    reply: dict[str, Any] = {
        "matched": found.matched,
        "coverage": round(found.coverage, 3),
        "currency": data.definition.currency,
    }
    if not found.matched or found.metered_total is None or found.metered_kwh is None:
        return reply
    amount = call.data["amount"]
    gap, percent = difference(amount, found.metered_total)
    over = percent is not None and abs(percent) > Decimal(str(call.data["threshold_percent"]))
    reply.update(
        billed=float(amount),
        metered=float(found.metered_total),
        difference=float(gap),
        difference_percent=None if percent is None else float(percent),
        metered_kwh=float(found.metered_kwh),
        exceeds_threshold=over,
    )
    if "kwh" in call.data:
        reply["billed_kwh"] = float(call.data["kwh"])
        reply["kwh_difference"] = float(call.data["kwh"] - found.metered_kwh)
    if over and call.data["notify"]:
        _notify_gap(call.hass, reply, first, last)
    return reply


def _notify_gap(hass: HomeAssistant, reply: dict[str, Any], first: date, last: date) -> None:
    persistent_notification.async_create(
        hass,
        f"The bill for {first} to {last} is {reply['billed']:.2f} {reply['currency']}. "
        f"Your meters priced the same days at {reply['metered']:.2f} "
        f"({reply['difference_percent']:+.1f}%).",
        title="Bill differs from your meters",
        notification_id=f"{DOMAIN}_bill_check_{first}_{last}",
    )


async def _set_bill_end(call: ServiceCall) -> ServiceResponse:
    """Save the last day of a bill that came. Every bill and estimate then follows it."""
    coordinator = coordinator_of_call(call)
    if coordinator.accountant is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_meter")
    end = BillEnd(call.data["last_day"], call.data.get("amount"))
    try:
        bill = await async_save_end(coordinator, end, call.data.get("replaces"))
    except BillEndRefused as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key=err.key) from err
    return {**bill, "currency": coordinator.data.definition.currency}


async def _remove_bill_end(call: ServiceCall) -> None:
    """Forget a saved last day, so that bill is estimated again."""
    try:
        await async_remove_end(coordinator_of_call(call), call.data["last_day"])
    except BillEndRefused as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key=err.key) from err


async def _get_solar_surplus(call: ServiceCall) -> ServiceResponse:
    """The solar energy to spare, and when to run something of a given size."""
    coordinator = coordinator_of_call(call, SERVICE_ELECTRICITY)
    answer = solar_answer(coordinator)
    if answer is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_solar_forecast")
    outlook = outlook_of(coordinator)
    if "energy" not in call.data or outlook is None:
        return answer
    placed = place(coordinator, outlook, Job(call.data["energy"], call.data["duration"]))
    return {**answer, "best_time": None if placed is None else placed_row(placed)}


async def _get_prices(call: ServiceCall) -> ServiceResponse:
    """The held prices that overlap the range, cut to it. Defaults to the next 24 hours."""
    data = coordinator_of_call(call).data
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
    coordinator = coordinator_of_call(call)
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
    coordinator = coordinator_of_call(call)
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


async def _import_usage(call: ServiceCall) -> ServiceResponse:
    """Fill half hours from usage rows in a CSV, where no live reading or statistic did."""
    coordinator = coordinator_of_call(call)
    accountant = coordinator.accountant
    if accountant is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_meter_history")
    hass = call.hass
    text: str | None = call.data.get("csv")
    if text is None:
        text = await hass.async_add_executor_job(_read_allowed, hass, call.data["file"])
    history = accountant.store.history
    try:
        totals = usage_totals(parse_usage(text or "", history.tz), history.tz)
    except UsageError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="usage_unreadable",
            translation_placeholders={"error": str(err)},
        ) from err
    filler = HistoryFiller(history, accountant.store.backfilled, METER_TARGETS, CONF_IMPORT_ENERGY)
    result = filler.fill(totals)
    if result.slots:
        accountant.store.schedule_save()
        coordinator.async_update_listeners()
        if coordinator.cost_stats is not None:
            await coordinator.cost_stats.async_rebuild()
    return {
        "half_hours_filled": result.slots,
        "first_day": None if result.first is None else result.first.isoformat(),
        "last_day": None if result.last is None else result.last.isoformat(),
    }


def _read_allowed(hass: HomeAssistant, name: str) -> str:
    """The text of a file in a folder Home Assistant allows, such as the configuration folder."""
    path = hass.config.path(name)
    if not hass.config.is_allowed_path(path):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="file_not_allowed",
            translation_placeholders={"file": name},
        )
    try:
        with open(path, encoding="utf-8-sig") as handle:  # noqa: PTH123
            return handle.read()
    except OSError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="usage_unreadable",
            translation_placeholders={"error": f"{name}: {err.strerror}"},
        ) from err


async def _rebuild_prices(call: ServiceCall) -> ServiceResponse:
    """Write the price statistics again from a day, under the revision in force each hour."""
    result = await coordinator_of_call(call).rebuilder.async_rebuild(call.data["start"])
    return {
        "hours_written": result.hours,
        "sensors": result.sensors,
        "first_day": None if result.first_day is None else result.first_day.isoformat(),
    }


def _custom(call: ServiceCall) -> TariffCoordinator:
    """The utility of your own the call names. Any other kind is refused."""
    coordinator = coordinator_of_call(call, SERVICE_CUSTOM)
    try:
        check_custom(coordinator)
    except RateChangeError as err:
        raise _refused(err) from err
    return coordinator


def _refused(err: RateChangeError) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=str(err),
        translation_placeholders={"limit": str(MAX_RATE_CHANGES)},
    )


def _applied(result: Any) -> ServiceResponse:
    return {
        "rebuilt": result.first_day is not None,
        "first_day": None if result.first_day is None else result.first_day.isoformat(),
        "hours_written": result.hours,
    }


async def _set_rates(call: ServiceCall) -> ServiceResponse:
    """Start new rates on a day. What is not given is copied from the rates in force that day."""
    coordinator = _custom(call)
    day: date = call.data.get("from") or dt_util.now().date()
    changes = {key: call.data[key] for key in (*RATE_KEYS, "periods", "tiers") if key in call.data}
    try:
        done = await async_set(coordinator, day, changes, replace_day=call.data["replace"])
        return _applied(done)
    except RateChangeError as err:
        raise _refused(err) from err


async def _remove_rates(call: ServiceCall) -> ServiceResponse:
    coordinator = _custom(call)
    try:
        return _applied(await async_remove(coordinator, call.data["from"]))
    except RateChangeError as err:
        raise _refused(err) from err


async def _get_rates(call: ServiceCall) -> ServiceResponse:
    """Every set of rates, the earliest first, and the day each starts."""
    coordinator = _custom(call)
    data = coordinator.fuel.data
    rows: list[Any] = [{"from": None, "rates": dict(data[CONF_MANUAL])}]
    rows += [{"from": day.isoformat(), "rates": rates} for day, rates in changes_of(data)]
    today = dt_util.now().date()
    answer: Any = {
        "rates": rows,
        "in_force": rates_in_force(data, today),
        "maximum": MAX_RATE_CHANGES,
    }
    return answer  # type: ignore[no-any-return]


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
        SERVICE_FIND_CHEAPEST_SLOTS,
        _find_cheapest_slots,
        schema=FIND_CHEAPEST_SLOTS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CHECK_BILL,
        _check_bill,
        schema=CHECK_BILL_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_BILL_END,
        _set_bill_end,
        schema=SET_BILL_END_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_BILL_END, _remove_bill_end, schema=REMOVE_BILL_END_SCHEMA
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
        SERVICE_GET_SOLAR_SURPLUS,
        _get_solar_surplus,
        schema=SOLAR_SURPLUS_SCHEMA,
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
        SERVICE_IMPORT_USAGE,
        _import_usage,
        schema=IMPORT_USAGE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REBUILD_PRICES,
        _rebuild_prices,
        schema=REBUILD_PRICES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    for name, handler, schema in (
        (SERVICE_SET_RATES, _set_rates, SET_RATES_SCHEMA),
        (SERVICE_REMOVE_RATES, _remove_rates, REMOVE_RATES_SCHEMA),
        (SERVICE_GET_RATES, _get_rates, GET_RATES_SCHEMA),
    ):
        hass.services.async_register(
            DOMAIN, name, handler, schema=schema, supports_response=SupportsResponse.ONLY
        )
    register_price_windows(hass, coordinator_of_call)
