"""Keeps the ranking of every store plan against the followed tariff up to date.

Once at start-up and once a day, shortly after the day's usage is final, every plan of the
tariff's country and area is priced over the last whole bill and the ranking is kept for the
sensors. The same is done over the last 3, 6 and 12 bills while the history holds them, because
one bill cannot tell a summer plan from a winter one. The dashboard and the suggestion of a
cheaper plan use the range the household chose, or the longest one held. It re-prices measured
usage and never changes the tariff. The last ranking is saved (`plan_saved.py`) and shown after
a restart until the new one is ready. A store that cannot be read leaves the last ranking in place,
and is tried again a quarter of an hour later.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import (
    MissingLoad,
    PeriodRules,
    Revision,
    SlotHistory,
    TariffDefinition,
    bill_dates,
    price_period,
    with_dates_of,
)
from utility_tariffs_lib.tariffaccess import (
    READ_ERRORS,
    FoundPlans,
    PlanPlace,
    PlanSearch,
    find_plans,
)
from utility_tariffs_lib.tariffranking import (
    Candidate,
    DayRange,
    SearchResult,
    Usage,
    bill_ranges,
    search,
    with_export_prices,
)

from .bill_period import period_rules
from .const import (
    COMPARE_BILLS,
    COMPARE_LONGEST,
    CONF_AREA,
    CONF_COMPARE_BILLS,
    CONF_MANUAL,
    CONF_PROVIDER,
    CONF_REGION,
    CONF_TARIFF,
    DOMAIN,
)
from .discounts import conditions_of
from .plan_saved import Compared, SavedComparison
from .plan_search import CURRENT, PlanRanking, summarise
from .plan_terms import Stage, blend, new_plan_stages, stage_candidates, stages

if TYPE_CHECKING:
    from .coordinator import TariffCoordinator

_LOG = logging.getLogger(__name__)
RANK_HOUR = 0
RANK_MINUTE = 30  # after the day's slots are final
ISSUE_ID = "cheaper_plan"
MONTHS_IN_A_YEAR = 12
DAYS_IN_A_YEAR = 365  # plans are compared over a year at most, so each season counts once
TRY_AGAIN = timedelta(minutes=15)  # after the store could not be read
WHOLE_BILL = 0.95  # the share of a period's half hours a bill needs to count as a whole bill


@dataclass(frozen=True)
class _Comparison:
    """The plans to price, the followed one first, and how."""

    candidates: list[Candidate]
    plans: dict[str, list[Stage]]
    rules: PeriodRules
    left_out: tuple[int, int]


class PlanRanker:
    """Holds the latest ranking. The slot history is read fresh each time it refreshes."""

    def __init__(self, coordinator: TariffCoordinator) -> None:
        self._coordinator = coordinator
        # The ranking over each range held, by its number of whole bills.
        self.rankings: dict[int, PlanRanking] = {}
        # Each range line by line on each plan its ranking lists, by plan name.
        self.range_lines: dict[int, dict[str, list[dict[str, Any]]]] = {}
        self.months = 1  # in one bill
        self.bills_in_year = MONTHS_IN_A_YEAR  # so that a reader can tell a year of bills
        self.comparing = False  # a ranking is being worked out, or waits to be tried again
        self._turn = asyncio.Lock()  # the start and a filled history can both ask for a ranking
        self._cancel_retry: Callable[[], None] | None = None
        self._saved = SavedComparison(coordinator.hass, coordinator.fuel.store_key)

    @property
    def ranking(self) -> PlanRanking | None:
        """The ranking over the last whole bill, which the sensors show."""
        return self.rankings.get(1)

    @property
    def lines(self) -> dict[str, list[dict[str, Any]]]:
        """The last whole bill line by line on each plan the ranking lists, by plan name."""
        return self.range_lines.get(1, {})

    @property
    def compared_over(self) -> int:
        """The bills the suggestion rests on: the range chosen, else the longest held."""
        chosen = str(self._coordinator.fuel.options.get(CONF_COMPARE_BILLS, COMPARE_LONGEST))
        if chosen != COMPARE_LONGEST and int(chosen) in self.rankings:
            return int(chosen)
        return max(self.rankings, default=1)

    @property
    def compared(self) -> PlanRanking | None:
        """The ranking over the range the household compares plans over."""
        return self.rankings.get(self.compared_over)

    @callback
    def async_range_changed(self) -> None:
        """Suggest again, or not, once another range was chosen."""
        if self.compared is not None:
            self._report(self.compared)

    async def async_rank_again(self) -> None:
        """Price every plan again now, and show the result."""
        try:
            await self.async_refresh(dt_util.now().date())
        except (ValueError, OSError, KeyError, TypeError) as err:
            _LOG.warning("The plan ranking could not be worked out: %s", err)
        self._coordinator.async_update_listeners()

    async def async_refresh(self, today: date) -> PlanRanking | None:
        """Price every plan again. Returns the new ranking, or None when none could be made."""
        async with self._turn:
            self.comparing, again = True, False
            try:
                found = await self._find(today - timedelta(days=1))
                again = found is None
                return None if found is None else await self._compare(found, today)
            finally:
                self.comparing = again
                if again:
                    self._try_again_later()

    async def async_restore(self) -> None:
        """Show the comparison saved before the restart, if it is still of the last whole bill."""
        coordinator = self._coordinator
        held = await self._saved.async_load(coordinator.fuel.data)
        if held is None or 1 not in held.rankings:
            return
        year = self._year(dt_util.now().date() - timedelta(days=1), self._rules())
        if held.rankings[1].last_day != year[-1].last:
            return
        self.rankings, self.range_lines = held.rankings, held.lines
        self.async_range_changed()

    async def _compare(self, found: FoundPlans, today: date) -> PlanRanking | None:
        """Rank the plans found over each range held, and save the result."""
        coordinator = self._coordinator
        if coordinator.accountant is None:
            return None
        settings = coordinator.fuel.data
        through, compared = today - timedelta(days=1), self._comparison(found, today)
        history, year = coordinator.accountant.store.history, self._year(through, compared.rules)
        rankings: dict[int, PlanRanking] = {}
        lines: dict[int, dict[str, list[dict[str, Any]]]] = {}
        for count in ranges_held(history, year):
            spans = year[-count:]
            ranking = await self._rank(compared, spans)
            if ranking is None:
                return self.ranking
            rankings[count] = ranking
            ends = tuple(span.last for span in spans)
            lines[count] = await self._price_lines(ranking, compared, ends)
        self.rankings, self.range_lines = rankings, lines
        self.async_range_changed()
        await self._saved.async_save(settings, Compared(rankings, lines))
        return self.ranking

    async def _find(self, through: date) -> FoundPlans | None:
        """The plans of the store that fit, or None when it could not be read."""
        coordinator = self._coordinator
        held = coordinator.fuel.data
        try:
            await coordinator.access.async_refresh()
            country, region = coordinator.data.definition.country, held.get(CONF_REGION)
            return await find_plans(coordinator.access, PlanSearch(
                country, through, held.get(CONF_AREA), _current_plan(country, held),
                (region,) if region else (),
            ))
        except READ_ERRORS as err:
            _LOG.debug("The plan ranking could not read the store: %s", err)
            return None

    def _comparison(self, found: FoundPlans, today: date) -> _Comparison:
        """The followed plan and the plans found, each with the price stages of a year ahead."""
        data, options = self._coordinator.data, self._coordinator.fuel.options
        definition = data.definition
        # A plan that lists no export price is paid what the household is paid now, by time of day.
        paid = definition.export_prices
        others = [
            Candidate(c.key, c.label, c.definition, export_prices=paid)
            for c in found.candidates
        ]
        held = conditions_of(options)
        plans = {CURRENT: stages(data.revisions or (Revision(today, definition),), today)}
        for other in others:
            plans[other.key] = new_plan_stages(other.definition, today, held)
        return _Comparison(
            [Candidate(CURRENT, "Your plan", definition), *others],
            plans,
            self._rules(),
            (found.other_area + found.unreadable, found.other_component),
        )

    def _rules(self) -> PeriodRules:
        """The household's own bills. No plan is priced over those of its own start day."""
        data = self._coordinator.data
        rules = period_rules(self._coordinator.fuel.options, data.is_holiday)
        return with_dates_of(data.definition, replace(rules, month_peaks=data.month_peaks))

    def _year(self, through: date, rules: PeriodRules) -> Sequence[DayRange]:
        """The whole bills of the last year, the oldest first."""
        dates = bill_dates(self._coordinator.data.definition, rules)
        self.months = dates.months
        self.bills_in_year = (
            MONTHS_IN_A_YEAR // dates.months if dates.every_days is None
            else max(1, round(DAYS_IN_A_YEAR / dates.every_days))
        )
        return bill_ranges(self.bills_in_year, through, dates)

    async def _rank(
        self, compared: _Comparison, spans: Sequence[DayRange]
    ) -> PlanRanking | None:
        """The ranking over some whole bills, or None when nothing was recorded in them."""
        coordinator = self._coordinator
        if coordinator.accountant is None:
            return None
        history, is_holiday = coordinator.accountant.store.history, coordinator.data.is_holiday
        usage = Usage(
            history, spans, is_holiday, compared.rules.load_kw,
            month_peaks=compared.rules.month_peaks,
        )
        results = await coordinator.hass.async_add_executor_job(
            _search, usage, compared.candidates, compared.plans
        )
        result = results[0] if len(results) == 1 else blend(results, compared.plans, CURRENT)
        if result.days_recorded == 0:
            return None
        return summarise(result, *compared.left_out, after=_after_label(results))

    async def _price_lines(
        self, ranking: PlanRanking, compared: _Comparison, ends: tuple[date, ...]
    ) -> dict[str, list[dict[str, Any]]]:
        """The bills that end on some days, line by line on each plan the ranking lists."""
        coordinator = self._coordinator
        if coordinator.accountant is None:
            return {}
        priced = {
            c.label: c.definition
            if c.key == CURRENT
            else with_export_prices(c.definition, compared.candidates[0].definition.export_prices)
            for c in compared.candidates
        }
        listed = {p.name: priced[p.name] for p in ranking.plans if p.name in priced}
        return await coordinator.hass.async_add_executor_job(
            _lines, coordinator.accountant.store.history, listed, (ends, compared.rules)
        )

    def _report(self, ranking: PlanRanking) -> None:
        """Raise a repair issue when a cheaper plan would have saved a real share, else clear it."""
        hass = self._coordinator.hass
        if not ranking.worth_suggesting:
            ir.async_delete_issue(hass, DOMAIN, ISSUE_ID)
            return
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_ID,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_ID,
            translation_placeholders={
                "plan": ranking.cheapest,
                "saving": f"{ranking.saving:.2f}",
                "days": str(ranking.days_recorded),
                "first": ranking.first_day.isoformat(),
                "last": ranking.last_day.isoformat(),
            },
        )

    @callback
    def async_start(self) -> None:
        """Rank once now and every day at 00:30 local time, until the entry unloads."""
        entry = self._coordinator.fuel
        hass = self._coordinator.hass
        self._rank_soon()
        entry.async_on_unload(async_track_time_change(
            hass, self._rank_soon, hour=RANK_HOUR, minute=RANK_MINUTE, second=0
        ))
        entry.async_on_unload(self._stop_retry)
        entry.async_on_unload(lambda: ir.async_delete_issue(hass, DOMAIN, ISSUE_ID))

    @callback
    def _rank_soon(self, _now: object = None) -> None:
        self._coordinator.fuel.async_create_background_task(
            self._coordinator.hass, self.async_rank_again(), "utility_tariffs plan ranking"
        )

    @callback
    def _try_again_later(self) -> None:
        self._stop_retry()
        self._cancel_retry = async_call_later(self._coordinator.hass, TRY_AGAIN, self._retry)

    @callback
    def _retry(self, _now: object) -> None:
        self._cancel_retry = None
        self._rank_soon()

    @callback
    def _stop_retry(self) -> None:
        if self._cancel_retry is not None:
            self._cancel_retry()
            self._cancel_retry = None


def ranges_held(history: SlotHistory, year: Sequence[DayRange]) -> list[int]:
    """The numbers of bills plans can be compared over: 1, 3, 6 and 12, and every bill held.

    *year* is the whole bills of the last year, the oldest first. A bill counts as held when
    nearly all of it was recorded. The last one is always compared, as a part of a bill too.
    """
    held = 0
    for span in reversed(year):
        days = history.between(span.first, span.last)
        if sum(day.coverage for day in days) < WHOLE_BILL * span.period_days:
            break
        held += 1
    return sorted({1, max(held, 1), *(count for count in COMPARE_BILLS if count <= held)})


def _search(
    usage: Usage, candidates: list[Candidate], plans: dict[str, list[Stage]]
) -> list[SearchResult]:
    """One search per stage of the year ahead: more than one only when a discount ends in it."""
    count = max(len(stage_list) for stage_list in plans.values())
    return [
        search(usage, staged[0], staged[1:])
        for staged in (stage_candidates(candidates, plans, i) for i in range(count))
    ]


def _lines(
    history: SlotHistory,
    plans: Mapping[str, TariffDefinition],
    priced: tuple[tuple[date, ...], PeriodRules],
) -> dict[str, list[dict[str, Any]]]:
    """The bill periods ending on some days, their lines added by name, on each plan. A plan that
    cannot be priced is left out."""
    from .bill_lines import revised_lines  # noqa: PLC0415 - it imports the coordinator, which imports this

    last_days, rules = priced
    found: dict[str, list[dict[str, Any]]] = {}
    for name, definition in plans.items():
        try:
            bills = [price_period(history, definition, day, rules) for day in last_days]
        except (MissingLoad, ValueError, KeyError):
            continue
        found[name] = [
            {"line": line["line"], "paid": round(line["paid"], 2)}
            for line in revised_lines(bills)
            if not line["included"]
        ]
    return found


def _after_label(results: list[SearchResult]) -> str | None:
    """The cheapest plan once every discount has ended, or None when no discount is in play."""
    return results[-1].ranked[0].label if len(results) > 1 else None


def _current_plan(country: str, data: Mapping[str, Any]) -> PlanPlace | None:
    """Where the followed plan is in the store, or None for rates the household typed in."""
    if CONF_MANUAL in data:
        return None
    return PlanPlace(country, data[CONF_PROVIDER], data[CONF_TARIFF], data[CONF_AREA])
