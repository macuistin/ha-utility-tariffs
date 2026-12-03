"""Rank plans over the next twelve months when a discount ends inside them.

A plan with a discount is cheap for its term and dearer after it. Ranking one past bill hides that,
so each plan is priced once per stage of its next year (with the discount, then at the standard
rate) and the bills are blended by how many days each stage lasts. A new plan starts its term
today. The followed plan keeps the sign-up day. With no discount anywhere there is one stage and
the ranking is the plain one.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from utility_tariffs_lib.tariff import Revision, TariffDefinition, discount_revisions
from utility_tariffs_lib.tariffranking import Candidate, Ranked, SearchResult

HORIZON_DAYS = 365


@dataclass(frozen=True)
class Stage:
    """A definition and the share of the year it is in force."""

    definition: TariffDefinition
    share: float


def stages(revisions: Sequence[Revision], today: date, days: int = HORIZON_DAYS) -> list[Stage]:
    """The revisions in force from *today* for *days* days, each with the share it covers."""
    end = today + timedelta(days=days)
    found: list[Stage] = []
    for index, revision in enumerate(revisions):
        following = revisions[index + 1].first_day if index + 1 < len(revisions) else end
        covered = (min(following, end) - max(revision.first_day, today)).days
        if covered > 0:
            found.append(Stage(revision.definition, covered / days))
    return found or [Stage(revisions[-1].definition, 1.0)]


def new_plan_stages(
    definition: TariffDefinition, today: date, held: Collection[str]
) -> list[Stage]:
    """The stages of a plan the household would sign up for today."""
    return stages(discount_revisions(definition, today, held), today)


def stage_candidates(
    candidates: Sequence[Candidate], plans: dict[str, list[Stage]], index: int
) -> list[Candidate]:
    """*candidates* each with its stage *index* definition, the last stage when it has fewer."""
    return [
        replace(c, definition=plans[c.key][min(index, len(plans[c.key]) - 1)].definition)
        for c in candidates
    ]


def blend(
    results: Sequence[SearchResult], plans: dict[str, list[Stage]], current_key: str
) -> SearchResult:
    """One result whose bills are the stage bills weighted by each plan's stages."""
    first = results[0]
    totals: dict[str, float] = {}
    labels = {r.key: r.label for r in first.ranked}
    for ranked in first.ranked:
        parts = [
            (stage.share, next((r.total for r in result.ranked if r.key == ranked.key), None))
            for index, result in enumerate(results)
            if (stage := _stage_at(plans[ranked.key], index)) is not None
        ]
        if all(total is not None for _share, total in parts):
            totals[ranked.key] = sum(share * total for share, total in parts if total is not None)
    order = sorted(totals, key=lambda k: (totals[k], k != current_key, labels[k]))
    base = totals[current_key]
    ranked_all = tuple(
        Ranked(k, labels[k], totals[k], totals[k] - base, position)
        for position, k in enumerate(order, start=1)
    )
    return replace(
        first,
        ranked=ranked_all,
        current_rank=next(r.rank for r in ranked_all if r.key == current_key),
    )


def _stage_at(plan: list[Stage], index: int) -> Stage | None:
    """The plan's stage at *index*, or None past its last one, which carries no share."""
    return plan[index] if index < len(plan) else None
