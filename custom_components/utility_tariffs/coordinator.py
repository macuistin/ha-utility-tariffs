"""Holds the followed tariff and its prices over time.

The definition is read from the store at start-up and every night shortly after midnight. A store
that cannot be read changes nothing: the prices already held keep working. Sensors work out the
current slot from the held prices, so the coordinator also wakes them at every half hour.

A tariff with fixed prices is priced for the next fortnight, with every revision the store already
holds for that time. A tariff on a price feed (Agile) is priced from the published half-hourly
prices: the last 28 days, for what a high and a low price look like, and as far ahead as they are
published. Tomorrow's prices appear in the afternoon, so from 16:00 to 20:00 the feed is read
again every half hour until they are held. Nothing is guessed for the part not yet published.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change, async_track_utc_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import (
    MarginalPrices,
    PriceSeries,
    PriceSlot,
    PriceStats,
    Revision,
    TariffDefinition,
    bill_period_bounds,
    feed_of,
    known_until,
    marginal_prices,
    no_holidays,
    price_stats,
    price_timeline,
    series_names,
    series_runs,
)
from utility_tariffs_lib.tariffstore import StoreError

from .bill_period import period_dates, period_rules
from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_MANUAL,
    CONF_NAME,
    CONF_PAST_PLANS,
    CONF_PROVIDER,
    CONF_SWITCH_DAY,
    CONF_TARIFF,
    DOMAIN,
)
from .country_reason import reason_for
from .discounts import DiscountEnd, discount_end, ends_soon, price_text, with_discounts
from .freshness import STATUS_CURRENT, days_unreached, plan_ending, plan_status
from .fuel import Fuel
from .manual import definition_from, uses_holidays
from .plan_memory import PastPlan
from .price_rebuild import PriceRebuilder, revisions_since
from .store import price_access, store_access

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .accountant import EnergyAccountant
    from .cost_statistics import CostStatistics
    from .helper.store_access import PriceStoreAccess, TariffStoreAccess
    from .plan_ranker import PlanRanker

_LOGGER = logging.getLogger(__name__)
FIXED_HORIZON_DAYS = 14  # a fixed tariff is priced this far ahead, over every revision known
FEED_HORIZON_DAYS = 2  # a feed is read to the end of tomorrow, the furthest it is ever published
PAST_DAYS = 1  # yesterday, so the previous price is known just after midnight
FEED_PAST_DAYS = 28  # what a high and a low price look like is read from this many past days
HISTORY_DAYS = 3 * 365  # how far back the tariff's earlier prices are read
REVISION_DAYS = 90  # a revision the store holds is listed this far ahead
PRICES_DUE_HOUR = 16  # tomorrow's Agile prices appear in the afternoon
PRICES_LATE_HOUR = 22  # and a repair is raised when they are still missing at night
ISSUE_PRICES_LATE = "prices_not_published"
ISSUE_PLAN_ENDING = "plan_ending"
ISSUE_DISCOUNT_ENDING = "discount_ending"
ISSUE_STORE_UNREACHED = "store_unreached"
ISSUE_PLAN_ENDED = "plan_ended"
ISSUE_PLAN_WITHDRAWN = "plan_withdrawn"
STORE_ERRORS = (StoreError, OSError, ValueError, KeyError, TypeError)


class Coordinators(dict[str, "TariffCoordinator"]):
    """The loaded fuels by subentry id, and the ids of fuels left out because their plan is gone."""

    def __init__(self) -> None:
        super().__init__()
        self.ended: set[str] = set()


type TariffConfigEntry = ConfigEntry[Coordinators]


@dataclass(frozen=True)
class TariffData:
    """The tariff in force and its prices from local midnight for two days."""

    definition: TariffDefinition
    slots: tuple[PriceSlot, ...]
    holidays_known: bool  # False when the store holds no public holidays for the period
    is_holiday: Callable[[date], bool] = no_holidays
    revisions: tuple[Revision, ...] = ()  # the definition in force and any that start later
    feeds: tuple[str, ...] = ()  # the price feeds the tariff reads, empty for fixed prices
    horizon_end: datetime | None = None  # how far ahead the prices were asked for
    read_at: datetime | None = None  # when the store was last read, UTC. Unchanged on a failed read
    country_availability: str | None = None  # "available" or "partial", from the store's index
    country_reason: str | None = None  # what the store says is missing for a partial country
    period_revisions: tuple[Revision, ...] = ()  # in force this bill period, if several
    history: tuple[Revision, ...] = ()  # each set of prices the store holds for the last years
    past_plans: tuple[PastPlan, ...] = ()  # the plans followed before this one, oldest first

    @property
    def on_a_feed(self) -> bool:
        return bool(self.feeds)

    def known_until(self, moment: datetime) -> datetime | None:
        """The end of the run of prices known from *moment*, or None when none is held."""
        return known_until(self.slots, moment)

    def slot_at(self, moment: datetime) -> PriceSlot | None:
        for slot in self.slots:
            if slot.start <= moment < slot.end:
                return slot
        return None

    def next_change(self, moment: datetime) -> PriceSlot | None:
        """The first slot that starts after *moment* with a different import price."""
        current = self.slot_at(moment)
        for slot in self.slots:
            if slot.start > moment and (
                current is None or (slot.import_band, slot.import_price)
                != (current.import_band, current.import_price)
            ):
                return slot
        return None


    def previous_change(self, moment: datetime) -> PriceSlot | None:
        """The last slot before *moment* whose import price differs from the one in force."""
        current = self.slot_at(moment)
        for slot in reversed(self.slots):
            if slot.end <= moment and (
                current is None or (slot.import_band, slot.import_price)
                != (current.import_band, current.import_price)
            ):
                return slot
        return None

    @cached_property
    def marginal(self) -> MarginalPrices:
        """What one more kWh costs or earns in each band, worked out once per read."""
        return marginal_prices(self.definition)

    def day_stats(self, moment: datetime, flow: Literal["import", "export"]) -> PriceStats | None:
        """The prices over the local day holding *moment*, in the tariff's time zone."""
        local = moment.astimezone(self.definition.timezone)
        start = datetime.combine(local.date(), datetime.min.time(), self.definition.timezone)
        return price_stats(self.slots, start, start + timedelta(days=1), flow)


class TariffCoordinator(DataUpdateCoordinator[TariffData]):
    """Reads the tariff and keeps its price series."""

    config_entry: TariffConfigEntry

    def __init__(  # noqa: PLR0913
        self,
        hass: HomeAssistant,
        entry: TariffConfigEntry,
        subentry_id: str,
        access: TariffStoreAccess | None = None,
        prices: PriceStoreAccess | None = None,
    ) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=None
        )
        self.fuel = Fuel(entry, subentry_id)
        self._access = access if access is not None else store_access(hass, self.fuel.service)
        self._prices = prices if prices is not None else price_access(hass)
        # Set at start-up when the user has chosen an energy meter. None means no bill is kept.
        self.accountant: EnergyAccountant | None = None
        # Set with the accountant: the ranking of every store plan over the last whole bill.
        self.ranker: PlanRanker | None = None
        # Set with the accountant: the cost the Energy dashboard reads, written as statistics.
        self.cost_stats: CostStatistics | None = None
        # "ended" or "withdrawn" while the store can no longer give this plan's prices.
        self._gone: str | None = None
        self.rebuilder = PriceRebuilder(hass, self)
        # What was worked out since the listeners were last told to update, by name.
        self._once: dict[str, Any] = {}

    def once[T](self, name: str, work: Callable[[], T]) -> T:
        """What *work* gives, worked out once until the listeners are next told to update."""
        if name not in self._once:
            self._once[name] = work()
        found: T = self._once[name]
        return found

    @callback
    def async_update_listeners(self) -> None:
        """Forget what was worked out for the last update, then tell every listener."""
        self._once.clear()
        super().async_update_listeners()

    @property
    def service(self) -> str:
        return self.fuel.service

    @property
    def access(self) -> TariffStoreAccess:
        return self._access

    @property
    def prices(self) -> PriceStoreAccess:
        return self._prices

    @property
    def plan_gone(self) -> bool:
        """Whether the plan is ended or withdrawn and no saved prices are held to use instead."""
        return self._gone is not None and self.data is None

    def discount_end(self, today: date) -> DiscountEnd | None:
        """The next day a discount ends, with the revision at the standard rate that follows."""
        if self.data is None:
            return None
        return discount_end(self.data.revisions, self.fuel.options, today)

    def plan_status(self, today: date) -> str:
        """The plan's status, from the data held and what the store last said about it."""
        if self.data is None:
            return self._gone or STATUS_CURRENT
        return plan_status(self.data, today, self._gone)

    async def async_refresh_store(self, *, clear: bool = False) -> None:
        """Read the store again now. With *clear*, the saved files are deleted first."""
        if clear:
            await self._access.async_clear_cache()
            await self._prices.async_clear_cache()
        else:
            await self._access.async_refresh()
        await self.async_refresh()

    async def _async_setup(self) -> None:
        """Read again every night, and wake the sensors at every half hour."""

        @callback
        def tick(_now: datetime) -> None:
            if self.data is not None:
                self.async_update_listeners()

        @callback
        def nightly(_now: datetime) -> None:
            self.fuel.async_create_background_task(
                self.hass, self.async_request_refresh(), "utility_tariffs nightly read"
            )

        self.fuel.async_on_unload(
            async_track_utc_time_change(self.hass, tick, minute=(0, 30), second=0)
        )
        self.fuel.async_on_unload(
            async_track_time_change(self.hass, nightly, hour=0, minute=5, second=0)
        )

        @callback
        def afternoon(now: datetime) -> None:
            if self.data is not None and self.data.on_a_feed and self._tomorrow_missing(now):
                self.fuel.async_create_background_task(
                    self.hass, self.async_request_refresh(), "utility_tariffs price read"
                )

        self.fuel.async_on_unload(
            async_track_time_change(
                self.hass, afternoon, hour=range(PRICES_DUE_HOUR, PRICES_LATE_HOUR),
                minute=(2, 32), second=0,
            )
        )

    def tomorrow_known(self, now: datetime) -> bool:
        """Whether the held prices reach the end of tomorrow, local time."""
        return self.data is not None and not self._tomorrow_missing(now)

    def _tomorrow_missing(self, now: datetime) -> bool:
        """Whether the held prices stop before the end of tomorrow, local time."""
        if self.data is None:
            return False
        zone = self.data.definition.timezone
        local = now.astimezone(zone)
        end = datetime.combine(
            local.date() + timedelta(days=FEED_HORIZON_DAYS), datetime.min.time(), zone
        )
        reached = self.data.known_until(now)
        return reached is None or reached < end

    async def _async_update_data(self) -> TariffData:
        today = dt_util.now().date()
        try:
            data = await self._read(today)
        except STORE_ERRORS as err:
            self._gone = await self._gone_state(today)
            self._set_gone_issues()
            if self._gone is not None and self.data is None:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key=f"plan_{self._gone}",
                    translation_placeholders={"tariff": self.fuel.title},
                ) from err
            if self.data is not None:
                _LOGGER.warning("The tariff store could not be read, keeping saved prices: %s", err)
                self._check_freshness(self.data)
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="store_unreadable",
                translation_placeholders={"error": str(err)},
            ) from err
        self._gone = None
        self._set_gone_issues()
        self._check_freshness(data)
        self.fuel.async_create_background_task(
            self.hass, self._check_corrections(), "utility_tariffs correction check"
        )
        return data

    async def _check_corrections(self) -> None:
        """Look for a corrected revision and, by the chosen mode, rebuild the saved prices."""
        try:
            await self.rebuilder.async_check()
        except (*STORE_ERRORS, HomeAssistantError) as err:
            _LOGGER.warning("Could not check the tariff for a correction: %s", err)

    async def _gone_state(self, today: date) -> str | None:
        """"ended" or "withdrawn" when the store says the plan is no longer offered, else None.
        A store that cannot be reached says nothing, so the plan is not called ended then."""
        entry = self.fuel.data
        if CONF_MANUAL in entry:
            return None
        try:
            state = await self._access.async_tariff_state(
                entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF], today
            )
        except STORE_ERRORS:
            return None
        return None if state == STATUS_CURRENT else state

    def _set_gone_issues(self) -> None:
        """Raise the repair for an ended or withdrawn plan. Clear the one that no longer holds."""
        title = {"tariff": self.fuel.title}
        self._set_issue(ISSUE_PLAN_ENDED, title if self._gone == "ended" else None)
        self._set_issue(ISSUE_PLAN_WITHDRAWN, title if self._gone == "withdrawn" else None)

    def _check_freshness(self, data: TariffData) -> None:
        """Raise a repair when the plan is about to end or the store has not been reached for days.
        Each clears itself once the cause has gone."""
        now = dt_util.now()
        title = self.fuel.title
        discount = discount_end(data.revisions, self.fuel.options, now.date())
        self._set_issue(
            ISSUE_DISCOUNT_ENDING,
            {
                "tariff": title,
                "date": discount.day.isoformat(),
                "price": price_text(discount.standard.definition),
            } if discount is not None and ends_soon(discount, now.date()) else None,
        )
        if CONF_MANUAL in self.fuel.data:
            return
        ending = plan_ending(data, now.date())
        self._set_issue(
            ISSUE_PLAN_ENDING,
            None if ending is None else {"tariff": title, "date": ending.isoformat()},
        )
        unreached = days_unreached(data, now)
        self._set_issue(
            ISSUE_STORE_UNREACHED,
            None if unreached is None else {"tariff": title, "days": str(unreached)},
        )

    def _set_issue(self, key: str, placeholders: dict[str, str] | None) -> None:
        """Raise the repair with its text, or clear it when there are no placeholders."""
        issue = f"{key}_{self.fuel.subentry_id}"
        if placeholders is None:
            ir.async_delete_issue(self.hass, DOMAIN, issue)
            return
        ir.async_create_issue(
            self.hass, DOMAIN, issue, is_fixable=False, severity=ir.IssueSeverity.WARNING,
            translation_key=key, translation_placeholders=placeholders,
        )

    async def _read(self, today: date) -> TariffData:
        entry = self.fuel.data
        holidays_known = True
        is_holiday: Callable[[date], bool]
        if CONF_MANUAL in entry:  # the household's own rates: priced here, holidays from the store
            rates = entry[CONF_MANUAL]
            definition = definition_from(rates, entry[CONF_NAME])
            is_holiday = no_holidays
            if uses_holidays(rates):
                try:
                    is_holiday = await self._access.async_is_holiday(rates["country"], None)
                except STORE_ERRORS:
                    holidays_known = False
            revisions = with_discounts([Revision(today, definition)], self.fuel.options)
        else:
            definition = await self._access.async_definition(
                entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF], today,
                area=entry[CONF_AREA],
            )
            try:
                is_holiday = await self._access.async_is_holiday(
                    entry[CONF_COUNTRY], definition.region
                )
            except StoreError:
                is_holiday, holidays_known = no_holidays, False
            revisions = with_discounts(
                [Revision(today, definition), *await self._later_revisions(today)],
                self.fuel.options,
            )
        definition = revisions[0].definition  # today's, with any discount that ended already gone
        availability, reason = await self._country_status()
        names = tuple(dict.fromkeys(n for r in revisions for n in series_names(r.definition)))
        runs = await self._read_feeds(names, today)
        start, end = self._range(definition, today, feed=bool(names))
        try:
            slots = await self.hass.async_add_executor_job(
                price_timeline, revisions, start, end, runs, is_holiday
            )
        except StoreError:  # a year the store holds no holidays for
            holidays_known = False
            slots = await self.hass.async_add_executor_job(
                price_timeline, revisions, start, end, runs, no_holidays
            )
        return TariffData(
            definition, slots, holidays_known, is_holiday, tuple(revisions),
            tuple(feed_of(name) for name in names), end, self._read_time(), availability, reason,
            await self._period_revisions(definition, is_holiday, today, names),
            await self._history(definition, today, names),
            await self._past_plans(),
        )

    async def _past_plans(self) -> tuple[PastPlan, ...]:
        """Each plan followed before, as it stood on its last day. One that cannot be read is
        left out, and its days are then priced under the plan that followed."""
        found: list[PastPlan] = []
        for row in self.fuel.data.get(CONF_PAST_PLANS, ()):
            until = date.fromisoformat(row[CONF_SWITCH_DAY])
            try:
                found.append(PastPlan(until, row[CONF_NAME], await self._plan_of(row, until)))
            except STORE_ERRORS as err:
                _LOGGER.warning("The plan followed until %s could not be read: %s", until, err)
        return tuple(sorted(found, key=lambda plan: plan.until))

    async def _plan_of(self, row: Mapping[str, Any], until: date) -> TariffDefinition:
        if CONF_MANUAL in row:
            return definition_from(row[CONF_MANUAL], row[CONF_NAME])
        return await self._access.async_definition(
            row[CONF_COUNTRY], row[CONF_PROVIDER], row[CONF_TARIFF], until - timedelta(days=1),
            area=row[CONF_AREA],
        )

    async def _history(
        self, definition: TariffDefinition, today: date, feeds: tuple[str, ...]
    ) -> tuple[Revision, ...]:
        """Each set of prices the store holds from the last years to today, the oldest first.

        Empty for own rates and for prices from a feed, which have no revisions to compare.
        """
        if feeds or CONF_MANUAL in self.fuel.data:
            return ()
        where, area = self._where(), self.fuel.data[CONF_AREA]
        first = today - timedelta(days=HISTORY_DAYS)
        found: list[Revision] = []
        try:
            starts = [day for day, _number in await self._access.async_revision_starts(
                *where, first, today
            )]
            for day in dict.fromkeys(starts):
                found.append(
                    Revision(day, await self._access.async_definition(*where, day, area=area))
                )
        except STORE_ERRORS as err:
            _LOGGER.warning("The tariff's earlier prices could not be read: %s", err)
        # A plan whose prices have not moved in that time still has the prices it has now.
        return tuple(found) or (Revision(first, definition),)

    async def _period_revisions(
        self, definition: TariffDefinition, is_holiday: Callable[[date], bool], today: date,
        feeds: tuple[str, ...],
    ) -> tuple[Revision, ...]:
        """The definitions in force in this bill period, or none when it had only one."""
        if feeds:
            return ()
        rules = period_rules(self.fuel.options, is_holiday)
        start_day, months, start_month = period_dates(definition, rules)
        first, _ = bill_period_bounds(start_day, today, months, start_month)
        if CONF_MANUAL in self.fuel.data:
            found = [Revision(first, definition)]
        else:
            try:
                starts = await self._access.async_revision_starts(
                    *self._where(), first, today
                )
                found = await revisions_since(self, first, today) if starts else [
                    Revision(first, definition)
                ]
            except StoreError:
                return ()
        # More than one means a price or a discount changed inside this bill period.
        period = with_discounts(found, self.fuel.options)
        return tuple(period) if len(period) > 1 else ()

    def _where(self) -> tuple[str, str, str]:
        entry = self.fuel.data
        return entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF]

    async def _country_status(self) -> tuple[str | None, str | None]:
        """How complete the store says this country is, and why. Nothing for own rates."""
        if CONF_MANUAL in self.fuel.data:
            return None, None
        try:
            row = (await self._access.async_countries()).get(self.fuel.data[CONF_COUNTRY])
        except STORE_ERRORS:
            return None, None
        if not row:
            return None, None
        return row.get("availability"), reason_for(row, self.hass.config.language)

    def _read_time(self) -> datetime | None:
        """Now, unless the store was unreachable and the answer came from saved files: then the
        time of the last real read stays, so the age of the prices is not hidden."""
        if self._access.offline:
            return None if self.data is None else self.data.read_at
        return dt_util.utcnow()

    @staticmethod
    def _range(
        definition: TariffDefinition, today: date, *, feed: bool
    ) -> tuple[datetime, datetime]:
        midnight = datetime.min.time()
        past = timedelta(days=FEED_PAST_DAYS if feed else PAST_DAYS)
        ahead = timedelta(days=FEED_HORIZON_DAYS if feed else FIXED_HORIZON_DAYS)
        return (
            datetime.combine(today - past, midnight, definition.timezone),
            datetime.combine(today + ahead, midnight, definition.timezone),
        )

    async def _later_revisions(self, today: date) -> list[Revision]:
        """The revisions the store already holds that start after today, with their definitions.
        One that cannot be read ends the list, so a bad future file never hides today's prices."""
        entry = self.fuel.data
        found: list[Revision] = []
        try:
            starts = await self._access.async_revision_starts(
                entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF], today,
                today + timedelta(days=REVISION_DAYS),
            )
            for first_day, _number in starts:
                later = await self._access.async_definition(
                    entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF], first_day,
                    area=entry[CONF_AREA],
                )
                found.append(Revision(first_day, later))
        except STORE_ERRORS as err:
            _LOGGER.warning("A later revision of the tariff could not be read: %s", err)
        return found

    async def _read_feeds(
        self, names: tuple[str, ...], today: date
    ) -> dict[str, list[PriceSeries]]:
        """The runs of published prices for each series a tariff reads."""
        entry = self.fuel.data
        runs: dict[str, list[PriceSeries]] = {}
        for name in names:
            docs, _missing = await self._prices.async_days(
                entry[CONF_COUNTRY], feed_of(name), entry[CONF_AREA],
                today - timedelta(days=FEED_PAST_DAYS), today + timedelta(days=1),
            )
            runs[name] = series_runs(docs)
        self._check_published(names, runs)
        return runs

    def _check_published(self, names: tuple[str, ...], runs: dict[str, list[PriceSeries]]) -> None:
        """Raise a repair when tomorrow's prices are still missing late in the evening."""
        if not names:
            return
        now = dt_util.now()
        wanted = datetime.combine(
            now.date() + timedelta(days=FEED_HORIZON_DAYS), datetime.min.time(), now.tzinfo
        )
        held = all(found and found[-1].end >= wanted for found in runs.values())
        issue = f"{ISSUE_PRICES_LATE}_{self.fuel.subentry_id}"
        if held:
            ir.async_delete_issue(self.hass, DOMAIN, issue)
        elif now.hour >= PRICES_LATE_HOUR:
            ir.async_create_issue(
                self.hass, DOMAIN, issue, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_PRICES_LATE,
                translation_placeholders={"tariff": self.fuel.title},
            )
