"""What each device cost today, over seven days, over a bill or over a year, for the dashboard.

The home's hours come from the recorded half hours, and each device's from the statistics Home
Assistant keeps for it, so past costs reach back as far as both do. The days before yesterday no
longer change, so they are read once an hour. The last two are read each time from the five-minute
statistics, which are only minutes behind.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Literal

from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.helpers.recorder import get_instance
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import MissingSeries, RevisedBill
from utility_tariffs_lib.tariff.slots import local_midnight

from .bill_lines import line_amounts, pieces_of
from .board import BillBook, home_of
from .const import (
    CONF_BATTERY_CAPACITY,
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_HOUSE_ENERGY,
    CONF_MAX_METER_KW,
)
from .device_cars import use_of
from .device_costs import (
    SOLAR,
    SOURCES,
    Cell,
    HomeDay,
    Hours,
    Kit,
    Pool,
    Split,
    Tally,
    apart,
    holders,
    home_day,
    pool_of,
    split,
    to_cents,
)
from .device_looks import CarParts
from .device_prefs import Device
from .device_prices import DayPricer
from .device_runs import Run, hour_rates, runs_of
from .past_bills import Home, kinds_of, rows_in, sold_in, span_of
from .priced import revised_bill_now
from .units import MAX_RISE_PER_HOUR, STATISTIC_UNITS

if TYPE_CHECKING:
    from .coordinator import TariffCoordinator, TariffData

TODAY, WEEK, BILL, YEAR = "today", "week", "bill", "year"
RANGES = (TODAY, WEEK, BILL, YEAR)
YEAR_BILLS = 12
_HOUR = timedelta(hours=1)
type Fleets = Mapping[str, Sequence[CarParts]]  # the cars that charge at each charger
RUN_DAYS = 10  # Home Assistant keeps the five-minute statistics this long unless told otherwise
_FRESH_DAYS = 2  # today and yesterday, whose last hour may not be in the statistics yet


@dataclass(frozen=True)
class Range:
    """The days asked for, with what their bills say."""

    first: date
    last: date
    bills: Sequence[tuple[date, date]] = ()  # one bar each, for a range of several bills
    total: float | None = None  # what those days added to the bills, None while a price is awaited
    sold: float = 0.0
    hourly: bool = False
    slots: int = 1  # how many bars the whole range has, those to come included


@dataclass
class DeviceBook:
    """The home's priced hours and the devices' past hours of one tariff, kept between requests."""

    _mark: tuple[Any, ...] = ()
    _data: TariffData | None = None  # held, so that its identity cannot be another's
    _past: list[HomeDay] = field(default_factory=list)
    _pool: Pool = field(default_factory=Pool)
    _kit: Kit = field(default_factory=Kit)
    _hours_mark: tuple[Any, ...] = ()
    _hours: dict[str, dict[datetime, float]] = field(default_factory=dict)

    def days(self, home: Home, now: datetime) -> list[HomeDay]:
        """Every recorded day that can be priced, the oldest first."""
        today = now.astimezone(home.data.definition.timezone).date()
        held = home.history.between(date.min, today)
        before = [day for day in held if day.day < today]
        mark = (today, len(before), *(
            sum(day.total(name) for day in before)
            for name in ("import", "house", "battery_charge", "battery_discharge")
        ))
        pricer = DayPricer(home.history, home.data, home.options, today)
        if home.data is not self._data or mark != self._mark:
            capacity = home.options.get(CONF_BATTERY_CAPACITY)
            self._pool = pool_of(before, float(capacity) if capacity else None)
            self._kit, self._past = _kit(home.options), []
            for day in before:
                found = home_day(day, pricer.prices(day), self._kit, self._pool)
                if found is not None:
                    self._past.append(found)
            self._data, self._mark = home.data, mark
        pool = replace(self._pool)
        now_day = [
            home_day(day, pricer.prices(day), self._kit, pool) for day in held if day.day == today
        ]
        return [*self._past, *(day for day in now_day if day is not None)]

    @property
    def kit(self) -> Kit:
        return self._kit

    async def hours(
        self, coordinator: TariffCoordinator, devices: Sequence[str], first: date, now: datetime
    ) -> dict[str, dict[datetime, float]]:
        """The kWh each device used in each hour since *first*."""
        zone = coordinator.data.definition.timezone
        today = now.astimezone(zone).date()
        start, fresh = (_top(local_midnight(day, zone)) for day in (
            first, today - timedelta(days=_FRESH_DAYS - 1)
        ))
        mark = (tuple(devices), start, _top(now))
        if mark != self._hours_mark:
            self._hours = {} if start >= fresh else await _read(
                coordinator, devices, (start, fresh), "hour"
            )
            self._hours_mark = mark
        by_hour = await _read(coordinator, devices, (fresh, now), "hour")
        by_minutes = await _read(coordinator, devices, (fresh, now), "5minute")
        return {
            device: {
                # An hour is written once it is over, and is whole. Until then the minutes stand in.
                **by_minutes.get(device, {}), **self._hours.get(device, {}),
                **by_hour.get(device, {}),
            }
            for device in devices
        }


def _kit(options: Mapping[str, Any]) -> Kit:
    charge = bool(options.get(CONF_BATTERY_CHARGE_ENERGY))
    return Kit(
        house=bool(options.get(CONF_HOUSE_ENERGY)),
        battery=charge or bool(options.get(CONF_BATTERY_DISCHARGE_ENERGY)),
        charge_meter=charge,
    )


def _most(coordinator: TariffCoordinator) -> float:
    """More kWh than this in an hour is a jump in a sensor and not use."""
    return float(coordinator.fuel.options.get(CONF_MAX_METER_KW, MAX_RISE_PER_HOUR["kWh"]))


def _top(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


async def _read(
    coordinator: TariffCoordinator, devices: Sequence[str], span: tuple[datetime, datetime],
    period: Literal["5minute", "hour"],
) -> dict[str, dict[datetime, float]]:
    """The kWh of each device by the hour, from the statistics Home Assistant keeps."""
    return {
        device: _by_hour(steps)
        for device, steps in (await _steps(coordinator, devices, span, period)).items()
    }


def _by_hour(steps: Hours) -> dict[datetime, float]:
    hours: dict[datetime, float] = {}
    for moment, kwh in steps.items():
        hours[_top(moment)] = hours.get(_top(moment), 0.0) + kwh
    return hours


async def _steps(
    coordinator: TariffCoordinator, devices: Sequence[str], span: tuple[datetime, datetime],
    period: Literal["5minute", "hour"],
) -> dict[str, dict[datetime, float]]:
    """The kWh of each device in each step of the statistics."""
    hass, most = coordinator.hass, _most(coordinator)
    if not devices or "recorder" not in hass.config.components:
        return {}
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, *span, set(devices), period, STATISTIC_UNITS["kWh"],
        {"change"},
    )
    found: dict[str, dict[datetime, float]] = {}
    for device, changes in rows.items():
        steps = found.setdefault(device, {})
        for row in changes:
            kwh = row.get("change")
            if kwh is None or not 0 <= kwh <= most:
                continue  # a reset or a jump
            steps[datetime.fromtimestamp(row["start"], timezone.utc)] = float(kwh)
    return found


def range_of(
    coordinator: TariffCoordinator, home: Home, book: BillBook, asked: tuple[str, date | None]
) -> Range | None:
    """The days of the range asked for, or None when the history holds none of it.

    A bill is asked for by its last day, and is the bill so far with none given.
    """
    kind, end = asked
    today = dt_util.now().astimezone(home.data.definition.timezone).date()
    if kind == YEAR:
        return _bills(book.bills[-YEAR_BILLS:])
    if kind == BILL and end is not None:
        return _bills([bill for bill in book.bills if bill["end"] == end.isoformat()], alone=True)
    bill = revised_bill_now(coordinator)
    if kind == BILL:
        return None if bill is None else _bill_so_far(bill)
    return _recent(home, book, (today - timedelta(days=6 if kind == WEEK else 0), today))


def _recent(home: Home, book: BillBook, span: tuple[date, date]) -> Range:
    """Today, or the last seven days, whichever bills they are in."""
    first, today = span
    try:
        rows = rows_in(home, (today - timedelta(days=6), today), book.week)
    except MissingSeries:
        rows = []  # the published prices are not read yet
    rows = [row for row in rows if row["date"] >= first.isoformat()]
    held = [day for day in home.history.between(first, today) if day.coverage > 0]
    hourly = first == today
    return Range(
        first, today, (),
        sum(row["total"] for row in rows) if held and len(rows) == len(held) else None,
        sum(row["sold"] for row in rows), hourly, 24 if hourly else 7,
    )


def _bill_so_far(bill: RevisedBill) -> Range:
    (first, last), pieces = span_of(bill), pieces_of(bill)
    lines = {name: float(amount) for name, amount in line_amounts(pieces).items()}
    return Range(
        first, last, (), None if bill.unpriced else float(bill.total),
        sold_in(lines, kinds_of(pieces)), slots=(bill.latest.next_first_day - first).days,
    )


def _bills(bills: Sequence[Mapping[str, Any]], *, alone: bool = False) -> Range | None:
    if not bills:
        return None
    spans = [(date.fromisoformat(b["start"]), date.fromisoformat(b["end"])) for b in bills]
    first, last = spans[0][0], spans[-1][1]
    return Range(
        first, last, () if alone else spans,
        None if any(bill["waiting"] for bill in bills) else sum(bill["total"] for bill in bills),
        sum(bill["sold"] for bill in bills), slots=(last - first).days + 1 if alone else len(bills),
    )


def _named(days: Sequence[HomeDay], span: Range) -> Iterator[tuple[tuple[str, int], Cell]]:
    """Each hour of the days with the name and the place of the bar it is in."""
    for day in days:
        bar = (day.day.isoformat(), (day.day - span.first).days)
        for index, (first, last) in enumerate(span.bills):
            if first <= day.day <= last:
                bar = (last.isoformat(), index)
        for cell in day.cells:
            yield (str(cell.local_hour), cell.local_hour) if span.hourly else bar, cell


def answer(days: Sequence[HomeDay], span: Range, found: Split, kit: Kit) -> dict[str, Any]:
    """The range as the card shows it. The money is rounded so that what is listed adds up."""
    costs = {name: round(tally.use.total_cost, 2) for name, tally in found.devices.items()}
    listed = round(sum(costs.values()), 2)
    total = round(found.home.total_cost, 2)
    count = max(len(days), 1)
    return {
        "first": span.first.isoformat(), "last": span.last.isoformat(), "slots": span.slots,
        "days": len(days), "house": kit.house, "one_rate": all(day.one_rate for day in days),
        "cost": total, "kwh": round(found.home.total_kwh, 3),
        "without": round(found.home.without, 2), "unpriced": round(found.home.unpriced, 3),
        "devices": [
            {"id": name, **_tally(tally, costs[name], count)}
            for name, tally in found.devices.items()
        ],
        "rest": _tally(found.rest, round(total - listed, 2), count),
        "bars": [
            {
                "name": bar.name, "at": bar.at, "cost": round(bar.home.total_cost, 4),
                "devices": {name: round(cost, 4) for name, cost in bar.devices.items()},
            }
            for bar in found.bars
        ],
        "bill": _bill(days, span, total),
    }


def _bill(days: Sequence[HomeDay], span: Range, home: float) -> dict[str, float] | None:
    """How the home's cost becomes the bill. What is left over is the bill's other charges."""
    if span.total is None:
        return None
    stored = round(sum(day.stored for day in days), 2)
    battery_sold = round(sum(day.battery_sold for day in days), 2)
    total, sold = round(span.total, 2), round(span.sold, 2)
    return {
        "total": total, "sold": sold, "stored": stored, "battery_sold": battery_sold,
        "other": round(total + sold - home - stored - battery_sold, 2),
    }


def _tally(tally: Tally, cost: float, days: int) -> dict[str, Any]:
    use = tally.use
    paid = {name: use.cost[name] for name in SOURCES if name != SOLAR and use.kwh[name] > 0}
    costs = to_cents(paid, cost)
    return {
        "kwh": round(use.total_kwh, 3), "cost": cost, "without": round(use.without, 2),
        "unpriced": round(use.unpriced, 3),
        "sources": [
            {"from": name, "kwh": round(use.kwh[name], 3), "cost": costs.get(name, 0.0)}
            for name in SOURCES if use.kwh[name] > 0
        ],
        "hours": [round(kwh / days, 4) for kwh in tally.hours],
    }


async def device_costs(
    coordinator: TariffCoordinator, devices: Sequence[Device], asked: tuple[str, date | None],
    fleets: Fleets | None = None,
) -> dict[str, Any] | None:
    """What each device shown cost over the range asked for, or None when nothing is recorded.

    A charger named in *fleets* also has what each of its cars took and cost.
    """
    home = home_of(coordinator)
    if home is None:
        return None
    async with coordinator.held("device_lock", asyncio.Lock):
        result = await _costs(coordinator, home, (devices, fleets or {}), asked)
    if result is None:
        return None
    names = {device.id: device.name for device in devices}
    for row in result["devices"]:
        row["name"] = names[row["id"]]
    bills = coordinator.held("bill_book", BillBook).bills
    return {**result, "range": asked[0], "bills": [bill["end"] for bill in bills]}


async def _costs(
    coordinator: TariffCoordinator, home: Home, listed: tuple[Sequence[Device], Fleets],
    asked: tuple[str, date | None],
) -> dict[str, Any] | None:
    devices, fleets = listed
    run, now = coordinator.hass.async_add_executor_job, dt_util.now()
    bills = coordinator.held("bill_book", BillBook)
    book = coordinator.held("device_book", DeviceBook)
    await run(bills.read, home)
    span = range_of(coordinator, home, bills, asked)
    held = home.history.between(date.min, date.max)
    if span is None or not held:
        return None
    days = [day for day in await run(book.days, home, now) if span.first <= day.day <= span.last]
    if len(days) < sum(span.first <= day.day <= span.last for day in held):
        span = replace(span, total=None)  # a day waits for its prices, so the parts cannot add up
    shown, inside = _shown(devices)
    hours = await book.hours(coordinator, shown, held[0].day, now)
    result = await run(_work_out, days, span, (hours, inside), book.kit)
    await _add_cars(coordinator, result, fleets, (days, apart(hours, inside), book.kit))
    return result


async def _add_cars(
    coordinator: TariffCoordinator, result: dict[str, Any], fleets: Fleets,
    worked: tuple[Sequence[HomeDay], Mapping[str, Hours], Kit],
) -> None:
    """Give each charger's row what each of its cars took, and what went into no car we know."""
    days, hours, kit = worked
    if not fleets or not days:
        return
    cells = [cell for day in days for cell in day.cells]
    span = cells[0].hour - _HOUR, cells[-1].hour + _HOUR * 2
    every = [car for cars in fleets.values() for car in cars]
    levels = await levels_of(coordinator, [car.id for car in every], span, "hour")
    went = await driven(coordinator, [car.odometer for car in every if car.odometer], span)
    rates = hour_rates(cells, hours)
    for row in result["devices"]:
        cars = fleets.get(row["id"], ())
        mine = {car.id: levels.get(car.id, []) for car in cars}
        used = use_of(mine, hours.get(row["id"], {}), rates, mine)
        row["cars"] = [
            {"id": car.id, "kwh": round(used[car.id].kwh, 3), "cost": round(used[car.id].cost, 2),
             "driven": round(went.get(car.odometer or "", 0.0)),
             "unit": _unit_of(coordinator, car.odometer)}
            for car in cars
        ]


def _unit_of(coordinator: TariffCoordinator, odometer: str | None) -> str:
    state = coordinator.hass.states.get(odometer) if odometer else None
    return "km" if state is None else str(state.attributes.get("unit_of_measurement", "km"))


def _shown(devices: Sequence[Device]) -> tuple[list[str], dict[str, str]]:
    """The devices with a cost of their own, and which of them is measured inside which."""
    shown = [device.id for device in devices if not device.hidden]
    return shown, holders({d.id: d.inside for d in devices if d.inside}, shown)


async def device_runs(
    coordinator: TariffCoordinator, devices: Sequence[Device], wanted: Sequence[str]
) -> dict[str, list[Run]]:
    """The finished runs of the last days of each device *wanted* that is shown."""
    home = home_of(coordinator)
    if home is None:
        return {}
    async with coordinator.held("device_lock", asyncio.Lock):
        return await _runs(coordinator, home, devices, wanted)


async def _runs(
    coordinator: TariffCoordinator, home: Home, devices: Sequence[Device], wanted: Sequence[str],
) -> dict[str, list[Run]]:
    traces = await traces_of(coordinator, home, devices)
    return {name: traces.runs(name) for name in wanted if name in traces.steps}


@dataclass(frozen=True)
class Traces:
    """What each device shown took in each five minutes of the last days, and what a kWh cost."""

    steps: Mapping[str, Hours]
    rates: Mapping[datetime, float]
    now: datetime

    def runs(self, device: str) -> list[Run]:
        return runs_of(self.steps.get(device, {}), self.rates, self.now)


async def traces_of(
    coordinator: TariffCoordinator, home: Home, devices: Sequence[Device]
) -> Traces:
    """Read the five-minute statistics. The caller holds the lock of the devices."""
    now, book = dt_util.utcnow(), coordinator.held("device_book", DeviceBook)
    since = _top(now) - timedelta(days=RUN_DAYS)
    days = await coordinator.hass.async_add_executor_job(book.days, home, now)
    shown, inside = _shown(devices)
    steps = apart(await _steps(coordinator, shown, (since, now), "5minute"), inside)
    cells = [cell for day in days for cell in day.cells if cell.hour >= since]
    rates = hour_rates(cells, {name: _by_hour(found) for name, found in steps.items()})
    return Traces(steps, rates, now)


async def past_hours(
    coordinator: TariffCoordinator, home: Home, devices: Sequence[Device], since: datetime
) -> tuple[dict[str, dict[datetime, float]], dict[datetime, float]]:
    """What each device shown took in each hour from *since*, and what a kWh cost in each."""
    now, book = dt_util.now(), coordinator.held("device_book", DeviceBook)
    days = await coordinator.hass.async_add_executor_job(book.days, home, now)
    held = home.history.between(date.min, date.max)
    shown, inside = _shown(devices)
    read = await book.hours(coordinator, shown, held[0].day, now)
    hours = {
        device: {hour: kwh for hour, kwh in found.items() if hour >= since}
        for device, found in apart(read, inside).items()
    }
    cells = [cell for day in days for cell in day.cells if cell.hour >= since]
    return hours, hour_rates(cells, hours)


async def levels_of(
    coordinator: TariffCoordinator, sensors: Sequence[str], span: tuple[datetime, datetime],
    period: Literal["5minute", "hour"],
) -> dict[str, list[tuple[datetime, float]]]:
    """The average of each battery level or temperature in each step of the statistics."""
    hass = coordinator.hass
    if not sensors or "recorder" not in hass.config.components:
        return {}
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, *span, set(sensors), period, None, {"mean"},
    )
    return {
        sensor: [
            (datetime.fromtimestamp(row["start"], timezone.utc), float(mean))
            for row in found if (mean := row.get("mean")) is not None
        ]
        for sensor, found in rows.items()
    }


async def driven(
    coordinator: TariffCoordinator, odometers: Sequence[str], span: tuple[datetime, datetime]
) -> dict[str, float]:
    """How far each odometer went over a range, in its own unit."""
    hass = coordinator.hass
    if not odometers or "recorder" not in hass.config.components:
        return {}
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, *span, set(odometers), "day", None, {"mean", "change"},
    )
    found = {}
    for sensor, days in rows.items():
        means = [mean for day in days if (mean := day.get("mean")) is not None]
        moved = [change for day in days if (change := day.get("change")) is not None]
        found[sensor] = sum(moved) if moved else means[-1] - means[0] if means else 0.0
    return found


def _work_out(
    days: Sequence[HomeDay], span: Range, devices: tuple[Mapping[str, Hours], Mapping[str, str]],
    kit: Kit,
) -> dict[str, Any]:
    return answer(days, span, split(_named(days, span), apart(*devices), kit), kit)
