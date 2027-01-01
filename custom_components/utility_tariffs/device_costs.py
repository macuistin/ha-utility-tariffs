"""What each device cost, from the energy it used in each hour and what the home paid then.

In each half hour the home runs on solar, the battery and the grid, in shares the meters give. Every
device that ran then gets the same shares: solar is free, grid energy costs the price in force, and
battery energy costs what the energy that filled the battery cost (`Pool`). What the battery gave
beyond what it was seen to take in has no known cost: it counts as free, and `Use.unpriced` says how
much there was. Home Assistant keeps a
device's energy by the hour, so the half hours of an hour are added first (`Cell`).

With no meter for the whole home, the home is taken to have used what it bought and what the battery
gave. What the devices counted beyond that came from neither, so it is free (`_with_unbought`), and
what they did not count is the rest of the home, as with a meter.

The money is never made or lost: what the grid energy cost is the home's cost, what is still in the
battery and what the battery sold. The standing charge and what selling paid belong to no device.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from utility_tariffs_lib.tariff import SlotDay
from utility_tariffs_lib.tariff.defaults import SLOT_SECONDS

SOLAR, BATTERY, GRID_CHEAP, GRID_DEAR = "solar", "battery", "grid_cheap", "grid_dear"
SOURCES = (SOLAR, BATTERY, GRID_CHEAP, GRID_DEAR)
_SLOT = timedelta(seconds=SLOT_SECONDS)
# Two meters that count in steps can put one use in neighbouring half hours, up to this many kWh.
_STEP_KWH = 0.2
_LOSS_FLOOR = 0.6  # a battery that seems to give back less than this has a meter that missed energy
_EVEN = 1e-9


@dataclass(frozen=True)
class Kit:
    """What the home's meters can tell, from the options and the whole history."""

    house: bool = True  # a meter for the whole home is set
    battery: bool = False  # a battery meter is set
    charge_meter: bool = False  # what goes into the battery is measured


@dataclass(frozen=True)
class DayPrices:
    """The all-in import price of each half hour of a day, or None where none is held."""

    paid: Sequence[float | None]  # at the energy bought
    without: Sequence[float | None]  # had every kWh the home used been bought


@dataclass
class Pool:
    """The energy in the battery and what it cost. What comes out costs the average."""

    kept: float = 1.0  # the share of the energy put in that comes out again
    capacity: float | None = None  # kWh the battery can hold
    kwh: float = 0.0
    cost: float = 0.0

    def put(self, kwh: float, cost: float) -> None:
        self.kwh += kwh * self.kept
        self.cost += cost
        if self.capacity is not None:
            self.kwh = min(self.kwh, self.capacity)

    def beyond(self, kwh: float) -> float:
        """How much of *kwh* taken out the pool never saw go in."""
        return max(kwh - self.kwh, 0.0)

    def take(self, kwh: float) -> float:
        """What *kwh* taken out cost. Energy the pool never saw go in is counted as free."""
        if kwh <= 0 or self.kwh <= 0:
            return 0.0
        cost = self.cost * min(kwh / self.kwh, 1.0)
        self.kwh = max(self.kwh - kwh, 0.0)
        self.cost -= cost
        return cost


@dataclass
class Use:
    """Energy by where it came from: the kWh and what they cost."""

    kwh: dict[str, float] = field(default_factory=lambda: dict.fromkeys(SOURCES, 0.0))
    cost: dict[str, float] = field(default_factory=lambda: dict.fromkeys(SOURCES, 0.0))
    without: float = 0.0  # what the same energy costs bought from the grid
    unpriced: float = 0.0  # kWh of the battery's whose cost is not known, counted as free

    @property
    def total_kwh(self) -> float:
        return sum(self.kwh.values())

    @property
    def total_cost(self) -> float:
        return sum(self.cost.values())

    def add(self, other: Use, share: float = 1.0) -> None:
        for source in SOURCES:
            self.kwh[source] += other.kwh[source] * share
            self.cost[source] += other.cost[source] * share
        self.without += other.without * share
        self.unpriced += other.unpriced * share

    def book(self, source: str, kwh: float, cost: float = 0.0) -> None:
        self.kwh[source] += kwh
        self.cost[source] += cost


@dataclass
class Cell:
    """The part of one hour that falls on one local day."""

    hour: datetime  # the top of the hour, UTC
    local_hour: int
    home: Use = field(default_factory=Use)
    seconds: int = 0
    prices: list[float] = field(default_factory=list)

    @property
    def share(self) -> float:
        """The part of the hour the cell covers."""
        return self.seconds / 3600

    @property
    def price(self) -> float:
        """The average price of the cell's slots, for a home with no meter of its own."""
        return sum(self.prices) / len(self.prices) if self.prices else 0.0


@dataclass
class HomeDay:
    """One day of the home: its hours, and the energy money that is in no hour."""

    day: date
    cells: list[Cell]
    grid: float = 0.0  # what the energy bought cost
    stored: float = 0.0  # put into the battery less taken out of it, in money
    battery_sold: float = 0.0  # the cost of battery energy that left the home
    one_rate: bool = True


@dataclass
class _Slot:
    """One slot of the day, split by where the home's energy came from."""

    at: datetime
    seconds: int
    price: float
    without: float
    dear: bool
    solar: float
    battery: float
    grid: float
    outside: float  # bought and used beyond what the home's meter saw
    stored_grid: float
    stored_solar: float
    sold: float  # taken out of the battery and not used in the home


def pool_of(days: Sequence[SlotDay], capacity: float | None) -> Pool:
    """An empty battery that gives back the share of its energy it gave back over the days held."""
    put = sum(day.total("battery_charge") for day in days)
    out = sum(day.total("battery_discharge") for day in days)
    kept = min(max(out / put, _LOSS_FLOOR), 1.0) if put > 0 and out > 0 else 1.0
    return Pool(kept, capacity)


def home_day(day: SlotDay, prices: DayPrices, kit: Kit, pool: Pool) -> HomeDay | None:
    """The day's hours with what the home's energy cost, or None while a price it needs is missing.

    *pool* is the battery at the start of the day, and is left as it is at the end.
    """
    bought = day.flows["import"]
    if any(kwh and price is None for kwh, price in zip(bought, prices.paid, strict=True)):
        return None
    slots = list(_slots(day, prices, kit))
    _join_steps(slots)
    found = HomeDay(day.day, [], one_rate=len(_distinct(prices.paid)) < 2)
    cells: dict[datetime, Cell] = {}
    for slot in slots:
        hour = slot.at.replace(minute=0, second=0, microsecond=0)
        cell = cells.setdefault(hour, Cell(hour, slot.at.astimezone(day.tz).hour))
        _book(found, cell, slot, pool)
    found.cells = list(cells.values())
    return found


def _distinct(prices: Sequence[float | None]) -> list[float]:
    return sorted({round(price, 6) for price in prices if price is not None})


def _slots(day: SlotDay, prices: DayPrices, kit: Kit) -> Iterator[_Slot]:
    flows, begin = day.flows, day.start.astimezone(timezone.utc)
    length = timedelta(seconds=day.slot_seconds)
    levels = _distinct(prices.paid)
    middle = sum(levels) / len(levels) if levels else 0.0
    house = _house(day)
    for index in range(day.slot_count):
        price = prices.paid[index] or 0.0
        without = prices.without[index]
        bought, out = flows["import"][index], flows["battery_discharge"][index]
        used, put = house[index], flows["battery_charge"][index]
        battery = min(out, used)
        grid = min(bought, used - battery)
        left = bought - grid
        into = left if kit.battery and not kit.charge_meter else min(left, put)
        yield _Slot(
            begin + length * index, day.slot_seconds, price, price if without is None else without,
            price > middle + _EVEN, used - battery - grid, battery, grid, left - into,
            into, max(put - into, 0.0), out - battery,
        )


def _house(day: SlotDay) -> Sequence[float]:
    """The home's use in each half hour. A day its meter did not record has what the grid and the
    battery gave, as solar cannot be told."""
    house = day.loads.get("house", ())
    if any(house):
        return house
    flows = day.flows
    return [
        max(bought + out - put, 0.0)
        for bought, out, put in zip(
            flows["import"], flows["battery_discharge"], flows["battery_charge"], strict=True
        )
    ]


def _join_steps(slots: Sequence[_Slot]) -> None:
    """Undo a use and its supply counted in neighbouring half hours.

    The use then looks like solar and the supply like energy the home's meter missed. Only a small
    amount is joined, so a large load wired outside the home's meter stays as it is.
    """
    for index, slot in enumerate(slots):
        for near in (index - 1, index + 1):
            if not 0 <= near < len(slots) or slot.outside > _STEP_KWH:
                continue
            other = slots[near]
            moved = min(slot.outside, other.solar)
            if moved > 0:
                slot.outside -= moved
                other.solar -= moved
                slot.grid += moved


def _book(found: HomeDay, cell: Cell, slot: _Slot, pool: Pool) -> None:
    grid = slot.grid + slot.outside
    before = pool.cost
    into = slot.stored_grid * slot.price
    pool.put(slot.stored_grid + slot.stored_solar, into)
    out = slot.battery + slot.sold
    beyond = pool.beyond(out)
    drawn = pool.take(out)
    used = drawn * slot.battery / out if out > 0 else 0.0
    cell.home.book(SOLAR, slot.solar)
    cell.home.book(BATTERY, slot.battery, used)
    cell.home.unpriced += beyond * slot.battery / out if out > 0 else 0.0
    cell.home.book(GRID_DEAR if slot.dear else GRID_CHEAP, grid, grid * slot.price)
    cell.home.without += (slot.solar + slot.battery + grid) * slot.without
    cell.seconds += slot.seconds
    cell.prices.append(slot.price)
    found.grid += grid * slot.price + into
    found.stored += pool.cost - before
    found.battery_sold += drawn - used


@dataclass
class Tally:
    """One device, or the rest of the home, over a range."""

    use: Use = field(default_factory=Use)
    hours: list[float] = field(default_factory=lambda: [0.0] * 24)  # kWh in each hour of the day


@dataclass
class Bar:
    """One bar of the chart: an hour, a day or a bill."""

    name: str
    at: int  # its place from the left, counting from 0
    home: Use = field(default_factory=Use)
    devices: dict[str, float] = field(default_factory=dict)  # what each device cost


@dataclass
class Split:
    """What each device cost over a range, and the rest of the home."""

    home: Use = field(default_factory=Use)
    rest: Tally = field(default_factory=Tally)
    devices: dict[str, Tally] = field(default_factory=dict)
    bars: list[Bar] = field(default_factory=list)


type Hours = Mapping[datetime, float]  # the kWh a device used in each hour, by its start in UTC


def split(
    named: Iterable[tuple[tuple[str, int], Cell]], devices: Mapping[str, Hours], kit: Kit
) -> Split:
    """Share each hour between the devices. Each cell comes with the bar it is in."""
    found = Split(devices={device: Tally() for device in devices})
    for (name, at), cell in named:
        if not found.bars or found.bars[-1].at != at:
            found.bars.append(Bar(name, at))
        used = {
            device: hours[cell.hour] * cell.share
            for device, hours in devices.items() if hours.get(cell.hour)
        }
        home = cell.home if kit.house else _with_unbought(cell, sum(used.values()))
        _share(found, cell, used, home)
    return found


def _share(found: Split, cell: Cell, used: Mapping[str, float], home: Use) -> None:
    """Every device gets the home's own mix. Devices that seem to have used more than the home
    share what the home used, so what is listed never costs more than was paid."""
    bar, known = found.bars[-1], sum(used.values())
    whole = max(home.total_kwh, known)
    found.home.add(home)
    bar.home.add(home)
    for device, kwh in used.items():
        _give(found.devices[device], cell, home, kwh / whole)
        bar.devices[device] = bar.devices.get(device, 0.0) + home.total_cost * kwh / whole
    _give(found.rest, cell, home, 1 - known / whole if whole > 0 else 0.0)


def _give(tally: Tally, cell: Cell, use: Use, share: float) -> None:
    tally.use.add(use, share)
    tally.hours[cell.local_hour] += use.total_kwh * share


def _with_unbought(cell: Cell, known: float) -> Use:
    """With no meter for the whole home, the energy the home bought and what the devices used beyond
    it, which was not bought and shows as solar."""
    supplied = cell.home.total_kwh
    beyond = max(known - supplied, 0.0)
    mix = Use()
    mix.add(cell.home)
    mix.book(SOLAR, beyond)
    mix.without += beyond * (cell.home.without / supplied if supplied > 0 else cell.price)
    return mix


def apart(
    devices: Mapping[str, Hours], inside: Mapping[str, str]
) -> dict[str, dict[datetime, float]]:
    """Each device without what the devices measured inside it used, so nothing counts twice."""
    found = {device: dict(hours) for device, hours in devices.items()}
    for inner, hours in devices.items():
        outer = found.get(inside.get(inner, ""))
        if outer is None:
            continue
        for hour, kwh in hours.items():
            if hour in outer:
                outer[hour] = max(outer[hour] - kwh, 0.0)
    return found


def holders(inside: Mapping[str, str], shown: Iterable[str]) -> dict[str, str]:
    """The nearest shown device each shown one is measured inside, passing over hidden ones."""
    kept = set(shown)
    found = {}
    for device in kept:
        seen, outer = {device}, inside.get(device)
        while outer is not None and outer not in kept and outer not in seen:
            seen.add(outer)
            outer = inside.get(outer)
        if outer in kept and outer != device:
            found[device] = outer
    return found


def to_cents(values: Mapping[str, float], total: float) -> dict[str, float]:
    """The values rounded so they add up to *total*, the largest taking what rounding leaves."""
    rounded = {name: round(value, 2) for name, value in values.items()}
    if rounded:
        largest = max(rounded, key=lambda name: rounded[name])
        rounded[largest] = round(rounded[largest] + total - sum(rounded.values()), 2)
    return rounded
