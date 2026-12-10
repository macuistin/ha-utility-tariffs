"""Change the dated rates of a utility of your own, and bring its history in line.

The forms and the actions both come through here, so they follow the same rules: only a custom
utility has dated rates, a day holds one set of rates, the first set stays, and at most
`MAX_RATE_CHANGES` changes are kept. A change in the past rebuilds the price history and the
bill from its first affected day at once. Nothing reloads: sensors read the saved list on their
next refresh.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import CONF_MANUAL, CONF_RATE_CHANGES, SERVICE_CUSTOM
from .manual import (
    RateChangeError,
    problem_with,
    rates_in_force,
    with_change,
    without_change,
)
from .plan_reader import HISTORY_DAYS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import TariffCoordinator


@dataclass(frozen=True)
class Applied:
    """What a change did: the first day whose prices were rebuilt, or None for a future day."""

    first_day: date | None
    hours: int = 0


def check_custom(coordinator: TariffCoordinator) -> None:
    """Refuse a utility that is not your own. A store plan changes by the store's revisions."""
    if coordinator.service != SERVICE_CUSTOM or CONF_MANUAL not in coordinator.fuel.data:
        raise RateChangeError("not_custom")


def first_rates(coordinator: TariffCoordinator) -> dict[str, Any]:
    return dict(coordinator.fuel.data[CONF_MANUAL])


def rates_for(
    coordinator: TariffCoordinator, day: date, changes: dict[str, Any]
) -> dict[str, Any]:
    """The rates in force on *day* with *changes* put over them, checked before they are kept."""
    rates = {**rates_in_force(coordinator.fuel.data, day), **changes}
    if any(p["start"] == p["end"] for p in rates.get("periods", ())):
        raise RateChangeError("invalid_tariff")
    why = problem_with(rates, coordinator.fuel.title, coordinator.hass.config.currency)
    if why is not None:
        raise RateChangeError("invalid_tariff")
    return rates


async def async_set(  # noqa: PLR0913
    coordinator: TariffCoordinator,
    day: date,
    changes: dict[str, Any],
    *,
    replace_day: bool = False,
    moved_from: date | None = None,
) -> Applied:
    """Add or replace the rates starting on *day*. *moved_from* is the old day of one moved."""
    check_custom(coordinator)
    data = coordinator.fuel.data
    first = min(day, moved_from) if moved_from else day
    if moved_from is not None and moved_from != day:
        data = {**data, CONF_RATE_CHANGES: without_change(data, moved_from)}
    rows = with_change(
        data, day, rates_for(coordinator, day, changes),
        replace_day=replace_day or moved_from == day,
    )
    return await _save(coordinator, rows, first)


async def async_remove(coordinator: TariffCoordinator, day: date) -> Applied:
    """Take out the rates starting on *day*. The first set cannot go."""
    check_custom(coordinator)
    return await _save(coordinator, without_change(coordinator.fuel.data, day), day)


async def async_edit_first(coordinator: TariffCoordinator, changes: dict[str, Any]) -> Applied:
    """Change the first set of rates, which have applied since the beginning."""
    check_custom(coordinator)
    rates = {**first_rates(coordinator), **changes}
    if problem_with(rates, coordinator.fuel.title, coordinator.hass.config.currency):
        raise RateChangeError("invalid_tariff")
    data = {**coordinator.fuel.data, CONF_MANUAL: rates}
    return await _write(coordinator, data, date.min)


async def _save(coordinator: TariffCoordinator, rows: list[dict[str, Any]], first: date) -> Applied:
    data = {**coordinator.fuel.data, CONF_RATE_CHANGES: rows}
    return await _write(coordinator, data, first)


async def _write(coordinator: TariffCoordinator, data: dict[str, Any], first: date) -> Applied:
    hass: HomeAssistant = coordinator.hass
    fuel = coordinator.fuel
    hass.config_entries.async_update_subentry(fuel.entry, fuel.subentry, data=data)
    await coordinator.async_refresh()
    today = dt_util.now().date()
    if first > today:
        return Applied(None)
    from_day = max(first, today - timedelta(days=HISTORY_DAYS))
    result = await coordinator.rebuilder.async_rebuild(from_day)
    if coordinator.cost_stats is not None:
        await coordinator.cost_stats.async_rebuild()
    coordinator.async_update_listeners()
    return Applied(from_day, result.hours)
