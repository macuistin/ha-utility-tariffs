"""Sum up how the plans of the store rank against the followed one.

The library finds the plans the home could take (`find_plans`) and prices them over measured usage
(`tariffranking`). This module turns the result into what a sensor shows. It re-prices past usage
and never changes the tariff.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from utility_tariffs_lib.tariffranking import (
    TOP,
    SearchResult,
    Unit,
    Window,
)

if TYPE_CHECKING:
    from .labels import Labels

CURRENT = "current"
YOURS = "Your plan"  # the name the current plan goes by in a ranking
LISTED = 5  # plans named in the ranking, as well as the current one
WINDOW = Window(Unit.BILLS, 1)  # the last whole bill
MIN_SAVING_SHARE = 0.05  # a cheaper plan is suggested when it would have saved this share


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
    return PlanRanking(
        current_rank=result.current_rank,
        compared=result.compared,
        plans=tuple(
            RankedPlan(
                r.rank, YOURS if r.key == CURRENT else r.label, r.total, r.key == CURRENT
            )
            for r in result.leading(LISTED)
        ),
        cheapest="" if result.cheapest.key == CURRENT else result.cheapest.label,
        saving=result.saving,
        current_bill=result.current.total,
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
