"""Reads what the meters counted from the long-term statistics Home Assistant already holds.

A meter has been counting long before the plan was set up, and while Home Assistant was off. The
library spreads each hour over its two half hours and writes the ones no meter booked live
(`HistoryFiller`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from functools import partial
from typing import TYPE_CHECKING

from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period
from homeassistant.helpers.recorder import get_instance
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import MeterHour, spread_days

from .history_meter import is_history
from .units import GAS_VOLUME_UNITS, STATISTIC_UNITS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from typing import Any

    from homeassistant.core import HomeAssistant
    from utility_tariffs_lib.tariff import FillResult

    from .accountant import EnergyAccountant
    from .coordinator import TariffCoordinator

async def async_fill_history(
    coordinator: TariffCoordinator, accountant: EnergyAccountant
) -> FillResult:
    """Fill the history from the statistics, then price the plans again over what it now holds."""
    result = await accountant.async_backfill()
    if result.slots and coordinator.ranker is not None:
        await coordinator.ranker.async_refresh(dt_util.now().date())
    return result


async def async_read_hours(
    hass: HomeAssistant,
    entities: Mapping[str, str],
    span: tuple[datetime, datetime],
    read_as: tuple[str, Callable[[datetime], float] | None],
) -> dict[str, list[MeterHour]]:
    """The hourly change of each meter from the long-term statistics, in the tariff's unit.

    *entities* maps a series key to the meter's entity id. *read_as* is that unit and, for gas
    counted by volume, what gives the kWh in a cubic metre at a time. An hour the recorder has no
    figure for is left out, so its half hours stay unread rather than counting as zero.
    """
    if "recorder" not in hass.config.components:
        return {}
    ids = set(entities.values())
    unit, kwh_per_m3 = read_as
    recorder = get_instance(hass)
    units = STATISTIC_UNITS[unit]
    by_volume: set[str] = set()
    if kwh_per_m3:
        units = {**units, "volume": "m\u00b3"}
        by_volume = await recorder.async_add_executor_job(_by_volume, hass, ids)
    rows = await recorder.async_add_executor_job(
        statistics_during_period, hass, *span, ids, "hour", units, {"change"}
    )
    found = {
        key: _hours(rows.get(entity_id, []), kwh_per_m3 if entity_id in by_volume else None)
        for key, entity_id in entities.items()
    }
    return {
        key: spread_days(hours) if is_history(entities[key]) else hours
        for key, hours in found.items()
    }


async def async_statistic_unit(hass: HomeAssistant, entity_id: str) -> str | None:
    """The unit a meter's statistics are kept in, or None when it has none."""
    if "recorder" not in hass.config.components:
        return None
    held = await get_instance(hass).async_add_executor_job(
        partial(get_metadata, hass, statistic_ids={entity_id})
    )
    return held[entity_id][1]["unit_of_measurement"] if entity_id in held else None


def _by_volume(hass: HomeAssistant, ids: set[str]) -> set[str]:
    """The meters whose statistics are kept by volume.

    Read from the statistics themselves: a meter may not be available yet when the fill runs.
    """
    return {
        statistic_id
        for statistic_id, (_, about) in get_metadata(hass, statistic_ids=ids).items()
        if about["unit_of_measurement"] in GAS_VOLUME_UNITS
    }


def _hours(
    rows: Iterable[Mapping[str, Any]], factor: Callable[[datetime], float] | None = None
) -> list[MeterHour]:
    found = []
    for row in rows:
        change = row.get("change")
        if change is not None:
            start = datetime.fromtimestamp(row["start"], timezone.utc)
            found.append(MeterHour(start, float(change) * (factor(start) if factor else 1.0)))
    return found
