"""Find every plan of the store that fits the current tariff, and sum up how they rank.

`utility_tariffs_lib.tariffranking` prices plans over measured usage. This module lists which
plans to price and turns the result into what a sensor shows. It re-prices past usage and
never changes the tariff.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any, Protocol

from utility_tariffs_lib.tariff import DefinitionError, TariffDefinition
from utility_tariffs_lib.tariffranking import (
    TOP,
    Candidate,
    SearchResult,
    Unit,
    Window,
)
from utility_tariffs_lib.tariffstore import StoreError

if TYPE_CHECKING:
    from .labels import Labels

_LOG = logging.getLogger(__name__)
ALL_AREAS = "all"
COMPONENTS = ("network", "supply")
READ_ERRORS = (StoreError, DefinitionError, OSError, ValueError, KeyError, TypeError)
CURRENT = "current"
YOURS = "Your plan"  # the name the current plan goes by in a ranking
LISTED = 5  # plans named in the ranking, as well as the current one
WINDOW = Window(Unit.BILLS, 1)  # the last whole bill
MIN_SAVING_SHARE = 0.05  # a cheaper plan is suggested when it would have saved this share


class StoreReader(Protocol):
    async def async_providers(self, country: str) -> dict[str, str]: ...

    async def async_tariffs(  # noqa: PLR0913
        self,
        country: str,
        provider: str,
        on: date,
        component: str | None = None,
        region: str | None = None,
    ) -> dict[str, str]: ...

    async def async_areas(
        self, country: str, provider: str, tariff: str, on: date
    ) -> dict[str, str]: ...

    async def async_definition(  # noqa: PLR0913
        self,
        country: str,
        provider: str,
        tariff: str,
        on: date,
        area: str = "all",
        export: str | None = None,
    ) -> TariffDefinition: ...


@dataclass
class Gathered:
    """The plans found and how many were left out."""

    candidates: list[Candidate] = field(default_factory=list)
    other_area: int = 0
    unreadable: int = 0
    other_kind: int = 0  # network-only or supply-only plans, which price part of a bill


def plan_key(provider: str, tariff: str, area: str) -> str:
    return f"{provider}/{tariff}/{area}"


@dataclass(frozen=True)
class Where:
    """Which plans fit: the country and day to read, the area wanted and the plan to leave out."""

    country: str
    on: date
    area: str | None
    current_key: str | None
    region: str | None = None  # the household's region, to leave out plans not sold there


async def gather(store: StoreReader, where: Where) -> Gathered:
    """Every plan in force on *on* in *country* that fits *area*, bar the current plan.

    A plan with no areas fits. A plan that holds only other areas, or cannot be read, is counted
    and left out, never guessed.
    """
    found = Gathered()
    mine = await _current_kind(store, where)
    for provider in await store.async_providers(where.country):
        tariffs = await store.async_tariffs(
            where.country, provider, where.on, region=where.region
        )
        parts = await _parts(store, where, provider)
        for tariff in tariffs:
            if _kind_in(parts, tariff) != mine:
                found.other_kind += 1
                continue
            await _add(store, found, (provider, tariff), where)
    return found


async def _parts(store: StoreReader, where: Where, provider: str) -> dict[str, dict[str, str]]:
    """The plans of a provider that price only the network or only the supply of a bill."""
    return {
        kind: await store.async_tariffs(where.country, provider, where.on, kind)
        for kind in COMPONENTS
    }


def _kind_in(parts: dict[str, dict[str, str]], tariff: str) -> str | None:
    """"network" or "supply" for a plan that prices only that part of a bill, else None."""
    return next((kind for kind, plans in parts.items() if tariff in plans), None)


async def _current_kind(store: StoreReader, where: Where) -> str | None:
    """The kind of the followed plan: only plans of the same kind are comparable."""
    if where.current_key is None:
        return None
    provider, tariff, *_ = where.current_key.split("/")
    return _kind_in(await _parts(store, where, provider), tariff)


async def _add(store: StoreReader, found: Gathered, plan: tuple[str, str], where: Where) -> None:
    provider, tariff = plan
    try:
        areas = await store.async_areas(where.country, provider, tariff, where.on)
        wanted = where.area
        chosen = wanted if wanted and wanted in areas else ALL_AREAS if ALL_AREAS in areas else None
        if chosen is None:
            found.other_area += 1
            return
        key = plan_key(provider, tariff, chosen)
        if key == where.current_key:
            return
        definition = await store.async_definition(
            where.country, provider, tariff, where.on, area=chosen
        )
    except READ_ERRORS as err:
        _LOG.debug("Left out %s/%s: %s", provider, tariff, err)
        found.unreadable += 1
        return
    label = f"{definition.provider.name} {definition.name}"
    found.candidates.append(Candidate(key, label, definition))


@dataclass(frozen=True)
class RankedPlan:
    rank: int
    name: str
    bill: float
    yours: bool


@dataclass(frozen=True)
class PlanRanking:
    """What the ranking shows."""

    current_rank: int
    compared: int
    plans: tuple[RankedPlan, ...]  # the cheapest few, and the current plan wherever it stands
    cheapest: str  # the name of the cheapest plan, "" when the current plan is it
    saving: float  # the current bill less the cheapest plan's, never negative
    current_bill: float
    first_day: date
    last_day: date
    days_recorded: int
    left_out: int  # plans that could not be priced
    other_kind: int = 0  # network-only or supply-only plans left out, as they price part of a bill
    twelve_months: bool = False  # priced over the year ahead, as a discount ends inside it
    after: str | None = None  # the cheapest plan once the discounts end, when priced over a year

    @property
    def worth_suggesting(self) -> bool:
        """True when a cheaper plan would have saved a real share of the bill."""
        return self.saving > 0 and self.saving >= self.current_bill * MIN_SAVING_SHARE


def summarise(
    result: SearchResult, left_out: int, other_kind: int = 0, *, after: str | None = None
) -> PlanRanking:
    """The best `LISTED` plans and the current one, with the current plan's standing."""
    chosen = [r for r in result.ranked if r.rank <= LISTED or r.key == CURRENT]
    cheapest = result.ranked[0]
    yours = result.ranked[result.current_rank - 1]
    saving = round(max(yours.total - cheapest.total, 0.0), 2)
    return PlanRanking(
        current_rank=result.current_rank,
        compared=result.compared,
        plans=tuple(
            RankedPlan(
                r.rank, YOURS if r.key == CURRENT else r.label, r.total, r.key == CURRENT
            )
            for r in chosen
        ),
        cheapest="" if cheapest.key == CURRENT else cheapest.label,
        saving=saving,
        current_bill=yours.total,
        first_day=result.first_day,
        last_day=result.last_day,
        days_recorded=result.days_recorded,
        left_out=left_out + result.skipped,
        other_kind=other_kind,
        twelve_months=after is not None,
        after=after,
    )


def _standing(ranking: PlanRanking, labels: Labels) -> str:
    """The rank in words, for a tile that would show a bare number."""
    if ranking.current_rank == 1:
        return labels.text("cheapest_of", count=ranking.compared)
    return labels.text("rank_of", rank=ranking.current_rank, count=ranking.compared)


def _year_summary(ranking: PlanRanking, labels: Labels) -> list[str]:
    """What the ranking over the next twelve months says, and what changes after discounts."""
    saving = f"{ranking.saving:.2f}"
    parts = [
        labels.text("year_other", plan=ranking.cheapest, saving=saving)
        if ranking.cheapest
        else labels.text("year_yours")
    ]
    after = ranking.after
    if after and after != (ranking.cheapest or YOURS):
        parts.append(
            labels.text("after_yours")
            if after == YOURS
            else labels.text("after_other", plan=after)
        )
    return parts


def summary(ranking: PlanRanking, labels: Labels) -> str:
    """Where the plan stands, as a sentence in the language of the home."""
    rank, count = ranking.current_rank, ranking.compared
    if rank == 1:
        parts = [labels.text("summary_cheapest", count=count)]
    elif rank <= TOP:
        parts = [labels.text("summary_top", rank=rank, count=count, top=TOP)]
    else:
        gap = f"{ranking.saving:.2f}"
        parts = [labels.text("summary_above", rank=rank, count=count, gap=gap)]
    if ranking.twelve_months:
        parts += _year_summary(ranking, labels)
    elif ranking.cheapest:
        saving = f"{ranking.saving:.2f}"
        parts.append(labels.text("summary_last_bill", plan=ranking.cheapest, saving=saving))
    return " ".join(parts)


def attributes(ranking: PlanRanking, labels: Labels) -> dict[str, Any]:
    """The state attributes of the rank sensor."""
    year = {"priced_over": "the next twelve months"} if ranking.twelve_months else {}
    return {
        **year,
        "summary": summary(ranking, labels),
        "standing": _standing(ranking, labels),
        "plans_compared": ranking.compared,
        "period_start": ranking.first_day.isoformat(),
        "period_end": ranking.last_day.isoformat(),
        "days_recorded": ranking.days_recorded,
        "plans_left_out": ranking.left_out,
        "plans_of_another_kind_left_out": ranking.other_kind,
        "top_plans": [
            {"rank": p.rank, "plan": p.name, "bill": round(p.bill, 2), "yours": p.yours}
            for p in ranking.plans
        ],
        "top": TOP,
    }
