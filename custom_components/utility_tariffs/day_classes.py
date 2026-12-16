"""The class of a day, for a plan whose prices depend on one (a colour, a critical-peak day).

The store holds a day class as an announced event list named `<calendar>-<class>`, one for each
class that is not the base price (`docs/tariff-store.md`). A day is in a class when that list is
running at midday. A day with none running is the base class, and a day after the last one the
list covers is not announced yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from utility_tariffs_lib.tariffstore import StoreError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from datetime import tzinfo

    from utility_tariffs_lib.tariff import TariffDefinition

BASE_CLASS = "standard"


class EventCalendar:
    """The store's calendar, answering a holiday question as no holiday when none are held.

    A country with announced events and no public holidays still prices its event bands, and a plan
    with no holiday band never asks."""

    def __init__(self, calendar: Callable[[date], bool], *, holidays_known: bool) -> None:
        self._calendar = calendar
        self._known = holidays_known

    def __call__(self, day: date) -> bool:
        return self._calendar(day) if self._known else False

    def in_event(self, name: str, moment: datetime) -> bool:
        return bool(self._calendar.in_event(name, moment))  # type: ignore[attr-defined]

    def event_on_day(self, name: str, day: date) -> bool:
        return bool(self._calendar.event_on_day(name, day))  # type: ignore[attr-defined]


@dataclass(frozen=True)
class DayClasses:
    """The class of today and tomorrow, or None when it is not announced or the store cannot say."""

    classes: tuple[str, ...]  # every class a day may have besides the standard one, in plan order
    today: str | None
    tomorrow: str | None


def class_lists(definition: TariffDefinition) -> tuple[str, ...]:
    """The day-class lists (`<calendar>-<class>`) the plan's bands name, once each."""
    prices = (definition.import_prices, definition.export_prices)
    names = {zone.events for p in prices for zone in p.zones if zone.events and "-" in zone.events}
    return tuple(sorted(names))


def class_of(list_name: str) -> str:
    """The class a list stands for: the part after the calendar's name."""
    return list_name.split("-", 1)[1]


@dataclass(frozen=True)
class _Lists:
    """The day-class lists of a plan with the days each is complete for."""

    calendar: Callable[..., object]
    names: tuple[str, ...]
    cover: Mapping[str, tuple[date, date]]
    zone: tzinfo

    def class_on(self, day: date) -> str | None:
        """The class of a day, `standard` when none runs, None when not announced or not held."""
        covered = all(
            name in self.cover and self.cover[name][0] <= day <= self.cover[name][1]
            for name in self.names
        )
        if not covered:
            return None
        noon = datetime.combine(day, time(12, 0), tzinfo=self.zone)
        for name in self.names:
            try:
                if self.calendar.in_event(name, noon):  # type: ignore[attr-defined]
                    return class_of(name)
            except StoreError:
                return None
        return BASE_CLASS


def classes_on(
    definition: TariffDefinition,
    calendar: Callable[..., object],
    cover: Mapping[str, tuple[date, date]],
    today: date,
) -> DayClasses | None:
    """Today's and tomorrow's class, or None for a plan with no day-class lists."""
    names = class_lists(definition)
    if not names:
        return None
    lists = _Lists(calendar, names, cover, definition.timezone)
    return DayClasses(
        classes=tuple(class_of(name) for name in names),
        today=lists.class_on(today),
        tomorrow=lists.class_on(today + timedelta(days=1)),
    )
