"""Reads the user's energy meters and turns each reading into the energy used since the last.

A meter is a sensor whose value only ever rises. A reading that is missing, not a number, negative,
in an unknown unit or lower than the last one gives no energy for that step: the next reading
becomes the new starting point, so a restart or a meter reset never books a false total. A rise
larger than the supply could deliver since the meter's value last changed is left out too. Each
exclusion is kept with its reason, so it can be reported.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import State

from .units import meter_factor

KWH_PER_UNIT = {"kWh": 1.0, "Wh": 0.001, "MWh": 1000.0}
# A rise that no home supply could deliver in the time that passed is a jump in the meter, not use.
MAX_POWER_KW = 100.0
UNUSABLE_STATES = ("unknown", "unavailable", "")
MAX_KEPT_EXCLUSIONS = 20
# The span of readings the live power is averaged over. A meter that updates every few minutes
# still shows a steady figure, not a spike once in a while.
POWER_WINDOW = timedelta(minutes=5)
# A meter that reports now and then steps by all it counted since its last report. Its rise is
# judged over that time, up to this long, so a jump after a long idle spell is still caught.
MAX_STEP_WINDOW = timedelta(hours=1)

# Why a step was left out of the bill. A reset and a gap are ordinary. The other two mean the meter
# gave a value it could not have counted, so they raise a repair issue.
RESET = "reset"
GAP = "gap"
TOO_LARGE = "too_large"
NEGATIVE = "negative"
SUSPECT = (TOO_LARGE, NEGATIVE)


@dataclass(frozen=True)
class Rise:
    """Energy that a meter counted between two readings."""

    kwh: float
    start: datetime
    end: datetime


def quantity_of(state: State | None, unit: str = "kWh") -> float | None:
    """The meter's value in the tariff's *unit*, or None when it cannot be read as that."""
    if state is None or state.state in UNUSABLE_STATES:
        return None
    factor = meter_factor(unit, state.attributes.get(ATTR_UNIT_OF_MEASUREMENT))
    if factor is None:
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    return value * factor if value == value and abs(value) != float("inf") else None


def kwh_of(state: State | None) -> float | None:
    """The meter's value in kWh, or None when it cannot be read as an energy."""
    return quantity_of(state)


@dataclass(frozen=True)
class Exclusion:
    """One step the bill left out: why, when, and the rise it would have booked, if known."""

    reason: str
    at: datetime
    kwh: float | None


class RiseTracker:
    """Remembers one meter's last reading and gives the rise since it.

    A reading that cannot be booked is kept in `excluded`, with the reason, so diagnostics and a
    repair issue can say what was left out and when.
    """

    def __init__(self, max_kw: float = MAX_POWER_KW) -> None:
        self._last: float | None = None
        self._at: datetime | None = None
        self._changed_at: datetime | None = None  # when the value last differed from the one before
        self._max_kw = max_kw if max_kw > 0 else MAX_POWER_KW
        self._had_reading = False
        self.latest_suspect: Exclusion | None = None
        self.excluded: deque[Exclusion] = deque(maxlen=MAX_KEPT_EXCLUSIONS)
        self._window: deque[tuple[datetime, float]] = deque()

    def update(self, value_kwh: float | None, now: datetime) -> Rise | None:
        """The rise since the previous reading, or None when there is none to book."""
        before = self.excluded[-1] if self.excluded else None
        rise = self._book(value_kwh, now)
        left_out = (self.excluded[-1] if self.excluded else None) is not before
        self._note_reading(value_kwh, now, restart=left_out)
        return rise

    def power_kw(self) -> float | None:
        """The average power over the last few minutes, or None until two readings are held."""
        if len(self._window) < 2:
            return None
        (first_at, first), (last_at, last) = self._window[0], self._window[-1]
        hours = (last_at - first_at).total_seconds() / 3600
        return (last - first) / hours if hours > 0 else None

    def _note_reading(self, value_kwh: float | None, now: datetime, *, restart: bool) -> None:
        """Keep the readings that power is averaged over. A step left out starts them afresh."""
        if value_kwh is None or value_kwh < 0 or restart:
            self._window.clear()
        if value_kwh is not None and value_kwh >= 0:
            self._window.append((now, value_kwh))
        while self._window and now - self._window[0][0] > POWER_WINDOW:
            self._window.popleft()

    def _book(self, value_kwh: float | None, now: datetime) -> Rise | None:
        previous, at = self._last, self._at
        if value_kwh is not None and value_kwh < 0:
            self._leave_out(NEGATIVE, now, value_kwh)
            value_kwh = None
        self._last, self._at = value_kwh, now
        since = self._changed_at
        if value_kwh != previous:
            self._changed_at = now
        if value_kwh is None:
            return None
        if previous is None or at is None:
            if self._had_reading:
                self._leave_out(GAP, now, None)  # the meter is back, the use in between is unknown
            self._had_reading = True
            return None
        return self._rise(previous, (at, since or at), value_kwh, now)

    def _rise(
        self, previous: float, times: tuple[datetime, datetime], value_kwh: float, now: datetime
    ) -> Rise | None:
        """The step since the last reading, judged over the time since the value last changed."""
        at, since = times
        kwh = value_kwh - previous
        hours = min(now - since, MAX_STEP_WINDOW).total_seconds() / 3600
        if kwh < 0:
            self._leave_out(RESET, now, kwh)  # a new baseline, no use for this step
        elif kwh > self._max_kw * hours:
            self._leave_out(TOO_LARGE, now, kwh)
        elif kwh > 0:
            return Rise(kwh, at, now)
        return None

    def _leave_out(self, reason: str, at: datetime, kwh: float | None) -> None:
        exclusion = Exclusion(reason, at, kwh)
        self.excluded.append(exclusion)
        if reason in SUSPECT:
            self.latest_suspect = exclusion
