"""Books the energy the user's own meters count into the half-hourly history.

Every minute the import and export meters are read. The rise since the last reading is spread over
the slots it covers, so any plan can later be priced over the same energy. A meter that changes
less often than that books each step in the minute it appears.

A meter that exists only as a statistic has nothing to read each minute. When one is chosen, every
meter is read from its statistics, because a half hour booked live is never filled afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import FillResult, HistoryFiller, MeterHour, SlotEnergy, slot_totals
from utility_tariffs_lib.tariff.slots import local_midnight

from .backfill import async_read_hours, async_statistic_unit
from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_SOC,
    CONF_HOUSE_ENERGY,
    CONF_IMPORT_ENERGY,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_MAX_METER_KW,
    DOMAIN,
    METER_TARGETS,
)
from .energy_store import EnergyStore
from .history_meter import is_history
from .meter import Exclusion, RiseTracker, quantity_of
from .meter_check import LAG_DAYS, home_meter_lags
from .units import GAS_VOLUME_UNITS

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant

    from .gas_energy import GasEnergy

POLL = timedelta(minutes=1)
NEWS_SPAN = timedelta(days=35)  # how far back late or corrected statistics are looked for
ISSUE_ID = "meter_readings_left_out"
HOME_LAG_ISSUE = "home_meter_lags"
# The repair issue stays this long after the last reading that was left out.
ISSUE_HOLD = timedelta(hours=24)


@dataclass(frozen=True)
class MeterSetup:
    """The entities to read, by option key, and the largest rise a meter may show, in kW."""

    entities: dict[str, str]
    max_kw: float = DEFAULT_MAX_METER_KW
    history_start: date | None = None  # the first day to fill from statistics
    counted_since: date | None = None  # days before it belong to a plan in another unit
    unit: str = "kWh"  # what the tariff counts in, so what the meters are read as
    fuel_id: str = ""  # names the repair about the home meter, so each fuel has its own
    gas: GasEnergy | None = None  # reads a gas meter that counts volume as energy


_REASONS = {
    "too_large": "it rose faster than the largest rise set in the options",
    "negative": "it was negative",
}


class EnergyAccountant:
    """Reads the configured meters and keeps the slot history."""

    def __init__(
        self,
        hass: HomeAssistant,
        store: EnergyStore,
        meters: MeterSetup,
        on_booked: Callable[[], None],
    ) -> None:
        self._hass = hass
        self.store = store
        entities = meters.entities
        self._meters = {key: entity for key, entity in entities.items() if key in METER_TARGETS}
        self._soc_entity = entities.get(CONF_BATTERY_SOC)
        self.live = not any(map(is_history, self._meters.values()))
        live = self._meters if self.live else {}
        self._trackers = {key: RiseTracker(meters.max_kw) for key in live}
        self._recent: dict[str, list[MeterHour]] = {}  # what the statistics last gave, to see news
        self._on_booked = on_booked
        self._max_kw = meters.max_kw
        self._history_start = meters.history_start
        self._counted_since = meters.counted_since
        self._unit = meters.unit
        self._fuel_id = meters.fuel_id
        self._gas = meters.gas
        # Whether the saved history is known to be counted with these figures.
        self._gas_settled = meters.gas is None
        self._lagging = False
        self.last_backfill = FillResult()

    async def async_start(self) -> Callable[[], None]:
        """Read the saved history, take the first readings and start the minute timer."""
        await self.store.async_load()
        self.sample(dt_util.utcnow())

        @callback
        def tick(now: datetime) -> None:
            self.sample(now)

        return async_track_time_interval(self._hass, tick, POLL)

    async def async_backfill(self, first: date | None = None) -> FillResult:
        """Fill half hours nothing was booked for from the meters' hourly statistics.

        Runs from *first*, else the start day in the options, else a year back, up to the start of
        this hour. A half hour booked live is left alone, one filled before is replaced.
        Days on an earlier plan that counts in another unit are never filled.
        """
        tz = self.store.history.tz
        today = dt_util.now().astimezone(tz).date()
        day = first or self._history_start or today - timedelta(days=DEFAULT_HISTORY_DAYS)
        start = local_midnight(max(day, self._counted_since or day), tz)
        hours = await self._async_read_since(start)
        totals = slot_totals(hours, tz, self._max_kw)
        history = self.store.history
        filler = HistoryFiller(history, self.store.backfilled, METER_TARGETS, CONF_IMPORT_ENERGY)
        result = filler.fill(totals)
        if result.slots:
            self.last_backfill = result
            self.store.schedule_save()
            self._on_booked()
        return result

    async def async_has_news(self) -> bool:
        """Whether the statistics of the last weeks differ from the last time this was asked.

        A utility gives a day's energy late, and sometimes corrects a day it gave before."""
        found = await self._async_read_since(dt_util.utcnow() - NEWS_SPAN)
        if found == self._recent:
            return False
        self._recent = found
        return True

    async def _async_read_since(self, start: datetime) -> dict[str, list[MeterHour]]:
        """What the meters' statistics hold from *start* to the start of this hour."""
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        if start >= end:
            return {}
        if not self._gas_settled:  # the meter has no state yet, so its statistics say its unit
            meter = self._meters[CONF_IMPORT_ENERGY]
            self._settle_gas(await async_statistic_unit(self._hass, meter))
        read_as = (self._unit, self._gas_on if self._gas else None)
        return await async_read_hours(self._hass, self._meters, (start, end), read_as)

    def read_to(self) -> datetime | None:
        """The end of the last half hour the history holds, looking back over the last weeks."""
        tz = self.store.history.tz
        today = dt_util.now().astimezone(tz).date()
        for day in reversed(self.store.history.between(today - NEWS_SPAN, today)):
            held = [index for index, seconds in enumerate(day.seconds) if seconds > 0]
            if held:
                midnight = local_midnight(day.day, tz).astimezone(timezone.utc)
                return midnight + timedelta(seconds=(held[-1] + 1) * day.slot_seconds)
        return None

    def sample(self, now: datetime) -> None:
        """Read every meter once and book what each counted since its last reading."""
        booked = self._settle_gas(self._import_unit())
        per_m3 = self._gas.latest if self._gas else None
        for key, tracker in self._trackers.items():
            state = self._hass.states.get(self._meters[key])
            changed = state.last_changed if state is not None else None
            rise = tracker.update(quantity_of(state, self._unit, per_m3), now, changed)
            if rise is not None:
                group, name = METER_TARGETS[key]
                energy = SlotEnergy(**{group: {name: rise.kwh}})
                self.store.record(energy, rise.start, rise.end)
                booked = True
        self._note_charge(now)
        self._report_suspect(now)
        self._report_home_lag(now)
        if booked:
            self._on_booked()

    def _import_unit(self) -> str | None:
        """What the import meter measures in, or None while it has no state that says."""
        state = self._hass.states.get(self._meters.get(CONF_IMPORT_ENERGY, ""))
        return None if state is None else state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)

    def _gas_on(self, moment: datetime) -> float:
        """The kWh in a cubic metre of gas used at *moment*."""
        assert self._gas is not None  # noqa: S101  only asked for a meter with a figure
        return self._gas.on(moment.astimezone(self.store.history.tz).date())

    def _settle_gas(self, measured: str | None) -> bool:
        """Count the saved history again when the energy in a cubic metre was changed for days
        in it. Says whether anything changed. Waits until the meter is known to count volume."""
        if self._gas_settled or measured is None:
            return False
        self._gas_settled = True
        changed = self.store.count_gas(self._gas if measured in GAS_VOLUME_UNITS else None)
        self.store.schedule_save()
        return changed

    def power_kw(self, meter: str) -> float | None:
        """The power a meter showed over the last few minutes, by its option key, or None."""
        tracker = self._trackers.get(meter)
        return None if tracker is None else tracker.power_kw()

    def steady_power_kw(self, meter: str) -> float | None:
        """The same power, or None from a meter that reports too seldom to forecast with."""
        tracker = self._trackers.get(meter)
        return None if tracker is None else tracker.steady_power_kw()

    def _note_charge(self, now: datetime) -> None:
        """Keep the battery's charge beside the slots, for the value of the energy it holds."""
        if self._soc_entity is None:
            return
        state = self._hass.states.get(self._soc_entity)
        try:
            percent = float(state.state) if state is not None else None
        except ValueError:
            return
        if percent is not None:
            self.store.record_soc(now, percent)

    def excluded(self) -> list[dict[str, str | float | None]]:
        """What was left out of the bill, oldest first, for the diagnostics. No entity ids."""
        rows = [
            (item.at, key, item)
            for key, tracker in self._trackers.items()
            for item in tracker.excluded
        ]
        return [
            {
                "meter": key,
                "reason": item.reason,
                "at": at.isoformat(),
                "kwh": None if item.kwh is None else round(item.kwh, 3),
            }
            for at, key, item in sorted(rows, key=lambda row: row[0])
        ]

    def _report_suspect(self, now: datetime) -> None:
        """Raise a repair issue for the latest reading no meter could have given, else clear it."""
        latest = self._latest_suspect()
        if latest is None or now - latest[1].at > ISSUE_HOLD:
            ir.async_delete_issue(self._hass, DOMAIN, ISSUE_ID)
            return
        entity_id, item = latest
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            ISSUE_ID,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_ID,
            translation_placeholders={
                "meter": entity_id,
                "reason": _REASONS[item.reason],
                "when": dt_util.as_local(item.at).strftime("%Y-%m-%d %H:%M"),
            },
        )

    def _report_home_lag(self, now: datetime) -> None:
        """Warn when the whole home meter counts less than the import meter, the sign of the
        wrong sensor. A warning only, raised and cleared when the answer changes."""
        if CONF_HOUSE_ENERGY not in self._meters or CONF_BATTERY_CHARGE_ENERGY in self._meters:
            return
        tz = self.store.history.tz
        today = now.astimezone(tz).date()
        days = self.store.history.between(
            today - timedelta(days=LAG_DAYS), today - timedelta(days=1)
        )
        lagging = home_meter_lags(days)
        if lagging == self._lagging:
            return
        self._lagging = lagging
        issue = f"{HOME_LAG_ISSUE}_{self._fuel_id}"
        if not lagging:
            ir.async_delete_issue(self._hass, DOMAIN, issue)
            return
        ir.async_create_issue(
            self._hass, DOMAIN, issue, is_fixable=False, severity=ir.IssueSeverity.WARNING,
            translation_key=HOME_LAG_ISSUE,
            translation_placeholders={"entity": self._meters[CONF_HOUSE_ENERGY]},
        )

    def _latest_suspect(self) -> tuple[str, Exclusion] | None:
        found = [
            (self._meters[key], tracker.latest_suspect)
            for key, tracker in self._trackers.items()
            if tracker.latest_suspect is not None
        ]
        return max(found, key=lambda pair: pair[1].at, default=None)

    def clear_issue(self) -> None:
        """Remove the repair issues, when the entry unloads."""
        ir.async_delete_issue(self._hass, DOMAIN, ISSUE_ID)
        ir.async_delete_issue(self._hass, DOMAIN, f"{HOME_LAG_ISSUE}_{self._fuel_id}")
