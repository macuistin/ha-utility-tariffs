"""Reads what the store holds about the followed plan besides today's prices.

The plans followed before, the plan's earlier and later revisions, how complete its country is
and the published prices of a feed. A part that cannot be read is left out and logged, so a bad
file never hides today's prices.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from utility_tariffs_lib.tariff import (
    PriceSeries,
    Revision,
    TariffDefinition,
    feed_of,
    series_names,
    series_runs,
)
from utility_tariffs_lib.tariffstore import StoreError

from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_MANUAL,
    CONF_MARKET_AREA,
    CONF_NAME,
    CONF_PAST_PLANS,
    CONF_PROVIDER,
    CONF_QUANTITY_UNIT,
    CONF_SERVICE,
    CONF_SUPPLY_AREA,
    CONF_SUPPLY_PROVIDER,
    CONF_SUPPLY_TARIFF,
    CONF_SWITCH_DAY,
    CONF_TARIFF,
)
from .country_reason import CountryStatus, status_of
from .manual import definition_from, feed_place, priced_in
from .plan_memory import PastPlan

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from .fuel import Fuel
from .export_plan import export_of
from .helper.store_access import PriceStoreAccess, TariffStoreAccess

_LOGGER = logging.getLogger(__name__)
FEED_PAST_DAYS = 28  # what a high and a low price look like is read from this many past days
HISTORY_DAYS = 3 * 365  # how far back the tariff's earlier prices are read
REVISION_DAYS = 90  # a revision the store holds is listed this far ahead
SETTLED_DAYS = 7  # a feed's day this old is not published any more, so it is asked for once
STORE_ERRORS = (StoreError, OSError, ValueError, KeyError, TypeError)


class PlanReader:
    """Reads the store for one followed fuel."""

    def __init__(self, fuel: Fuel, access: TariffStoreAccess, prices: PriceStoreAccess) -> None:
        self._fuel = fuel
        self._access = access
        self._prices = prices
        # The day files of past days already read, None for a day the feed never published.
        self._read_days: dict[tuple[str, str, str, date], dict[str, Any] | None] = {}

    def forget_prices(self) -> None:
        """Read every day file of a feed again the next time prices are asked for."""
        self._read_days.clear()

    async def past_plans(self, currency: str) -> tuple[PastPlan, ...]:
        """Each plan followed before, as it stood on its last day. One that cannot be read is
        left out, and its days are then priced under the plan that followed. Typed prices of an
        earlier plan are in *currency*, the home's."""
        found: list[PastPlan] = []
        for row in self._fuel.data.get(CONF_PAST_PLANS, ()):
            until = date.fromisoformat(row[CONF_SWITCH_DAY])
            try:
                plan = await self._plan_of(row, until, currency)
                on_market = row.get(CONF_MANUAL, {}).get(CONF_MARKET_AREA)
                where = None if CONF_MANUAL in row and not on_market else feed_place(row)
                found.append(PastPlan(until, row[CONF_NAME], plan, where))
            except STORE_ERRORS as err:
                _LOGGER.warning("The plan followed until %s could not be read: %s", until, err)
        return tuple(sorted(found, key=lambda plan: plan.until))

    async def _plan_of(
        self, row: Mapping[str, Any], until: date, currency: str
    ) -> TariffDefinition:
        if CONF_MANUAL in row:
            unit = priced_in({**row, CONF_SERVICE: self._fuel.service})
            rates = {**row[CONF_MANUAL], CONF_QUANTITY_UNIT: unit}
            return definition_from(rates, row[CONF_NAME], currency)
        return await self._access.async_definition(
            row[CONF_COUNTRY], row[CONF_PROVIDER], row[CONF_TARIFF], until - timedelta(days=1),
            area=row[CONF_AREA],
        )

    async def history(
        self, definition: TariffDefinition, today: date, feeds: tuple[str, ...],
        plan: tuple[str, str, str, str] | None = None,
    ) -> tuple[Revision, ...]:
        """Each set of prices the store holds from the last years to today, the oldest first.

        Empty for own rates and for prices from a feed, which have no revisions to compare. The
        plan is the followed one, or the one *plan* names (country, provider, tariff, area).
        """
        if feeds or CONF_MANUAL in self._fuel.data:
            return ()
        country, provider, tariff, area = plan or (*self.where(), self._fuel.data[CONF_AREA])
        where = (country, provider, tariff)
        export = None if plan else export_of(self._fuel.data)
        first = today - timedelta(days=HISTORY_DAYS)
        found: list[Revision] = []
        try:
            starts = [day for day, _number in await self._access.async_revision_starts(
                *where, first, today
            )]
            for day in dict.fromkeys(starts):
                found.append(
                    Revision(day, await self._access.async_definition(
                        *where, day, area=area, export=export
                    ))
                )
        except STORE_ERRORS as err:
            _LOGGER.warning("The tariff's earlier prices could not be read: %s", err)
        # A plan whose prices have not moved in that time still has the prices it has now.
        return tuple(found) or (Revision(first, definition),)

    def where(self) -> tuple[str, str, str]:
        entry = self._fuel.data
        return entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF]

    async def country_status(self, language: str) -> CountryStatus:
        """How complete the store says this country is, and why. Nothing for own rates."""
        if CONF_MANUAL in self._fuel.data:
            return CountryStatus()
        try:
            row = (await self._access.async_countries()).get(self._fuel.data[CONF_COUNTRY])
        except STORE_ERRORS:
            return CountryStatus()
        return status_of(row, language, paired=CONF_SUPPLY_TARIFF in self._fuel.data)

    def supply_keys(self) -> tuple[str, str, str, str] | None:
        """Country, provider, tariff and area of the supply plan, or None without one."""
        entry = self._fuel.data
        if CONF_SUPPLY_TARIFF not in entry:
            return None
        return (
            entry[CONF_COUNTRY], entry[CONF_SUPPLY_PROVIDER], entry[CONF_SUPPLY_TARIFF],
            entry.get(CONF_SUPPLY_AREA, "all"),
        )

    async def definition_on(
        self, plan: tuple[str, str, str, str], today: date, export: str | None = None
    ) -> tuple[TariffDefinition, date | None]:
        """The plan's definition today. When its prices have just run out, the last ones held,
        with the day they were last in force. A StoreError when the store has neither."""
        country, provider, tariff, area = plan
        try:
            definition = await self._access.async_definition(
                country, provider, tariff, today, area=area, export=export
            )
        except StoreError:
            last = await self._access.async_last_priced_day(country, provider, tariff, today)
            if last is None:
                raise
            definition = await self._access.async_definition(
                country, provider, tariff, last, area=area, export=export
            )
            return definition, last
        return definition, None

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
        self, names: Sequence[str], span: tuple[date, date], where: tuple[str, str] | None = None
    ) -> dict[str, list[dict[str, Any]]]:
        """The day files held, from the first day of *span* to the last, for each series a tariff
        reads. *where* is the country and the area, else those of the followed plan."""
        if not names:
            return {}
        country, area = where or feed_place(self._fuel.data)
        return {
            name: await self._day_files((country, feed_of(name), area), span) for name in names
        }

    async def _day_files(
        self, feed: tuple[str, str, str], span: tuple[date, date]
    ) -> list[dict[str, Any]]:
        """The day files of a feed. A past day is read once, as its prices do not change."""
        first, last = span
        days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
        settled = last - timedelta(days=SETTLED_DAYS)
        unread = [day for day in days if (*feed, day) not in self._read_days]
        for run_first, run_last in _runs_of(unread):
            docs, missing = await self._prices.async_days(*feed, run_first, run_last)
            self._read_days |= {(*feed, date.fromisoformat(str(d["date"]))): d for d in docs}
            self._read_days |= {(*feed, day): None for day in missing if day < settled}
        held = [doc for day in days if (doc := self._read_days.get((*feed, day))) is not None]
        for day in days:  # the last days can still be corrected or added to
            if day >= last - timedelta(days=2):
                self._read_days.pop((*feed, day), None)
        return held

    async def bill_prices(
        self,
        names: Sequence[str],
        past: Sequence[PastPlan],
        span: tuple[date, date],
    ) -> dict[str, list[PriceSeries]]:
        """The published prices that price the energy recorded over *span*, by series name: those
        of each earlier plan for the days it was followed, then those of the plan followed now."""
        read = (*names, *feed_names([plan.definition for plan in past]))
        docs: dict[str, list[dict[str, Any]]] = {name: [] for name in read}
        start, last = span
        for plan in past:
            until = min(plan.until - timedelta(days=1), last)
            if plan.prices_at is not None and start <= until:
                held = await self.read_feeds(
                    feed_names([plan.definition]), (start, until), plan.prices_at
                )
                for name, found in held.items():
                    docs[name].extend(found)
            start = max(start, plan.until)
        if start <= last:
            for name, found in (await self.read_feeds(names, (start, last))).items():
                docs[name].extend(found)
        return {name: series_runs(found) for name, found in docs.items()}


def feed_names(definitions: Sequence[TariffDefinition]) -> tuple[str, ...]:
    """Every price series some plans buy energy on, each once."""
    return tuple(dict.fromkeys(
        name
        for definition in definitions
        for name in series_names(definition)
    ))


def _runs_of(days: Sequence[date]) -> Iterator[tuple[date, date]]:
    """The first and the last day of each unbroken run of *days*, given in order."""
    first = last = None
    for day in days:
        if last is not None and first is not None and day != last + timedelta(days=1):
            yield first, last
            first = day
        first, last = first or day, day
    if first is not None and last is not None:
        yield first, last
