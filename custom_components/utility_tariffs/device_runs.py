"""When each device ran, and what each run cost: one wash, one charge, one dinner.

A run is found in the energy the device counted in each five minutes. It starts with the first use
above what the device always takes, and ends when half an hour passes with none. The cost is the
device's part of each hour it ran in, so a run costs what the same hours cost in `device_costs`.

A device that is never still for half an hour has no runs. One that starts by itself all day, such
as a fridge, has none worth naming either.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .device_costs import Cell, Hours, Kit

STEP = timedelta(minutes=5)
REST = timedelta(minutes=30)  # a wash or a dish cycle pauses for less than this
_IDLE_KWH = 0.002  # in five minutes, which is 24 W: a clock, a light or a pump on standby
_STANDBY_SHARE = 0.2  # the device is taken to be idle in its quietest fifth of the time
_ABOVE_STANDBY = 2.0
_LEAST_KWH = 0.03
_ONE_TICK = 1.5  # a run is more than one tick of a meter that counts in big steps
_LONGEST = timedelta(days=1)
_MOST_A_DAY = 8  # more than this is a device that switches itself, such as a fridge


@dataclass(frozen=True)
class Run:
    """One time a device ran."""

    start: datetime
    end: datetime
    kwh: float
    cost: float


def hour_rates(
    cells: Iterable[Cell], devices: Mapping[str, Hours], kit: Kit
) -> dict[datetime, float]:
    """What a kWh cost any device in each hour: the home's own mix, as `split` shares it."""
    cost: dict[datetime, float] = {}
    kwh: dict[datetime, float] = {}
    for cell in cells:
        known = sum(hours.get(cell.hour, 0.0) for hours in devices.values()) * cell.share
        whole = max(cell.home.total_kwh, known) if kit.house else cell.share
        paid = cell.home.total_cost if kit.house else cell.price * cell.share
        cost[cell.hour] = cost.get(cell.hour, 0.0) + paid
        kwh[cell.hour] = kwh.get(cell.hour, 0.0) + whole
    return {hour: cost[hour] / kwh[hour] for hour in cost if kwh[hour] > 0}


def runs_of(
    steps: Mapping[datetime, float], rates: Mapping[datetime, float], now: datetime
) -> list[Run]:
    """The device's finished runs, the oldest first. A run in an hour with no price is left out."""
    spans = spans_of(steps, now)
    if not spans or len(spans) > _MOST_A_DAY * max((now - min(steps)) / timedelta(days=1), 1.0):
        return []
    priced = (_priced(span, steps, rates) for span in spans)
    return [run for run in priced if run is not None]


def spans_of(
    steps: Mapping[datetime, float], now: datetime, *, finished: bool = True
) -> list[tuple[datetime, datetime]]:
    """The start and the end of each run, by when the device rested before and after it.

    With *finished* off, one that is not over yet and one that began before the first reading are
    given too.
    """
    if not steps:
        return []
    tick = min((kwh for kwh in steps.values() if kwh > 0), default=0.0)
    joined = _joined(steps, _idle(steps))
    if not finished:
        return joined
    begun = min(steps) + REST  # an earlier start could have been before the first reading
    least = max(_LEAST_KWH, tick * _ONE_TICK)
    return [
        (start, end) for start, end in joined
        if start >= begun and now - end >= REST and end - start <= _LONGEST
        and _used((start, end), steps) >= least
    ]


def _joined(steps: Mapping[datetime, float], idle: float) -> list[tuple[datetime, datetime]]:
    """Every stretch of use, a short rest within it included."""
    joined: list[tuple[datetime, datetime]] = []
    for moment in sorted(moment for moment, kwh in steps.items() if kwh > idle):
        if joined and moment - joined[-1][1] < REST:
            joined[-1] = (joined[-1][0], moment + STEP)
        else:
            joined.append((moment, moment + STEP))
    return joined


def _idle(steps: Mapping[datetime, float]) -> float:
    """The most a resting device takes in five minutes."""
    ordered = sorted(steps.values())
    return max(_IDLE_KWH, ordered[int(len(ordered) * _STANDBY_SHARE)] * _ABOVE_STANDBY)


def _used(span: tuple[datetime, datetime], steps: Mapping[datetime, float]) -> float:
    return sum(steps.get(moment, 0.0) for moment in _moments(span))


def _moments(span: tuple[datetime, datetime]) -> Sequence[datetime]:
    start, end = span
    return [start + STEP * index for index in range((end - start) // STEP)]


def _priced(
    span: tuple[datetime, datetime], steps: Mapping[datetime, float],
    rates: Mapping[datetime, float],
) -> Run | None:
    used = {moment: steps[moment] for moment in _moments(span) if steps.get(moment)}
    hours = {moment: moment.replace(minute=0, second=0, microsecond=0) for moment in used}
    if not rates.keys() >= set(hours.values()):
        return None
    cost = sum(kwh * rates[hours[moment]] for moment, kwh in used.items())
    return Run(*span, sum(used.values()), cost)
