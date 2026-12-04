"""Keeps the ranking of every store plan against the followed tariff up to date.

Once at start-up and once a day, shortly after the day's usage is final, every plan of the
tariff's country and area is priced over the last whole bill and the ranking is kept for the
sensors. It re-prices measured usage and writes nothing, and it never changes the tariff. A store
that cannot be read, or too little history, leaves the last ranking in place.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util
from utility_tariffs_lib.tariff import (
    MissingLoad,
    PeriodRules,
    Revision,
    SlotHistory,
    TariffDefinition,
    price_period,
)
from utility_tariffs_lib.tariffranking import (
    Candidate,
    SearchResult,
    Usage,
    ranges,
    search,
    with_export_rate,
)

from .bill_period import period_dates, period_rules
from .const import CONF_AREA, CONF_MANUAL, CONF_PROVIDER, CONF_REGION, CONF_TARIFF, DOMAIN
from .discounts import conditions_of
from .plan_search import (
    CURRENT,
    READ_ERRORS,
    WINDOW,
    PlanRanking,
    Where,
    gather,
    plan_key,
    summarise,
)
from .plan_terms import Stage, blend, new_plan_stages, stage_candidates, stages

if TYPE_CHECKING:
    from .coordinator import TariffCoordinator

_LOG = logging.getLogger(__name__)
RANK_HOUR = 0
RANK_MINUTE = 30  # after the day's slots are final
ISSUE_ID = "cheaper_plan"


class PlanRanker:
    """Holds the latest ranking. The slot history is read fresh each time it refreshes."""

    def __init__(self, coordinator: TariffCoordinator) -> None:
        self._coordinator = coordinator
        self.ranking: PlanRanking | None = None
        # The last whole bill line by line on each plan the ranking lists, by plan name.
        self.lines: dict[str, list[dict[str, Any]]] = {}

    async def async_refresh(self, today: date) -> PlanRanking | None:
        """Price every plan again. Returns the new ranking, or None when none could be made."""
        coordinator = self._coordinator
        accountant = coordinator.accountant
        if accountant is None:
            return None
        data = coordinator.data
        definition = data.definition
        entry = coordinator.fuel
        through = today - timedelta(days=1)
        try:
            await coordinator.access.async_refresh()
            where = Where(
                definition.country, through, entry.data.get(CONF_AREA), _current_key(entry.data),
                entry.data.get(CONF_REGION),
            )
            found = await gather(coordinator.access, where)
        except READ_ERRORS as err:
            _LOG.debug("The plan ranking could not read the store: %s", err)
            return None
        rules = period_rules(entry.options, data.is_holiday)
        start_day, months, _month = period_dates(definition, rules)
        spans = ranges(WINDOW, through, start_day, months)
        export = definition.export_prices.base.price
        current = Candidate(CURRENT, "Your plan", definition)
        others = [
            Candidate(c.key, c.label, c.definition, Decimal(export)) for c in found.candidates
        ]
        usage = Usage(accountant.store.history, spans, data.is_holiday, rules.load_kw)
        held = conditions_of(entry.options)
        plans = {CURRENT: stages(data.revisions or (Revision(today, definition),), today)}
        for c in others:
            plans[c.key] = new_plan_stages(c.definition, today, held)
        results = await coordinator.hass.async_add_executor_job(
            _search, usage, [current, *others], plans
        )
        result = results[0] if len(results) == 1 else blend(results, plans, CURRENT)
        if result.days_recorded == 0:
            return self.ranking
        self.ranking = summarise(
            result, found.other_area + found.unreadable, found.other_kind,
            after=_after_label(results),
        )
        self.lines = await self._price_lines(self.ranking, others, rules)
        self._report(self.ranking)
        return self.ranking

    async def _price_lines(
        self, ranking: PlanRanking, others: list[Candidate], rules: PeriodRules
    ) -> dict[str, list[dict[str, Any]]]:
        """The last whole bill line by line on each plan the ranking lists."""
        coordinator = self._coordinator
        accountant = coordinator.accountant
        if accountant is None:
            return {}
        priced = {"Your plan": coordinator.data.definition} | {
            c.label: with_export_rate(c.definition, c.export_rate or Decimal(0)) for c in others
        }
        listed = {p.name: priced[p.name] for p in ranking.plans if p.name in priced}
        return await coordinator.hass.async_add_executor_job(
            _lines, accountant.store.history, listed, (ranking.last_day, rules)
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

        async def run() -> None:
            try:
                await self.async_refresh(dt_util.now().date())
            except (ValueError, OSError, KeyError, TypeError) as err:
                _LOG.warning("The plan ranking could not be worked out: %s", err)
            self._coordinator.async_update_listeners()

        @callback
        def daily(_now: object) -> None:
            entry.async_create_background_task(hass, run(), "utility_tariffs plan ranking")

        entry.async_create_background_task(hass, run(), "utility_tariffs plan ranking")
        entry.async_on_unload(
            async_track_time_change(hass, daily, hour=RANK_HOUR, minute=RANK_MINUTE, second=0)
        )
        entry.async_on_unload(lambda: ir.async_delete_issue(hass, DOMAIN, ISSUE_ID))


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
    priced: tuple[date, PeriodRules],
) -> dict[str, list[dict[str, Any]]]:
    """The bill period ending on a day, line by line on each plan. A plan that cannot be priced
    is left out."""
    from .bill_lines import paid_lines  # noqa: PLC0415 - it imports the coordinator, which imports this

    last_day, rules = priced
    found: dict[str, list[dict[str, Any]]] = {}
    for name, definition in plans.items():
        try:
            bill = price_period(history, definition, last_day, rules)
        except (MissingLoad, ValueError, KeyError):
            continue
        found[name] = [
            {"line": line["line"], "paid": round(line["paid"], 2)}
            for line in paid_lines(bill)
            if not line["included"]
        ]
    return found


def _after_label(results: list[SearchResult]) -> str | None:
    """The cheapest plan once every discount has ended, or None when no discount is in play."""
    return results[-1].ranked[0].label if len(results) > 1 else None


def _current_key(data: Mapping[str, Any]) -> str | None:
    """The store key of the followed plan, or None for rates the household typed in."""
    if CONF_MANUAL in data:
        return None
    return plan_key(data[CONF_PROVIDER], data[CONF_TARIFF], data[CONF_AREA])
