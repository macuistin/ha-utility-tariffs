"""Reads what the store holds about the followed plan besides today's prices.

The plans followed before, the plan's earlier and later revisions, how complete its country is
and the published prices of a feed. A part that cannot be read is left out and logged, so a bad
file never hides today's prices.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from utility_tariffs_lib.tariff import PriceSeries, Revision, TariffDefinition, feed_of, series_runs
from utility_tariffs_lib.tariffstore import StoreError

from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_MANUAL,
    CONF_NAME,
    CONF_PAST_PLANS,
    CONF_PROVIDER,
    CONF_SUPPLY_AREA,
    CONF_SUPPLY_PROVIDER,
    CONF_SUPPLY_TARIFF,
    CONF_SWITCH_DAY,
    CONF_TARIFF,
)
from .country_reason import reason_for
from .manual import definition_from
from .plan_memory import PastPlan

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .fuel import Fuel
from .export_plan import export_of
from .helper.store_access import PriceStoreAccess, TariffStoreAccess

_LOGGER = logging.getLogger(__name__)
FEED_PAST_DAYS = 28  # what a high and a low price look like is read from this many past days
HISTORY_DAYS = 3 * 365  # how far back the tariff's earlier prices are read
REVISION_DAYS = 90  # a revision the store holds is listed this far ahead
STORE_ERRORS = (StoreError, OSError, ValueError, KeyError, TypeError)


class PlanReader:
    """Reads the store for one followed fuel."""

    def __init__(self, fuel: Fuel, access: TariffStoreAccess, prices: PriceStoreAccess) -> None:
        self._fuel = fuel
        self._access = access
        self._prices = prices

    async def past_plans(self, currency: str) -> tuple[PastPlan, ...]:
        """Each plan followed before, as it stood on its last day. One that cannot be read is
        left out, and its days are then priced under the plan that followed. Typed prices of an
        earlier plan are in *currency*, the home's."""
        found: list[PastPlan] = []
        for row in self._fuel.data.get(CONF_PAST_PLANS, ()):
            until = date.fromisoformat(row[CONF_SWITCH_DAY])
            try:
                plan = await self._plan_of(row, until, currency)
                found.append(PastPlan(until, row[CONF_NAME], plan))
            except STORE_ERRORS as err:
                _LOGGER.warning("The plan followed until %s could not be read: %s", until, err)
        return tuple(sorted(found, key=lambda plan: plan.until))

    async def _plan_of(
        self, row: Mapping[str, Any], until: date, currency: str
    ) -> TariffDefinition:
        if CONF_MANUAL in row:
            return definition_from(row[CONF_MANUAL], row[CONF_NAME], currency)
        return await self._access.async_definition(
            row[CONF_COUNTRY], row[CONF_PROVIDER], row[CONF_TARIFF], until - timedelta(days=1),
            area=row[CONF_AREA],
        )

    async def history(
        self, definition: TariffDefinition, today: date, feeds: tuple[str, ...]
    ) -> tuple[Revision, ...]:
        """Each set of prices the store holds from the last years to today, the oldest first.

        Empty for own rates and for prices from a feed, which have no revisions to compare.
        """
        if feeds or CONF_MANUAL in self._fuel.data:
            return ()
        where, area = self.where(), self._fuel.data[CONF_AREA]
        first = today - timedelta(days=HISTORY_DAYS)
        found: list[Revision] = []
        try:
            starts = [day for day, _number in await self._access.async_revision_starts(
                *where, first, today
            )]
            for day in dict.fromkeys(starts):
                found.append(
                    Revision(day, await self._access.async_definition(
                        *where, day, area=area, export=export_of(self._fuel.data)
                    ))
                )
        except STORE_ERRORS as err:
            _LOGGER.warning("The tariff's earlier prices could not be read: %s", err)
        # A plan whose prices have not moved in that time still has the prices it has now.
        return tuple(found) or (Revision(first, definition),)

    def where(self) -> tuple[str, str, str]:
        entry = self._fuel.data
        return entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF]

    async def country_status(self, language: str) -> tuple[str | None, str | None]:
        """How complete the store says this country is, and why. Nothing for own rates."""
        if CONF_MANUAL in self._fuel.data:
            return None, None
        try:
            row = (await self._access.async_countries()).get(self._fuel.data[CONF_COUNTRY])
        except STORE_ERRORS:
            return None, None
        if not row:
            return None, None
        return row.get("availability"), reason_for(row, language)

    def supply_keys(self) -> tuple[str, str, str, str] | None:
        """Country, provider, tariff and area of the supply plan, or None without one."""
        entry = self._fuel.data
        if CONF_SUPPLY_TARIFF not in entry:
            return None
        return (
            entry[CONF_COUNTRY], entry[CONF_SUPPLY_PROVIDER], entry[CONF_SUPPLY_TARIFF],
            entry.get(CONF_SUPPLY_AREA, "all"),
        )

    async def later_revisions(
        self, today: date, plan: tuple[str, str, str, str] | None = None
    ) -> list[Revision]:
        """The revisions the store already holds that start after today, with their definitions.
        One that cannot be read ends the list, so a bad future file never hides today's prices.
        The plan is the followed one, or the one *plan* names (country, provider, tariff, area)."""
        entry = self._fuel.data
        country, provider, tariff, area = plan or (
            entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF], entry[CONF_AREA]
        )
        found: list[Revision] = []
        try:
            starts = await self._access.async_revision_starts(
                country, provider, tariff, today, today + timedelta(days=REVISION_DAYS),
            )
            for first_day, _number in starts:
                later = await self._access.async_definition(
                    country, provider, tariff, first_day, area=area,
                    export=None if plan else export_of(entry),
                )
                found.append(Revision(first_day, later))
        except STORE_ERRORS as err:
            _LOGGER.warning("A later revision of the tariff could not be read: %s", err)
        return found

    async def read_feeds(
        self, names: tuple[str, ...], today: date
    ) -> dict[str, list[PriceSeries]]:
        """The runs of published prices for each series a tariff reads."""
        entry = self._fuel.data
        runs: dict[str, list[PriceSeries]] = {}
        for name in names:
            docs, _missing = await self._prices.async_days(
                entry[CONF_COUNTRY], feed_of(name), entry[CONF_AREA],
                today - timedelta(days=FEED_PAST_DAYS), today + timedelta(days=1),
            )
            runs[name] = series_runs(docs)
        return runs
