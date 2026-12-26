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

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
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
)
from utility_tariffs_lib.tariffstore import StoreError

from .bill_period import period_dates, period_rules
from .const import (
    CONF_AREA,
    CONF_COUNTRY,
    CONF_MANUAL,
    CONF_NAME,
    CONF_PROVIDER,
    CONF_TARIFF,
    DOMAIN,
    SERVICE_CUSTOM,
    SERVICE_ELECTRICITY,
)
from .day_classes import DayClasses, EventCalendar, class_lists, classes_on
from .discounts import DiscountEnd, discount_end, with_discounts
from .export_plan import export_of
from .freshness import STATUS_CURRENT, STATUS_ENDED, plan_status
from .fuel import Fuel
from .helper.service_access import refresh_delay_for
from .labels import Labels, async_labels
from .manual import changes_of, revisions_of, uses_holidays
from .pair import merge_slots
from .plan_follow import find_move
from .plan_memory import PastPlan
from .plan_reader import FEED_PAST_DAYS, STORE_ERRORS, PlanReader
from .plan_repairs import FEED_HORIZON_DAYS, PRICES_LATE_HOUR, PlanRepairs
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
PAST_DAYS = 1  # yesterday, so the previous price is known just after midnight
PRICES_DUE_HOUR = 16  # tomorrow's Agile prices appear in the afternoon


class Coordinators(dict[str, "TariffCoordinator"]):
    """The loaded fuels by subentry id, and the ids of fuels left out because their plan is gone."""

    def __init__(self) -> None:
        super().__init__()
        self.ended: set[str] = set()


type TariffConfigEntry = ConfigEntry[Coordinators]


@dataclass(frozen=True)
class SupplyPlan:
    """The supply plan of a pair, as the network plan is held in `TariffData`."""

    definition: TariffDefinition
    revisions: tuple[Revision, ...]  # in force today and any that start later
    period_revisions: tuple[Revision, ...] = ()  # in force this bill period, if several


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
    pair: SupplyPlan | None = None  # the supply plan of a pair, the network plan being
    # `definition`. The slots then hold the two prices added
    own_revisions: tuple[Revision, ...] = ()  # every set of own rates by its first day, else none
    day_classes: DayClasses | None = None  # today's and tomorrow's class, if the plan has them

    @property
    def paired(self) -> bool:
        return self.pair is not None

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
        # A custom utility has no store of its own: only public holidays are read for it.
        held = SERVICE_ELECTRICITY if self.fuel.service == SERVICE_CUSTOM else self.fuel.service
        self._access = access if access is not None else store_access(hass, held)
        self._prices = prices if prices is not None else price_access(hass)
        # Set at start-up when the user has chosen an energy meter. None means no bill is kept.
        self.accountant: EnergyAccountant | None = None
        # Set with the accountant: the ranking of every store plan over the last whole bill.
        self.ranker: PlanRanker | None = None
        # Set with the accountant: the cost the Energy dashboard reads, written as statistics.
        self.cost_stats: CostStatistics | None = None
        # "ended" or "withdrawn" while the store can no longer give this plan's prices.
        self._gone: str | None = None
        self._moving = False  # a move to the successor is being made, so it is not made twice
        self.rebuilder = PriceRebuilder(hass, self)
        self.repairs = PlanRepairs(hass, self.fuel)
        # The words sensors put in attributes. English until the fuel starts, then the home's.
        self.labels = Labels()
        self.reader = PlanReader(self.fuel, self._access, self._prices)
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
        self.labels = await async_labels(self.hass)

        @callback
        def tick(_now: datetime) -> None:
            if self.data is not None:
                self.async_update_listeners()

        @callback
        def nightly(_now: datetime) -> None:
            self.fuel.async_create_background_task(
                self.hass, self._nightly_read(), "utility_tariffs nightly read"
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

    async def _nightly_read(self) -> None:
        """Read the store, then trim the saved files. Installs that read through the service wait
        a fixed part of an hour first, so they do not all arrive at five past midnight."""
        if delay := refresh_delay_for(self.hass):
            await asyncio.sleep(delay)
        await self.async_request_refresh()
        await self._access.async_trim_cache()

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
            if self._gone == STATUS_ENDED and await self._follow_successor(today):
                return await self._async_update_data()
            self.repairs.set_gone(self._gone)
            if self._gone is not None and self.data is None:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key=f"plan_{self._gone}",
                    translation_placeholders={"tariff": self.fuel.title},
                ) from err
            if self.data is not None:
                _LOGGER.warning("The tariff store could not be read, keeping saved prices: %s", err)
                self.repairs.check_freshness(self.data)
                self.repairs.check_meters()
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="store_unreadable",
                translation_placeholders={"error": str(err)},
            ) from err
        self._gone = None
        self.repairs.set_gone(self._gone)
        self.repairs.check_freshness(data)
        self.repairs.check_meters()
        self.fuel.async_create_background_task(
            self.hass, self._check_corrections(), "utility_tariffs correction check"
        )
        return data

    async def _follow_successor(self, today: date) -> bool:
        """Move the fuel to the plan that took over from an ended one. Whether it was moved."""
        if self._moving or CONF_MANUAL in self.fuel.data:
            return False
        self._moving = True
        try:
            move = await find_move(self._access, self.fuel.data, today)
            if move is None:
                return False
            self.fuel.async_update(self.hass, move.data)
            self.repairs.set_replaced(move.old_name, move.new_name, move.first_day)
            return True
        finally:
            self._moving = False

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

    async def _read(self, today: date) -> TariffData:
        entry = self.fuel.data
        holidays_known = True
        is_holiday: Callable[[date], bool]
        if CONF_MANUAL in entry:  # the household's own rates: priced here, holidays from the store
            definition, later, is_holiday, holidays_known = await self._own_rates(entry, today)
            revisions = with_discounts([Revision(today, definition), *later], self.fuel.options)
        else:
            definition, is_holiday, holidays_known, revisions = await self._store_plan(today)
        definition = revisions[0].definition  # today's, with any discount that ended already gone
        availability, reason = (
            (None, None) if self.service == SERVICE_CUSTOM
            else await self.reader.country_status(self.hass.config.language)
        )
        names = tuple(dict.fromkeys(n for r in revisions for n in series_names(r.definition)))
        runs = await self._feeds(names, today)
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
        pair, slots = await self._with_supply(today, (start, end), is_holiday, slots)
        classes = await self._day_classes(definition, is_holiday, today)
        return TariffData(
            definition, slots, holidays_known, is_holiday, tuple(revisions),
            tuple(feed_of(name) for name in names), end, self._read_time(), availability, reason,
            await self._period_revisions(definition, is_holiday, today, names),
            await self.reader.history(definition, today, names),
            await self.reader.past_plans(self.hass.config.currency),
            pair,
            self._own_revisions(entry),
            classes,
        )

    async def _day_classes(
        self, definition: TariffDefinition, calendar: Callable[[date], bool], today: date
    ) -> DayClasses | None:
        """The class of today and tomorrow for a store plan that prices by day class, else None."""
        entry = self.fuel.data
        lists = class_lists(definition)
        if CONF_MANUAL in entry or not lists:
            return None
        try:
            cover = await self._access.async_event_cover(entry[CONF_COUNTRY], lists)
        except STORE_ERRORS:
            cover = {}
        return classes_on(definition, calendar, cover, today)

    def _own_revisions(self, entry: Mapping[str, Any]) -> tuple[Revision, ...]:
        """Every set of the household's own rates, so a closed bill is priced under the set in
        force on each of its days. None for a plan followed from the store."""
        if CONF_MANUAL not in entry:
            return ()
        return tuple(revisions_of(entry, entry[CONF_NAME], self.hass.config.currency))

    async def _own_rates(
        self, entry: Mapping[str, Any], today: date
    ) -> tuple[TariffDefinition, list[Revision], Callable[[date], bool], bool]:
        """The household's own rates in force today, those that start later, and the holidays."""
        own = revisions_of(entry, entry[CONF_NAME], self.hass.config.currency)
        in_force = [r for r in own if r.first_day <= today][-1]
        is_holiday: Callable[[date], bool] = no_holidays
        known = True
        sets = [entry[CONF_MANUAL], *(rates for _day, rates in changes_of(entry))]
        if any(uses_holidays(rates) for rates in sets):
            country = entry[CONF_MANUAL]["country"]
            try:
                is_holiday = await self._access.async_is_holiday(country, None)
            except STORE_ERRORS:
                known = False
        return in_force.definition, [r for r in own if r.first_day > today], is_holiday, known

    async def _store_plan(
        self, today: date
    ) -> tuple[TariffDefinition, Callable[[date], bool], bool, list[Revision]]:
        """The followed store plan today, how it counts holidays and its revisions to come."""
        entry = self.fuel.data
        holidays_known = True
        definition = await self._access.async_definition(
            entry[CONF_COUNTRY], entry[CONF_PROVIDER], entry[CONF_TARIFF], today,
            area=entry[CONF_AREA], export=export_of(entry),
        )
        try:
            await self._access.async_is_holiday(entry[CONF_COUNTRY], definition.region)
        except StoreError:
            holidays_known = False
        try:  # the calendar also answers for a band that follows announced events or day classes
            calendar = await self._access.async_calendar(entry[CONF_COUNTRY], definition.region)
            is_holiday: Callable[[date], bool] = EventCalendar(
                calendar, holidays_known=holidays_known
            )
        except StoreError:
            is_holiday, holidays_known = no_holidays, False
        revisions = with_discounts(
            [Revision(today, definition), *await self.reader.later_revisions(today)],
            self.fuel.options,
        )
        return definition, is_holiday, holidays_known, revisions

    async def _with_supply(
        self, today: date, span: tuple[datetime, datetime], is_holiday: Callable[[date], bool],
        slots: tuple[PriceSlot, ...],
    ) -> tuple[SupplyPlan | None, tuple[PriceSlot, ...]]:
        """The supply plan of a pair as it stands today, with the slots of both plans merged.
        Without a supply plan, nothing and the slots as they are."""
        keys = self.reader.supply_keys()
        if keys is None:
            return None, slots
        country, provider, tariff, area = keys
        definition = await self._access.async_definition(
            country, provider, tariff, today, area=area
        )
        revisions = [Revision(today, definition), *await self.reader.later_revisions(today, keys)]
        supply = await self.hass.async_add_executor_job(
            price_timeline, revisions, span[0], span[1], {}, is_holiday
        )
        period = await self._period_revisions(definition, is_holiday, today, (), keys)
        return SupplyPlan(definition, tuple(revisions), period), merge_slots(slots, supply)

    async def _period_revisions(  # noqa: PLR0913
        self, definition: TariffDefinition, is_holiday: Callable[[date], bool], today: date,
        feeds: tuple[str, ...], plan: tuple[str, str, str, str] | None = None,
    ) -> tuple[Revision, ...]:
        """The definitions in force in this bill period, or none when it had only one. The plan
        is the followed one, or the one *plan* names."""
        if feeds:
            return ()
        rules = period_rules(self.fuel.options, is_holiday)
        start_day, months, start_month = period_dates(definition, rules)
        first, _ = bill_period_bounds(start_day, today, months, start_month)
        if CONF_MANUAL in self.fuel.data:
            found = await revisions_since(self, first, today)
        else:
            try:
                starts = await self._access.async_revision_starts(
                    *(plan[:3] if plan else self.reader.where()), first, today
                )
                found = await revisions_since(self, first, today, plan) if starts else [
                    Revision(first, definition)
                ]
            except StoreError:
                return ()
        # More than one means a price or a discount changed inside this bill period.
        period = with_discounts(found, self.fuel.options)
        return tuple(period) if len(period) > 1 else ()

    async def _feeds(self, names: tuple[str, ...], today: date) -> dict[str, list[PriceSeries]]:
        """The published prices each series reads, with a repair when tomorrow's are late."""
        runs = await self.reader.read_feeds(names, today)
        self.repairs.check_published(runs)
        return runs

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
