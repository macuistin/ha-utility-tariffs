"""The plans a tariff followed before the one it follows now.

A household that changes plan or supplier keeps its meter history. Each earlier plan is kept with
the day it ended, so a bill from before the change is priced at the prices it was billed at, and
the bill period holding the change is priced in two parts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from utility_tariffs_lib.tariff import Revision, TariffDefinition


@dataclass(frozen=True)
class PastPlan:
    """A plan followed before, as it stood on its last day."""

    until: date  # the first day on the plan that followed
    name: str
    definition: TariffDefinition


def definition_on(
    past: Sequence[PastPlan], current: TariffDefinition, day: date
) -> TariffDefinition:
    """The plan in force on *day*. *past* is the oldest first."""
    for plan in past:
        if day < plan.until:
            return plan.definition
    return current


def name_on(past: Sequence[PastPlan], current: str, day: date) -> str:
    """The name of the plan in force on *day*."""
    for plan in past:
        if day < plan.until:
            return plan.name
    return current


def plans_between(
    past: Sequence[PastPlan], current: Sequence[Revision], span: tuple[date, date]
) -> list[Revision]:
    """What to price each day from the first of *span* to the last under, the oldest first.

    *current* is the plan followed now, as one or more revisions in day order. Its days before
    the last change of plan go to the plan that was in force then.
    """
    first, last = span
    found: list[Revision] = []
    start = first
    for plan in past:
        if plan.until > start and start <= last:
            found.append(Revision(start, plan.definition))
            start = plan.until
    if start > last:
        return found
    held = [revision for revision in current if revision.first_day <= start]
    head = held[-1] if held else current[0]
    later = [r for r in current if start < r.first_day <= last]
    return [*found, Revision(start, head.definition), *later]
