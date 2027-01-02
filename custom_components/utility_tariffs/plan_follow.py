"""Following a plan that has ended to the plan the store names as the one that took over.

A household on the ended plan would otherwise keep its last prices until the saved ones run out, so
the move is made for it and a repair says so. The library finds the plan that took over. This module
turns it into the settings to save. Without a successor, or without an area that fits, nothing
changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from utility_tariffs_lib.tariffaccess import READ_ERRORS, PlanPlace, find_successors

from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_NAME,
    CONF_PAST_PLANS,
    CONF_PROVIDER,
    CONF_REGION,
    CONF_SWITCH_DAY,
    CONF_TARIFF,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .helper.store_access import TariffStoreAccess


@dataclass(frozen=True)
class Move:
    """The data to save for a household that follows a plan that has ended."""

    data: dict[str, Any]  # the fuel's settings with the new plan and the plans before it
    first_day: date  # the first day priced on the plan that took over
    old_name: str
    new_name: str


async def find_move(
    access: TariffStoreAccess, current: Mapping[str, Any], today: date
) -> Move | None:
    """The move to the plan in force that follows the ended one, or None when there is none."""
    place = PlanPlace(
        current[CONF_COUNTRY], current[CONF_PROVIDER], current[CONF_TARIFF], current[CONF_AREA]
    )
    try:
        steps = await find_successors(access, place, today, current.get(CONF_REGION))
    except READ_ERRORS:
        return None
    if not steps:
        return None
    past = [dict(row) for row in current.get(CONF_PAST_PLANS, ())]
    followed = _plan(place, current[CONF_NAME])
    for step in steps:
        past.append({
            CONF_COUNTRY: place.country, **followed, CONF_SWITCH_DAY: step.first_day.isoformat(),
        })
        followed = _plan(step.place, step.name)
    data = {**current, **followed, CONF_PAST_PLANS: past}
    return Move(data, steps[-1].first_day, current[CONF_NAME], steps[-1].name)


def _plan(place: PlanPlace, name: str) -> dict[str, str]:
    return {
        CONF_PROVIDER: place.provider, CONF_TARIFF: place.tariff, CONF_AREA: place.area,
        CONF_NAME: name,
    }
