"""What a device could do to cost less, worked out from its own past runs and prices.

A run is priced again as if it had started at another time of the same days, at the prices those
days had. Energy the home was selling then costs the export price it would have lost, and the rest
the import price. So a saving is one the home would have had, not a forecast. Which times are
offered depends on the kind of device: people should be up while a dryer runs, and a car can only
charge once it is plugged in.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
from statistics import fmean, median
from typing import Any

from .device_costs import Hours
from .device_runs import STEP, Run
from .device_types import Kind, Timing

HALF_HOUR = timedelta(minutes=30)
_HOUR, _DAY = timedelta(hours=1), timedelta(days=1)
_DAY_MINUTES = 24 * 60
_LEAST = 0.05  # a saving under a few cents is not worth a word
_LEAST_SHARE = 0.05  # nor is one that is a small part of what the runs cost
_RUN_LEAST = 0.01
_PLUGGED_FOR = timedelta(hours=12)  # a car or a bike is taken to stay plugged in this long
_BY_DAY = 1.3  # how much more following each day's prices has to save than one fixed time
_ENOUGH_RUNS = 3
_NIGHT = range(1, 5)  # the hours the home sleeps, 01:00 to 05:00
_NIGHTS = 10
_LEFT_ON_KWH = 0.08  # over the four hours, which is 20 W
_STANDBY_KWH = 0.002  # in an hour, 2 W: less is not worth a trip to the plug
_WEEK, _MONTH = 7, 28
_MORE = 1.25
_MORE_KWH = 0.1  # a day
_SHORT_STARTS, _SHORT_MINUTES = 24, 15
_COARSE_KWH = 0.02  # a meter that counts in bigger steps cannot show short runs
_COOLS = 1.5  # degrees Celsius an hour


@dataclass(frozen=True)
class Price:
    """One half hour: what a kWh cost to buy, what one paid when sold, and how much was sold."""

    paid: float
    sold: float = 0.0
    spare: float = 0.0  # kWh


@dataclass(frozen=True)
class Tip:
    """One thing to say about a device. `saving` is over the days looked at, None with no figure."""

    kind: str
    saving: float | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        saving = None if self.saving is None else round(self.saving, 2)
        return {"kind": self.kind, "saving": saving, **self.detail}


@dataclass(frozen=True)
class Habit:
    """What a device did: its runs and its energy, with the prices of the same days."""

    kind: Kind
    runs: Sequence[Run]
    hours: Hours
    rates: Mapping[datetime, float]
    prices: Mapping[datetime, Price]  # by the start of each half hour, in UTC
    zone: tzinfo
    now: datetime
    awake: tuple[int, int] = (6 * 60, 23 * 60)  # minutes past midnight

    @property
    def one_rate(self) -> bool:
        return len({round(price.paid, 6) for price in self.prices.values()}) < 2  # noqa: PLR2004


def advice(habit: Habit) -> list[Tip]:
    """What is worth saying, the biggest saving first. Empty when nothing can be told."""
    tips = [tip for tip in (
        _other_time(habit), _left_on(habit), _standby(habit), _uses_more(habit),
        _before_dear(habit),
    ) if tip is not None]
    if not tips and (fine := _fine(habit)) is not None:
        return [fine]
    return sorted(tips, key=lambda tip: -(tip.saving or 0.0))


# ---- Another time of day ----


def _other_time(habit: Habit) -> Tip | None:
    """One time to start that would have cost less, or the cheapest hours of each day."""
    runs = [run for run in habit.runs if run.kwh > 0]
    if habit.kind.timing is Timing.NEVER or not runs:
        return None
    costs = [_costs_at(run, habit) for run in runs]
    fixed = {
        clock: sum(_gain(run, cost.get(clock)) for run, cost in zip(runs, costs, strict=True))
        for clock in range(0, _DAY_MINUTES, 30)
    }
    best = max(fixed.values())
    clock = _nearest([at for at, gain in fixed.items() if gain >= best - _RUN_LEAST], habit)
    daily = sum(
        _gain(run, min(cost.values(), default=None)) for run, cost in zip(runs, costs, strict=True)
    )
    paid = sum(run.cost for run in runs)
    if max(best, daily) < max(_LEAST, paid * _LEAST_SHARE):
        return None
    by_day = daily > best * _BY_DAY
    moved = [
        run for run, cost in zip(runs, costs, strict=True)
        if _gain(run, min(cost.values(), default=None) if by_day else cost.get(clock)) > 0
    ]
    detail = {"count": len(moved), "of": len(runs), "paid": round(sum(r.cost for r in moved), 2)}
    if by_day:
        return Tip("cheapest_hours", daily, detail)
    return Tip("other_time", best, {
        **detail, "at": clock, "solar": _from_solar(moved, clock, habit),
        "after": habit.kind.timing is Timing.AFTER,
    })


def _gain(run: Run, cost: float | None) -> float:
    """What a run would have saved, 0 when the other time is dearer or has no price."""
    gain = 0.0 if cost is None else run.cost - cost
    return gain if gain > _RUN_LEAST else 0.0


def _starts(run: Run, habit: Habit) -> dict[int, datetime]:
    """Every half hour the run could have started at, by the minutes past midnight."""
    length, local = run.end - run.start, run.start.astimezone(habit.zone)
    midnight = datetime(local.year, local.month, local.day, tzinfo=habit.zone)
    timing, (up, down) = habit.kind.timing, habit.awake
    found = {}
    for clock in range(0, _DAY_MINUTES, 30):
        at = midnight + timedelta(minutes=clock)
        if timing is Timing.AWAKE and not _while_awake(clock, length, (up, down)):
            continue
        if timing is Timing.AFTER:
            at = at if at >= local else at + _DAY
            if at - local > _PLUGGED_FOR:
                continue
        found[clock] = at.astimezone(timezone.utc)
    return found


def _while_awake(clock: int, length: timedelta, awake: tuple[int, int]) -> bool:
    """Whether a run that starts at *clock* is over before people go to bed."""
    up, down = awake
    if up == down:
        return True  # any time
    down += _DAY_MINUTES if down < up else 0
    clock += _DAY_MINUTES if clock < up else 0
    return clock + length / timedelta(minutes=1) <= down


def _costs_at(run: Run, habit: Habit) -> dict[int, float]:
    """What the run would have cost at each time it could have started, where prices are held."""
    found = {}
    for clock, start in _starts(run, habit).items():
        slots = _slots(start, run, habit.prices)
        if slots is not None:
            found[clock] = sum(
                min(kwh, price.spare) * price.sold + max(kwh - price.spare, 0.0) * price.paid
                for kwh, price in slots
            )
    return found


def _slots(
    start: datetime, run: Run, prices: Mapping[datetime, Price]
) -> list[tuple[float, Price]] | None:
    """The run's energy, spread evenly over the half hours from *start*, with their prices."""
    length = max(run.end - run.start, STEP)
    count = -(-length // HALF_HOUR)
    found = []
    for index in range(count):
        price = prices.get(start + HALF_HOUR * index)
        if price is None:
            return None
        found.append((run.kwh * min(HALF_HOUR, length - HALF_HOUR * index) / length, price))
    return found


def _from_solar(runs: Sequence[Run], clock: int, habit: Habit) -> bool:
    """Whether most of the energy at the new time is what the home was selling."""
    spare = total = 0.0
    for run in runs:
        start = _starts(run, habit).get(clock)
        for kwh, price in (start and _slots(start, run, habit.prices)) or []:
            spare += min(kwh, price.spare)
            total += kwh
    return total > 0 and spare / total > 0.5  # noqa: PLR2004


def _nearest(clocks: Sequence[int], habit: Habit) -> int:
    """Of times that save the same, the one that changes the habit least.

    A device that is plugged in waits as short a time as it can. The others keep closest to when
    they usually run.
    """
    usual = median(_clock(run.start, habit.zone) for run in habit.runs)
    if habit.kind.timing is Timing.AFTER:
        return min(clocks, key=lambda clock: (clock - usual) % _DAY_MINUTES)
    return min(clocks, key=lambda clock: abs(clock - usual))


def _clock(moment: datetime, zone: tzinfo) -> int:
    local = moment.astimezone(zone)
    return local.hour * 60 + local.minute


def next_start(habit: Habit, ahead: Mapping[datetime, Price]) -> datetime | None:
    """The cheapest start still to come for a run of the usual length, from the prices published."""
    if not habit.runs:
        return None
    length = timedelta(seconds=median(
        (run.end - run.start).total_seconds() for run in habit.runs
    ))
    kwh = fmean(run.kwh for run in habit.runs)
    usual = Run(habit.now, habit.now + length, kwh, 0.0)
    found = {
        start: sum(used * price.paid for used, price in slots)
        for start in ahead
        if start >= habit.now
        and (habit.kind.timing is not Timing.AWAKE
             or _while_awake(_clock(start, habit.zone), length, habit.awake))
        and (slots := _slots(start, usual, ahead)) is not None
    }
    return min(found, key=lambda start: (round(found[start], 4), start)) if found else None


# ---- Left on, on standby, or using more ----


def _by_date(habit: Habit) -> dict[date, dict[int, tuple[float, float]]]:
    """The kWh and the cost of each local hour, by its day. Today is left out."""
    today = habit.now.astimezone(habit.zone).date()
    found: dict[date, dict[int, tuple[float, float]]] = {}
    for hour, kwh in habit.hours.items():
        local = hour.astimezone(habit.zone)
        if local.date() < today:
            cost = kwh * habit.rates.get(hour, 0.0)
            found.setdefault(local.date(), {})[local.hour] = (kwh, cost)
    return dict(sorted(found.items()))


def _quiet(habit: Habit) -> float:
    """What the device takes in an hour at rest: its quietest tenth of the time."""
    used = sorted(habit.hours.values())
    return used[len(used) // 10] if used else 0.0


def _left_on(habit: Habit) -> Tip | None:
    """The nights a device that nobody uses then stayed on, when it is off on others."""
    if not habit.kind.night:
        return None
    quiet, nights, cost = _quiet(habit), 0, 0.0
    held = list(_by_date(habit).values())[-_NIGHTS:]
    for day in held:
        night = [day[hour] for hour in _NIGHT if hour in day]
        used = sum(kwh for kwh, _cost in night)
        over = used - quiet * len(night)
        if over >= _LEFT_ON_KWH:
            nights += 1
            cost += sum(paid for _kwh, paid in night) * over / used
    if not 0 < nights < len(held) or cost < _LEAST:
        return None
    return Tip("left_on", cost, {"count": nights, "of": len(held)})


def _standby(habit: Habit) -> Tip | None:
    """What a device that is never off costs while it does nothing."""
    quiet = _quiet(habit)
    if not habit.kind.night or quiet < _STANDBY_KWH or not habit.rates:
        return None
    cost = quiet * 24 * _NIGHTS * fmean(habit.rates.values())
    return None if cost < _LEAST else Tip("standby", cost, {"watts": round(quiet * 1000)})


def _uses_more(habit: Habit) -> Tip | None:
    """A device that takes about the same every day and has started to take more."""
    if not habit.kind.steady:
        return None
    days = [sum(kwh for kwh, _cost in day.values()) for day in _by_date(habit).values()]
    before, lately = days[-(_MONTH + _WEEK):-_WEEK], days[-_WEEK:]
    if len(before) < _WEEK * 2:
        return None
    usual, now = median(before), fmean(lately)
    if now < usual * _MORE or now - usual < _MORE_KWH:
        return None
    price = fmean(habit.rates.values()) if habit.rates else 0.0
    return Tip("uses_more", (now - usual) * _NIGHTS * price, {
        "percent": round((now / usual - 1) * 100) if usual > 0 else None, "kwh": round(now, 2),
    })


def _before_dear(habit: Habit) -> Tip | None:
    """When the dear rate starts each day, for heating and cooling that runs through it."""
    if not habit.kind.comfort or habit.one_rate:
        return None
    middle = fmean({price.paid for price in habit.prices.values()})
    starts: dict[int, int] = {}
    for at, price in habit.prices.items():
        before = habit.prices.get(at - HALF_HOUR)
        if before is not None and before.paid <= middle < price.paid:
            clock = _clock(at, habit.zone)
            starts[clock] = starts.get(clock, 0) + 1
    days = len(habit.prices) / 48
    # The longest-kept start of a dear rate. One that moves from day to day is no habit to form.
    steady = [clock for clock, seen in starts.items() if seen >= days * 0.6]
    dear = sum(
        kwh for hour, kwh in habit.hours.items()
        if hour in habit.prices and habit.prices[hour].paid > middle
    )
    if not steady or dear < _LEFT_ON_KWH:
        return None
    return Tip("before_dear", None, {"at": min(steady)})


def _fine(habit: Habit) -> Tip | None:
    """That a device is worth leaving as it is, when enough is known to say so."""
    if habit.kind.steady:
        return Tip("steady") if len(_by_date(habit)) >= _WEEK * 3 else None
    if habit.kind.timing is Timing.NEVER or habit.one_rate or len(habit.runs) < _ENOUGH_RUNS:
        return None
    return Tip("cheap_already")


# ---- What only the five-minute readings and a thermometer show ----


def short_runs(steps: Hours, now: datetime) -> Tip | None:
    """Heating or cooling that starts and stops all day, which wears it out and uses more."""
    since = now - timedelta(days=2)
    held = {at: kwh for at, kwh in steps.items() if at >= since}
    used = sorted(kwh for kwh in held.values() if kwh > 0)
    if len(held) < _DAY / STEP or not used or used[0] > _COARSE_KWH:
        return None
    on = max(used) * 0.3
    lengths: list[int] = []
    last = None
    for at in sorted(at for at, kwh in held.items() if kwh > on):
        if last is not None and at - last == STEP:
            lengths[-1] += 1
        else:
            lengths.append(1)
        last = at
    a_day = len(lengths) / (len(held) * STEP / _DAY)
    minutes = median(lengths) * (STEP / timedelta(minutes=1)) if lengths else 0
    if a_day < _SHORT_STARTS or minutes > _SHORT_MINUTES:
        return None
    return Tip("short_runs", None, {"starts": round(a_day), "minutes": round(minutes)})


def tank_cools(
    level: Sequence[tuple[datetime, float]], heated: Iterable[tuple[datetime, datetime]],
    zone: tzinfo,
) -> Tip | None:
    """How fast a tank cools at night, when nobody draws hot water and it is not heated."""
    spans = [(start - _HOUR, end + _HOUR) for start, end in heated]
    nights: dict[date, list[tuple[datetime, float]]] = {}
    for at, value in level:
        local = at.astimezone(zone)
        if local.hour in _NIGHT and not any(start <= at <= end for start, end in spans):
            nights.setdefault(local.date(), []).append((at, value))
    drops = [
        (night[0][1] - night[-1][1]) / ((night[-1][0] - night[0][0]) / _HOUR)
        for night in nights.values() if night[-1][0] - night[0][0] >= 2 * _HOUR
    ]
    if len(drops) < _ENOUGH_RUNS or median(drops) < _COOLS:
        return None
    return Tip("tank_cools", None, {"degrees": round(median(drops), 1)})
