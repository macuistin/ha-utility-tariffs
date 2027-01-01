"""Whether tomorrow is dry enough to dry washing outside, from the home's own weather forecast."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_HOURS = range(9, 18)  # daylight that dries washing in most of the year
_LEAST = 5  # hours in a row
_WARM_C, _WARM_F = 8.0, 46.0
_LIKELY = 30  # percent
_DRY = frozenset("clear-night cloudy partlycloudy sunny windy windy-variant".split())
_HOUR = timedelta(hours=1)
_HOURLY = 2  # WeatherEntityFeature.FORECAST_HOURLY


async def drying_time(hass: HomeAssistant, zone: tzinfo) -> tuple[datetime, datetime] | None:
    """The longest dry stretch of tomorrow's day, or None when it is short or not forecast."""
    weather = next((
        state for state in hass.states.async_all("weather")
        if int(state.attributes.get("supported_features", 0)) & _HOURLY
    ), None)
    if weather is None:
        return None
    try:
        answer: Any = await hass.services.async_call(
            "weather", "get_forecasts", {"entity_id": weather.entity_id, "type": "hourly"},
            blocking=True, return_response=True,
        )
    except HomeAssistantError:
        return None
    rows = ((answer or {}).get(weather.entity_id) or {}).get("forecast") or []
    fahrenheit = weather.attributes.get("temperature_unit") == "°F"
    return dry_stretch(rows, dt_util.now().astimezone(zone), _WARM_F if fahrenheit else _WARM_C)


def dry_stretch(
    rows: Sequence[Mapping[str, Any]], now: datetime, warm: float
) -> tuple[datetime, datetime] | None:
    """The longest run of dry hours in tomorrow's daylight in *rows*, a forecast by the hour."""
    tomorrow, best, run = now.date() + timedelta(days=1), [], []  # type: ignore[var-annotated]
    for row in rows:
        at = dt_util.parse_datetime(str(row.get("datetime")))
        if at is None:
            continue
        local = at.astimezone(now.tzinfo)
        if local.date() != tomorrow or local.hour not in _HOURS:
            continue
        if not _dries(row, warm):
            run = []
            continue
        run = [*run, local] if run and local - run[-1] == _HOUR else [local]
        best = max(best, run, key=len)
    return (best[0], best[-1] + _HOUR) if len(best) >= _LEAST else None


def _dries(row: Mapping[str, Any], warm: float) -> bool:
    return (
        row.get("condition") in _DRY and not row.get("precipitation")
        and (row.get("precipitation_probability") or 0) < _LIKELY
        and (row.get("temperature") or 0) >= warm
    )
