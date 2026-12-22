"""The half-hourly energy history, saved in a Home Assistant store of its own for each plan.

It has its own store because a year of slots is large. A write is queued when a new half hour
starts. What is booked later in that half hour is written when the plan unloads or Home Assistant
stops. Nothing is written before the saved history has been read, so a start-up never replaces it
with an empty one.

A day is saved against one time zone's midnight, so a plan in another zone cannot read it. Such a
day is set aside and saved again as it was, so changing the plan's zone and back loses nothing.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff.defaults import SLOT_RETENTION_DAYS, SLOT_SECONDS
from utility_tariffs_lib.tariff.slot_history import SlotHistory
from utility_tariffs_lib.tariff.slots import SlotDay, SlotEnergy, local_midnight
from utility_tariffs_lib.timeutil import elapsed_seconds

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant

_LOGGER = logging.getLogger(__name__)
_VERSION = 1
_SAVE_DELAY_SECONDS = 15
_SET_ASIDE = "other_zone_days"


def storage_key(entry_id: str) -> str:
    return f"{DOMAIN}.energy_slots_{entry_id}"


class EnergyStore:
    """The slot history of one plan and its storage."""

    def __init__(self, hass: HomeAssistant, entry_id: str, tz: tzinfo) -> None:
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, _VERSION, storage_key(entry_id))
        self._tz = tz
        self.history = SlotHistory(tz)
        # Half hours filled from statistics: a later fill may replace these, never a live one.
        self.backfilled: dict[date, set[int]] = {}
        # Saved days this time zone cannot read, kept as they were.
        self._set_aside: list[dict[str, Any]] = []
        self._loaded = False
        self._saved_slot: tuple[object, int] | None = None

    async def async_load(self) -> None:
        """Read the saved history. A missing or unreadable file starts a fresh one."""
        try:
            data = await self._store.async_load()
            if data is not None:
                self._restore(data)
        except (OSError, ValueError, TypeError, AttributeError) as err:
            _LOGGER.warning("Could not restore the energy history, starting fresh: %s", err)
            self.history = SlotHistory(self._tz)
            self.backfilled = {}
        finally:
            self._loaded = True

    def _restore(self, data: dict[str, Any]) -> None:
        """Read what this time zone can of the saved days and set the rest aside."""
        # The set aside days come first, so a day of the zone in use wins its date.
        saved = [*data.get(_SET_ASIDE, []), *_with_marks(data)]
        readable = [day for day in saved if _reads(day, self._tz)]
        self.history.restore(readable)
        self.backfilled = _marks_from(
            {day["date"]: day["backfilled"] for day in readable if day.get("backfilled")}
        )
        unread = [day for day in saved if _dated(day) and not _reads(day, self._tz)]
        self._set_aside = list({(day["date"], day["start"]): day for day in unread}.values())
        dropped = sum(not _dated(day) for day in saved)
        if dropped:
            _LOGGER.warning("Skipped %d unreadable energy days", dropped)
        if self._set_aside:
            _LOGGER.info(
                "Kept %d saved energy days that cannot be read in %s",
                len(self._set_aside), self._tz,
            )

    def record(self, energy: SlotEnergy, start: datetime, end: datetime) -> None:
        """Book energy used from *start* to *end*, and queue a save when a new half hour began."""
        if not self.history.record(energy, start, end):
            return
        slot = self._slot_of(end)
        if slot != self._saved_slot:
            self._saved_slot = slot
            self.schedule_save()

    def record_soc(self, moment: datetime, percent: float) -> None:
        """Note the battery charge. A reading outside 0 to 100 is not a charge and is ignored."""
        if 0 <= percent <= 100:
            self.history.record_soc(moment, percent)

    def schedule_save(self) -> None:
        if self._loaded:
            self._store.async_delay_save(self._payload, _SAVE_DELAY_SECONDS)

    async def async_save(self) -> None:
        if self._loaded:
            await self._store.async_save(self._payload())

    def save_on_stop(self) -> CALLBACK_TYPE:
        """Write the history when Home Assistant stops, which unloads no plan. Returns what
        ends the listening."""

        async def save(_event: Event) -> None:
            await self.async_save()

        return self._hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, save)

    async def async_remove(self) -> None:
        await self._store.async_remove()

    def _slot_of(self, moment: datetime) -> tuple[object, int]:
        since = elapsed_seconds(
            local_midnight(moment.astimezone(self._tz).date(), self._tz), moment
        )
        return moment.astimezone(self._tz).date(), int(since // SLOT_SECONDS)

    def _payload(self) -> dict[str, Any]:
        marks = {
            day.isoformat(): sorted(slots)
            for day, slots in self.backfilled.items()
            if slots and self.history.get(day) is not None
        }
        payload: dict[str, Any] = {
            "version": _VERSION, "days": list(self.history.to_storage()), "backfilled": marks
        }
        today = dt_util.now().astimezone(self._tz).date()
        oldest = (today - timedelta(days=SLOT_RETENTION_DAYS - 1)).isoformat()
        kept = [day for day in self._set_aside if day["date"] >= oldest]
        if kept:
            payload[_SET_ASIDE] = kept
        return payload


def _with_marks(data: dict[str, Any]) -> list[Any]:
    """The saved days, each carrying its own half hours filled from statistics, so that a day
    set aside takes them with it."""
    marks = data.get("backfilled")
    marks = marks if isinstance(marks, dict) else {}
    return [
        {**day, "backfilled": marks[day["date"]]} if _dated(day) and day["date"] in marks else day
        for day in data.get("days", [])
    ]


def _dated(day: Any) -> bool:
    """True for a saved day that says which date it is, so it can be kept and later dropped."""
    return isinstance(day, dict) and all(isinstance(day.get(k), str) for k in ("date", "start"))


def _reads(day: Any, tz: tzinfo) -> bool:
    try:
        SlotDay.from_storage(day, tz)
    except (ValueError, TypeError, AttributeError):
        return False
    return True


def _marks_from(stored: Any) -> dict[date, set[int]]:
    """The saved half hours filled from statistics. Anything unreadable is dropped."""
    marks: dict[date, set[int]] = {}
    if not isinstance(stored, dict):
        return marks
    for key, slots in stored.items():
        try:
            marks[date.fromisoformat(key)] = {int(i) for i in slots}
        except (ValueError, TypeError):
            continue
    return marks
