"""Which car each charge went into, and what charging each car cost.

Only the charger's meter counts energy, so a car's part is never added to the bill a second time. A
charge goes to the car whose battery level rose while the charger ran. What fits no car, or fits
two alike, stays with no car.

Pure Python: no Home Assistant import.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .device_costs import Hours

_HOUR = timedelta(hours=1)
_CHARGE_KWH = 0.2  # an hour with less is the charger's own standby
_HOUR_RISE = 1.0  # percent, across the hours on either side
_CHARGE_RISE = 2.0  # percent, over a whole charge
_CLEARLY = 1.5  # how many times the next car's rise the chosen one's has to be

type Level = Sequence[tuple[datetime, float]]  # battery percentages in order of time


@dataclass
class CarUse:
    """What went into one car over a range."""

    kwh: float = 0.0
    cost: float = 0.0


def charges(hours: Hours) -> list[list[datetime]]:
    """The hours the charger gave energy in, an unbroken row of them for each charge."""
    found: list[list[datetime]] = []
    for hour in sorted(hour for hour, kwh in hours.items() if kwh >= _CHARGE_KWH):
        if found and hour - found[-1][-1] <= _HOUR:
            found[-1].append(hour)
        else:
            found.append([hour])
    return found


def rise(level: Level, start: datetime, end: datetime) -> float:
    """The most a battery level went up from one reading to a later one in the time given."""
    lowest, most = None, 0.0
    for at, value in level:
        if not start <= at <= end:
            continue
        lowest = value if lowest is None else min(lowest, value)
        most = max(most, value - lowest)
    return most


def who(
    levels: Mapping[str, Level], start: datetime, end: datetime, least: float = _CHARGE_RISE
) -> str | None:
    """The one car that clearly charged between *start* and *end*, or None."""
    rises = sorted(((rise(level, start, end), car) for car, level in levels.items()), reverse=True)
    if not rises or rises[0][0] < least:
        return None
    if len(rises) > 1 and rises[0][0] < rises[1][0] * _CLEARLY:
        return None
    return rises[0][1]


def cars_by_hour(hours: Hours, levels: Mapping[str, Level]) -> dict[datetime, str]:
    """The car that charged in each hour. An hour that fits none is left out.

    A charge with signs of one car only is all that car's. One where two cars took turns is told
    apart by the hour.
    """
    found: dict[datetime, str] = {}
    for charge in charges(hours):
        each = {
            hour: car for hour in charge
            if (car := who(levels, hour - _HOUR, hour + _HOUR, _HOUR_RISE)) is not None
        }
        seen = set(each.values())
        if len(seen) > 1:
            found |= each
            continue
        only = next(iter(seen), None) or who(levels, charge[0] - _HOUR, charge[-1] + _HOUR * 2)
        if only is not None:
            found |= dict.fromkeys(charge, only)
    return found


def use_of(
    cars: Iterable[str], hours: Hours, rates: Mapping[datetime, float],
    levels: Mapping[str, Level],
) -> dict[str, CarUse]:
    """What each car took and cost, over the hours that *rates* has a price for."""
    found = {car: CarUse() for car in cars}
    for hour, car in cars_by_hour(hours, levels).items():
        if hour in rates:
            found[car].kwh += hours[hour]
            found[car].cost += hours[hour] * rates[hour]
    return found


def ends_of(level: Level, start: datetime, end: datetime) -> tuple[float, float] | None:
    """A level or a temperature at the start and at the end of a run, or None when not read."""
    before = [value for at, value in level if start - _HOUR <= at <= start]
    after = [value for at, value in level if start < at <= end + timedelta(minutes=15)]
    return (before[-1], after[-1]) if before and after else None
