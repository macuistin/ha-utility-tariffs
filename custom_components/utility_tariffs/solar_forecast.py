"""Reads the solar forecast of the Energy dashboard and works out what will be to spare.

Any forecast that Home Assistant's Energy dashboard can show will do: it is chosen there, on the
solar panels, and nothing is set up here. The forecasts are read again every quarter of an hour.
What the home usually uses comes from the meters this tariff follows. The maths is `solar_surplus`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import slot_totals
from utility_tariffs_lib.tariff.slots import local_midnight

from .backfill import async_read_hours
from .const import CONF_BATTERY_CAPACITY, CONF_BATTERY_SOC, CONF_HOUSE_ENERGY
from .energy_prefs import SOLAR, energy_prefs, is_kind
from .solar_surplus import (
    Battery,
    HalfHour,
    ahead,
    by_half_hour,
    usual_charge,
    usual_use,
)
from .windows import end_of_tomorrow

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from utility_tariffs_lib.tariff.slots import SlotDay

    from .coordinator import TariffCoordinator

_LOGGER = logging.getLogger(__name__)
READ_EVERY = timedelta(minutes=15)
LEARN_DAYS = 28  # how far back the usual use is read
_MOST_KW = 1000.0  # an hour above this is a broken reading, not panels
_HELD = "solar_forecast"


@dataclass(frozen=True)
class SolarSetup:
    """What the Energy dashboard says of the panels: their meters and their forecasts."""

    meters: tuple[str, ...] = ()
    forecasts: tuple[str, ...] = ()  # config entry ids


@dataclass
class SolarForecast:
    """The forecast of one home's panels, kept for its electricity tariff."""

    coordinator: TariffCoordinator
    setup: SolarSetup | None = None  # None until the Energy dashboard was read
    solar: dict[datetime, float] = field(default_factory=dict)  # kWh by half hour, UTC
    _made: dict[date, list[float]] = field(default_factory=dict)
    _made_on: tuple[date, SolarSetup] | None = None
    _found: list[Callable[[], None]] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return bool(self.solar)

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Read once Home Assistant has started, as the forecasts are other integrations'."""
        hass, entry = self.coordinator.hass, self.coordinator.config_entry

        @callback
        def ask(_now: object) -> None:
            entry.async_create_background_task(
                hass, self.async_refresh(), "utility_tariffs solar forecast"
            )

        stops = (async_at_started(hass, ask), async_track_time_interval(hass, ask, READ_EVERY))

        @callback
        def stop() -> None:
            for end in stops:
                end()

        return stop

    @callback
    def async_when_found(self, make: Callable[[], None]) -> None:
        """Call *make* once there is a forecast, now when there is one already."""
        if self.ready:
            make()
        else:
            self._found.append(make)

    async def async_refresh(self) -> None:
        """Read the panels' setup, their forecasts and, once a day, what they made."""
        hass = self.coordinator.hass
        if "energy" not in hass.config.components:
            return
        self.setup = setup_of((await energy_prefs(hass)).sources())
        if self.setup.forecasts:
            forecasts = await async_read_forecasts(hass, self.setup.forecasts)
            if forecasts:  # else the last one read stays, as a service can be away for a while
                self.solar = by_half_hour(forecasts)
            await self._read_made(self.setup)
        else:
            self.solar = {}
        if self.ready:
            waiting, self._found = self._found, []
            for make in waiting:
                make()
        self.coordinator.async_update_listeners()

    async def _read_made(self, setup: SolarSetup) -> None:
        """What the panels made in each half hour of the last weeks, for a home whose own use has
        no meter of its own."""
        today = dt_util.now().date()
        if self.coordinator.fuel.options.get(CONF_HOUSE_ENERGY) or self._made_on == (today, setup):
            return
        zone = self.coordinator.data.definition.timezone
        first = local_midnight(today - timedelta(days=LEARN_DAYS), zone)
        span = (first, local_midnight(today, zone))
        hours = await async_read_hours(
            self.coordinator.hass, {meter: meter for meter in setup.meters}, span, ("kWh", None)
        )
        made: dict[date, list[float]] = {}
        for (day, index), slot in slot_totals(hours, zone, _MOST_KW).items():
            made.setdefault(day, [0.0] * _slots_in(day, zone))[index] = sum(slot.kwh.values())
        self._made, self._made_on = made, (today, setup)

    def ahead(self) -> list[HalfHour]:
        """Each half hour from now to the end of tomorrow. Empty without a forecast or enough
        days of use to know what the home takes."""
        return self.coordinator.once("solar_ahead", self._ahead)

    def _ahead(self) -> list[HalfHour]:
        accountant, now = self.coordinator.accountant, dt_util.now()
        if accountant is None or not self.ready:
            return []
        today = now.astimezone(self.coordinator.data.definition.timezone).date()
        days = accountant.store.history.between(
            today - timedelta(days=LEARN_DAYS), today - timedelta(days=1)
        )
        use = usual_use(days, self._made)
        if use is None:
            return []
        span = (now, end_of_tomorrow(self.coordinator.data, now))
        return ahead(self.solar, use, self._battery(days), span)

    def _battery(self, days: Sequence[SlotDay]) -> Battery:
        options = self.coordinator.fuel.options
        capacity = float(options.get(CONF_BATTERY_CAPACITY) or 0)
        state = self.coordinator.hass.states.get(options.get(CONF_BATTERY_SOC) or "")
        try:
            percent = float(state.state) if state is not None else 0.0
        except ValueError:  # unavailable
            percent = 0.0
        held = capacity * min(max(percent, 0.0), 100.0) / 100
        return Battery(held, capacity, usual_charge(days, capacity))


def solar_of(coordinator: TariffCoordinator) -> SolarForecast:
    """The one reader of a tariff, made the first time it is asked for."""
    return coordinator.held(_HELD, lambda: SolarForecast(coordinator))


def _slots_in(day: date, zone: Any) -> int:
    midnights = local_midnight(day + timedelta(days=1), zone), local_midnight(day, zone)
    return round((midnights[0].timestamp() - midnights[1].timestamp()) / 1800)


def setup_of(sources: Sequence[Mapping[str, Any]]) -> SolarSetup:
    """The panels' meters and forecasts of the Energy dashboard, each named once."""
    panels = [source for source in sources if is_kind(source, SOLAR)]
    meters = [panel["stat_energy_from"] for panel in panels if panel.get("stat_energy_from")]
    forecasts = [
        entry for panel in panels for entry in panel.get("config_entry_solar_forecast") or []
    ]
    return SolarSetup(tuple(dict.fromkeys(meters)), tuple(dict.fromkeys(forecasts)))


async def async_read_forecasts(
    hass: HomeAssistant, entries: Sequence[str]
) -> list[dict[datetime, float]]:
    """The Wh from each time on, of each forecast that answers."""
    # Imported here so the tariff sensors work in a home without the energy integration.
    from homeassistant.components.energy.websocket_api import (  # noqa: PLC0415
        async_get_energy_platforms,
    )

    platforms = await async_get_energy_platforms(hass)
    found = []
    for entry_id in entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain not in platforms:
            continue
        try:
            forecast = await platforms[entry.domain](hass, entry_id)
        except Exception as err:  # noqa: BLE001 - another integration's code, which may not be loaded
            _LOGGER.debug("The solar forecast of %s could not be read: %s", entry.domain, err)
            continue
        if forecast and (hours := _times(forecast.get("wh_hours", {}))):
            found.append(hours)
    return found


def _times(hours: Mapping[str, float]) -> dict[datetime, float]:
    """The forecast by time. A time with no zone is the home's."""
    found = {}
    for text, watt_hours in hours.items():
        moment = dt_util.parse_datetime(text)
        if moment is not None:
            found[dt_util.as_utc(moment)] = float(watt_hours)
    return found
