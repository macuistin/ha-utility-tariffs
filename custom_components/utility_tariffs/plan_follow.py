"""Following a plan that has ended to the plan the store names as the one that took over.

A promotional or fixed plan ends on a day, and the store says which plan follows it with
`replaced_by`. Several ended plans may name the same one. A household on the ended plan would
otherwise keep its last prices until the saved ones run out, so the move is made for it and a
repair says so. Without a successor, or without an area that fits, nothing changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from utility_tariffs_lib.tariffstore import StoreError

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

MAX_HOPS = 5  # plans followed from the ended one, so a loop in the store cannot run on
STORE_ERRORS = (StoreError, OSError, ValueError, KeyError, TypeError)
PLAN_KEYS = (CONF_PROVIDER, CONF_TARIFF, CONF_AREA, CONF_NAME)


@dataclass(frozen=True)
class Successor:
    """The plan named as taking over, the areas it holds and the first day on it."""

    plan: tuple[str, str]
    areas: dict[str, str]
    first_day: date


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
    here = {key: current[key] for key in PLAN_KEYS}
    past = [dict(row) for row in current.get(CONF_PAST_PLANS, ())]
    seen = {(here[CONF_PROVIDER], here[CONF_TARIFF])}
    try:
        for _ in range(MAX_HOPS):
            step = await _next(access, current, here, seen)
            if step is None:
                return None
            following, first_day = step
            past.append({
                CONF_COUNTRY: current[CONF_COUNTRY], **here, CONF_SWITCH_DAY: first_day.isoformat(),
            })
            seen.add((following[CONF_PROVIDER], following[CONF_TARIFF]))
            if await _in_force(access, current[CONF_COUNTRY], following, today):
                data = {k: v for k, v in current.items() if k not in PLAN_KEYS}
                data.update(following)
                data[CONF_PAST_PLANS] = past
                return Move(data, first_day, current[CONF_NAME], following[CONF_NAME])
            here = following
    except STORE_ERRORS:
        return None
    return None


async def _in_force(
    access: TariffStoreAccess, country: str, plan: Mapping[str, str], today: date
) -> bool:
    state = await access.async_tariff_state(
        country, plan[CONF_PROVIDER], plan[CONF_TARIFF], today
    )
    return state == "current"


async def _next(
    access: TariffStoreAccess, current: Mapping[str, Any], here: Mapping[str, str],
    seen: set[tuple[str, str]],
) -> tuple[dict[str, str], date] | None:
    """The plan that follows *here*, with its area, and the first day on it."""
    country = current[CONF_COUNTRY]
    target = await access.async_replaced_by(country, here[CONF_PROVIDER], here[CONF_TARIFF])
    if target is None or target in seen:
        return None
    rows = await access.async_revision_rows(country, here[CONF_PROVIDER], here[CONF_TARIFF])
    ends = rows[max(rows, key=int)].get("effective_to")
    if not ends:
        return None
    first_day = date.fromisoformat(ends)
    areas = await access.async_areas(country, *target, first_day)
    area = await _area(access, (current, here), Successor(target, areas, first_day))
    if area is None:
        return None
    definition = await access.async_definition(country, *target, first_day, area=area)
    name = f"{definition.provider.name} {definition.name}"
    if len(areas) > 1:
        name += f" ({areas[area]})"
    plan = {CONF_PROVIDER: target[0], CONF_TARIFF: target[1], CONF_AREA: area, CONF_NAME: name}
    return plan, first_day


async def _area(
    access: TariffStoreAccess, followed: tuple[Mapping[str, Any], Mapping[str, str]],
    after: Successor,
) -> str | None:
    """The area of the new plan that fits the household, or None when none is certain."""
    current, here = followed
    target, areas, first_day = after.plan, after.areas, after.first_day
    if len(areas) == 1:
        return next(iter(areas))
    country = current[CONF_COUNTRY]
    region = current.get(CONF_REGION)
    if region is None:
        old = await access.async_definition(
            country, here[CONF_PROVIDER], here[CONF_TARIFF], first_day - timedelta(days=1),
            area=here[CONF_AREA],
        )
        region = old.region
    if region is None:
        return None
    return await access.async_area_for_region(country, *target, first_day, region)
